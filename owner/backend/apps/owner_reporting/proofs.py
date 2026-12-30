"""Server-only verification. No browser-provided identity, key, recipient or URL."""
from base64 import b64encode, urlsafe_b64encode
from dataclasses import dataclass
from hashlib import sha256
from http.client import HTTPSConnection, HTTPException
import json
import re
import secrets
import time
from urllib.parse import urlencode

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.views.decorators.debug import sensitive_variables
from fido2.server import Fido2Server, reject_cross_origin
from fido2.webauthn import AttestedCredentialData, PublicKeyCredentialRpEntity, UserVerificationRequirement

from common.core_security import held
from .github_storage import bound_secret, read_credential

AUDIENCE = "tcareer:installation-reporting:v1"
ROLES = ("student", "instructor", "recruiter")


def require(condition):
    if not condition:
        raise PermissionDenied("Owner reporting unavailable.")


def fingerprint(*items):
    raw = json.dumps(items, separators=(",", ":"), sort_keys=True, allow_nan=False)
    return sha256(raw.encode()).hexdigest()


@dataclass(frozen=True, repr=False)
class Policy:
    installation: str
    epoch: str
    origin: str
    owner_id: int
    repository_id: int
    client_id: str
    gmail: str
    deployment_key: bytes
    receipt_key: bytes
    credentials: tuple[bytes, bytes]
    valid_until: int

    @property
    def devices(self):
        return [AttestedCredentialData(item) for item in self.credentials]

    @property
    def callback(self):
        return self.origin + "/owner/github/callback"

    @property
    def pin(self):
        return fingerprint(AUDIENCE, self.installation, self.epoch, self.origin,
                           self.owner_id, self.repository_id, self.client_id, self.gmail,
                           self.deployment_key.hex(), self.receipt_key.hex(),
                           [item.hex() for item in self.credentials], self.valid_until, ROLES)

    def validate(self):
        require(self.origin == "https://tcareerjobs.com")
        require(all(type(v) is int and v > 0 for v in (self.repository_id, self.owner_id, self.valid_until)))
        require(int(time.time()) < self.valid_until and self.client_id)
        require(self.installation != self.epoch and all(re.fullmatch("[a-f0-9]{64}", item)
                for item in (self.installation, self.epoch)))
        require(re.fullmatch(r"[a-z0-9]{6,30}@gmail\.com", self.gmail))
        require(len(self.deployment_key) == len(self.receipt_key) == 32
                and self.deployment_key != self.receipt_key)
        devices = self.devices
        require(len(devices) == 2 and all(c.credential_id for c in devices)
                and devices[0].credential_id != devices[1].credential_id
                and devices[0].public_key != devices[1].public_key)


def active_policy():
    policy = getattr(settings, "OWNER_REPORTING_POLICY", None)
    require(getattr(settings, "OWNER_NOTICE_APPROVAL", None) is None
            and getattr(settings, "OWNER_REPORTING_ENABLED", None) is True
            and getattr(settings, "CORE_PRIVILEGE_HOLD", None) is False and not held()
            and isinstance(policy, Policy))
    policy.validate()
    check = getattr(settings, "OWNER_CURRENT_RELEASE", None)
    if check is not None:
        require(callable(check) and check(policy.pin) is True)
    return policy


def server():
    return Fido2Server(PublicKeyCredentialRpEntity(id="tcareerjobs.com", name="T-Career"),
                       verify_origin=lambda origin: origin == "https://tcareerjobs.com",
                       verify_top_origin=reject_cross_origin, timeout=120000)


def passkey_options(policy, challenge):
    return server().authenticate_begin(policy.devices, challenge=bytes.fromhex(challenge),
                                       user_verification=UserVerificationRequirement.REQUIRED)


def verify_confirmation(key, kind, challenge, signature):
    # The deployment operator and receipt issuer sign different purposes.
    message = bytes.fromhex(fingerprint(AUDIENCE, kind, challenge))
    Ed25519PublicKey.from_public_bytes(key).verify(signature, message)


