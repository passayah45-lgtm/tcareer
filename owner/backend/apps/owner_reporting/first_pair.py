"""Ephemeral registration before the separately authorized enrollment. Never issues policy, a session, or a mail grant."""
import secrets
import time

from fido2.webauthn import (AuthenticationResponse, PublicKeyCredentialUserEntity,
                            RegistrationResponse, ResidentKeyRequirement, UserVerificationRequirement)


def require(ok):
    if not ok:
        raise PermissionError("Credential ceremony refused")


class FirstPair:
    """One admitted registration, two create/prove rounds, one handoff of public data."""

    def __init__(self, server, observe, clock=time.monotonic):
        self.server = server
        self.observe = observe
        self.clock = clock
        self.binding = observe()
        require(type(self.binding) is bytes and len(self.binding) == 32)
        self.started = self.last = clock()
        self.user = PublicKeyCredentialUserEntity(id=secrets.token_bytes(32), name="T-Career founder",
                                                  display_name="T-Career founder")
        self.verified = []
        self.candidate = self.pending = None
        self.closed = False

    def _check(self):
        require(not self.closed)
        now = self.clock()
        require(self.last <= now < self.started + 600 and self.observe() == self.binding)
        self.last = now
        return now

    def close(self):
        self.closed = True
        self.candidate = self.pending = None
        self.verified.clear()

    def begin(self):
        try:
            now = self._check()
            require(self.pending is None and len(self.verified) < 2)
            if self.candidate is None:
                options, state = self.server.register_begin(
                    self.user, credentials=self.verified,
                    resident_key_requirement=ResidentKeyRequirement.DISCOURAGED,
                    user_verification=UserVerificationRequirement.REQUIRED)
            else:
                # A different previously registered device cannot prove the new credential.
                options, state = self.server.authenticate_begin(
                    [self.candidate], user_verification=UserVerificationRequirement.REQUIRED)
            self.pending = (state, now + 120)
            return options.public_key
        except Exception:
            self.close()
            raise

    def finish(self, response):
        pending, self.pending = self.pending, None
        try:
            now = self._check()
            require(pending is not None and now < pending[1])
            if self.candidate is None:
                reply = RegistrationResponse.from_dict(response)
                device = self.server.register_complete(pending[0], reply).credential_data
                require(device and device.credential_id and device.credential_id == reply.raw_id)
                require(all(old.credential_id != device.credential_id and old.public_key != device.public_key
                            for old in self.verified))
                self.candidate = device
            else:
                reply = AuthenticationResponse.from_dict(response)
                require(reply.response.user_handle in (None, b"", self.user.id))
                device = self.server.authenticate_complete(pending[0], [self.candidate], reply)
                self.verified.append(device)
                self.candidate = None
        except Exception:
            self.close()
            raise

    def take(self):
        try:
            self._check()
            require(len(self.verified) == 2 and self.pending is None and self.candidate is None)
            return tuple(bytes(device) for device in self.verified)
        finally:
            self.close()
