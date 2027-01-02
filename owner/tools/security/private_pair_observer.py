"""Observe the browser directly, never a worker key list."""
import time

from fido2.utils import websafe_decode
from fido2.webauthn import (AuthenticationResponse, PublicKeyCredentialUserEntity, RegistrationResponse,
                            ResidentKeyRequirement, UserVerificationRequirement)


def _require(condition):
    if not condition:
        raise PermissionError("Private client observation refused")


class PairObserver:
    """One attempt. The caller pins the FIDO server and revocable binding outside the browser."""

    def __init__(self, server, observe, clock=time.monotonic):
        self.server, self.observe, self.clock = server, observe, clock
        self.binding = observe()
        _require(type(self.binding) is bytes and len(self.binding) == 32)
        self.start = self.last = clock()
        self.user = self.pending = self.candidate = None
        self.verified = []
        self.seen = set()
        self.closed = False

    def close(self):
        self.closed = True
        self.user = self.pending = self.candidate = None
        self.verified.clear()
        self.seen.clear()

    def _check(self):
        now = self.clock()
        _require(not self.closed and self.last <= now < self.start + 600)
        binding = self.observe()
        _require(type(binding) is bytes and binding == self.binding)
        self.last = now
        return now

    def begin(self, options):
        """Check the complete options against a local reconstruction before device interaction."""
        try:
            now = self._check()
            _require(self.pending is None and len(self.verified) < 2 and type(options) is dict)
            challenge = websafe_decode(options["challenge"])
            _require(len(challenge) == 32 and challenge not in self.seen)
            self.seen.add(challenge)
            uv = UserVerificationRequirement.REQUIRED
            if self.candidate is None:
                user = PublicKeyCredentialUserEntity.from_dict(options["user"])
                _require(len(user.id) == 32 and user.name == user.display_name == "T-Career founder")
                _require(self.user is None or user == self.user)
                self.user = user
                expected, state = self.server.register_begin(
                    user, credentials=self.verified, challenge=challenge, user_verification=uv,
                    resident_key_requirement=ResidentKeyRequirement.DISCOURAGED)
            else:
                expected, state = self.server.authenticate_begin(
                    [self.candidate], challenge=challenge, user_verification=uv)
            _require(dict(expected.public_key) == options)
            self.pending = (state, now + 120)
        except Exception:
            self.close()
            raise PermissionError("Private client options refused") from None

    def finish(self, response):
        """Consume a direct WebAuthn response, not the server's account or completion status."""
        try:
            _require(type(response) is dict and self.pending is not None)
            state, deadline = self.pending
            self.pending = None
            _require(self._check() < deadline)
            if self.candidate is None:
                reply = RegistrationResponse.from_dict(response)
                key = self.server.register_complete(state, reply).credential_data
                _require(key and key.credential_id and key.credential_id == reply.raw_id)
                _require(all(key.credential_id != old.credential_id and key.public_key != old.public_key
                             for old in self.verified))
                self.candidate = key
            else:
                reply = AuthenticationResponse.from_dict(response)
                _require(reply.raw_id == self.candidate.credential_id)
                _require(reply.response.user_handle in (None, b"", self.user.id))
                verified = self.server.authenticate_complete(state, [self.candidate], reply)
                _require(verified == self.candidate)
                self.verified.append(verified)
                self.candidate = None
            _require(self._check() < deadline)
        except Exception:
            self.close()
            raise PermissionError("Private client proof refused") from None

    def take(self):
        try:
            self._check()
            _require(len(self.verified) == 2 and self.pending is None and self.candidate is None)
            return [bytes(key).hex() for key in self.verified]
        finally:
            self.close()