@sensitive_variables()
def github_request(host, path, *, form=None, bearer=None, revoke=None):
    # Hard-coded hosts only; never follow redirects or return provider errors to the UI.
    headers = {"Accept": "application/json", "User-Agent": "T-Career-owner-verification"}
    require(sum(item is not None for item in (form, bearer, revoke)) == 1)
    if revoke is not None:
        client, secret, token = revoke
        require(host == "api.github.com" and re.fullmatch(r"[A-Za-z0-9_-]{20}", client)
                and path == f"/applications/{client}/token")
        headers["Authorization"] = "Basic " + b64encode(f"{client}:{secret}".encode("ascii")).decode()
        headers["Content-Type"] = "application/json"
        method, body = "DELETE", json.dumps({"access_token": token})
    elif bearer:
        require(host == "api.github.com" and re.fullmatch(r"/(user|repositories/[0-9]+)", path))
        headers["Authorization"] = "Bearer " + bearer
        method, body = "GET", None
    else:
        require(host == "github.com" and path == "/login/oauth/access_token" and form)
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        method, body = "POST", urlencode(form)
    connection = HTTPSConnection(host, timeout=5)
    try:
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        if revoke is not None:
            require(response.status == 204)
            return
        require(response.status == 200)
        raw = response.read(65537)
        require(len(raw) <= 65536)
        result = json.loads(raw)
        require(type(result) is dict)
        return result
    except (OSError, HTTPException, ValueError):
        raise PermissionDenied("GitHub verification unavailable.") from None
    finally:
        connection.close()


def authorization_url(policy, state, verifier):
    pkce = urlsafe_b64encode(sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return "https://github.com/login/oauth/authorize?" + urlencode(dict(
        client_id=policy.client_id, redirect_uri=policy.callback, state=state,
        code_challenge=pkce, code_challenge_method="S256", scope="", allow_signup="false"))


@sensitive_variables()
def github_secret(policy):
    require(not settings.DEBUG and not hasattr(settings, "OWNER_GITHUB_CLIENT_SECRET"))
    try:
        return bound_secret(read_credential(), policy.client_id)
    except OSError:
        raise PermissionDenied("Owner reporting unavailable.") from None


@sensitive_variables()
def verify_github(policy, expected_state, verifier, state, code):
    require(isinstance(state, str) and secrets.compare_digest(state, expected_state)
            and isinstance(code, str) and 0 < len(code) <= 512)
    secret = github_secret(policy)
    result = github_request("github.com", "/login/oauth/access_token", form=dict(
        client_id=policy.client_id, client_secret=secret, redirect_uri=policy.callback,
        code_verifier=verifier, code=code))
    token = result.get("access_token")
    require(isinstance(token, str) and re.fullmatch("[A-Za-z0-9_.~-]{16,512}", token))
    try:
        require("error" not in result and result.get("scope") == "" and result.get("token_type") == "bearer")
        _verify_owner(policy, token)
    finally:
        # Revoke this single grant's token, never the application or other sessions.
        github_request("api.github.com", f"/applications/{policy.client_id}/token",
                       revoke=(policy.client_id, secret, token))


@sensitive_variables()
def _verify_owner(policy, token):
    actor = github_request("api.github.com", "/user", bearer=token)
    require(actor.get("type") == "User" and type(actor.get("id")) is int
            and actor["id"] == policy.owner_id)
    repo = github_request("api.github.com", "/repositories/" + str(policy.repository_id), bearer=token)
    owner = repo.get("owner")
    require(type(repo.get("id")) is int and repo["id"] == policy.repository_id
            and type(owner) is dict and owner.get("type") == "User"
            and type(owner.get("id")) is int and owner["id"] == policy.owner_id
            and repo.get("archived") is False and repo.get("disabled") is False
            and repo.get("fork") is False and repo.get("private") is False)
