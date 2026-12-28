"""Restricted owner enrollment staging. No access grant, reset or role mutation."""
import base64
import hashlib
import hmac
import io
import json
import secrets
import time
from copy import deepcopy

import jwt
import qrcode
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from cryptography.hazmat.primitives import hashes
from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.db import transaction
from django.views.decorators.debug import sensitive_variables
from fido2.server import Fido2Server, reject_cross_origin
from fido2.webauthn import (
    AttestedCredentialData, AuthenticationResponse, PublicKeyCredentialRpEntity,
    PublicKeyCredentialUserEntity, RegistrationResponse, UserVerificationRequirement,
)
from rest_framework.exceptions import PermissionDenied

from common.audit import AuditService
from common.core_security import held
from .governance import accounts
from .models import HeldEnrollment, StaffIdentityDecision
from .password_reset import allows_email_reset
from .session_security import SessionAuthentication, check_family
from .staff_access import highest


RP = "tcareerjobs.com"
AUDIENCE = "tcareer:held-enrollment:v1"
UV = UserVerificationRequirement.REQUIRED
WAIT = 48 * 3600
ACTIONS = ("begin", "register", "prove", "totp", "confirm_codes", "recheck", "verify_recovery")


def require(ok):
    if not ok:
        raise PermissionDenied("Enrollment unavailable.")


def server(origin):
    require(origin in ("https://tcareerjobs.com", "https://www.tcareerjobs.com"))
    return Fido2Server(
        PublicKeyCredentialRpEntity(id=RP, name="T-Career"), timeout=120000,
        verify_origin=lambda actual: actual == origin, verify_top_origin=reject_cross_origin,
    )


def receipt(proof, policy, user, sid, action, version, now, nonce):
    # The reviewed issuer must verify the pinned installation and recovery contact.
    # No self-asserted request field, staff role or previous lab receipt substitutes.
    claims = jwt.decode(
        proof, policy["public_key"], algorithms=["RS256"], issuer=policy["issuer"],
        audience=AUDIENCE, options={"strict_aud": True, "require": ["exp", "iat", "auth_time"]},
    )
    auth, issued, expires = (claims[k] for k in ("auth_time", "iat", "exp"))
    require(all(type(v) is int for v in (auth, issued, expires))
            and now-300 <= auth <= issued <= now < expires <= issued+120)
    require(claims.get("nonce") == nonce and claims.get("sub") == str(user.pk) and claims.get("sid") == sid
            and claims.get("action") == action and type(claims.get("version")) is int
            and claims["version"] == version and claims.get("binding") == policy["binding"]
            and claims.get("origin") == policy["origin"]
            and isinstance(claims.get("amr"), list)
            and all(k in claims["amr"] for k in ("mfa", "dns", "github", "vps", "contact")))


def digest(salt, value):
    return hashlib.scrypt(value.encode("ascii"), salt=salt, n=2**15, r=8, p=1,
                          maxmem=64*1024*1024, dklen=32).hex()


@sensitive_variables()
def issue_codes(state):
    codes = [f"{i}-" + secrets.token_hex(16) for i in range(8)]
    state.pop("salt", None)
    state["codes"] = {}
    for code in codes:
        salt = secrets.token_bytes(16)
        state["codes"][code[0]] = {"salt": salt.hex(), "digest": digest(salt, code)}
    return codes


@sensitive_variables()
def consume(state, code):
    require(isinstance(code, str) and code.isascii() and len(code) == 34 and code[1] == "-")
    marker = code[0]
    entry = state["codes"].get(marker)
    if isinstance(entry, str):
        # Existing sealed ceremonies must still be able to finish without reissuing codes.
        salt, expected = state["salt"], entry
    else:
        require(isinstance(entry, dict))
        salt, expected = entry["salt"], entry["digest"]
    require(hmac.compare_digest(expected, digest(bytes.fromhex(salt), code)))
    del state["codes"][marker]


def challenge(state, rp, now, operation):
    keys = [AttestedCredentialData(bytes.fromhex(v)) for v in state["keys"]]
    if operation == "register":
        options, request = rp.register_begin(
            PublicKeyCredentialUserEntity(id=bytes.fromhex(state["handle"]), name="T-Career owner"),
            credentials=keys, user_verification=UV,
        )
    else:
        # Require a new signature with the newly registered credential, not either key.
        options, request = rp.authenticate_begin(credentials=keys[-1:], user_verification=UV)
    state.update(step=operation, request=request, until=now+120)
    return dict(options)


@sensitive_variables()
def advance(state, rp, user, sid, now, action, password, response, code):
    if action == "begin":
        require(state["step"] == "new" and password and check_password(password, user.password))
        state.update(handle=secrets.token_hex(32), sid=sid, keys=[], deadline=now+900)
        return challenge(state, rp, now, "register")
    if action == "recheck":
        require(state["step"] == "waiting" and now >= state["ready"]
                and sid != state["initial_session"] and password
                and check_password(password, user.password))
        state.update(sid=sid, deadline=now+300)
        return challenge(state, rp, now, "verify_recovery")
    require(action == state["step"] and sid == state["sid"]
            and now < min(state["deadline"], state["until"]))
    if action == "register":
        reply = RegistrationResponse.from_dict(response)
        key = rp.register_complete(state["request"], reply).credential_data
        require(key is not None and key.credential_id == reply.raw_id)
        for val in state["keys"]:
            prior = AttestedCredentialData(bytes.fromhex(val))
            require(key.credential_id != prior.credential_id and key.public_key != prior.public_key)
        state["keys"].append(bytes(key).hex())
        return challenge(state, rp, now, "prove")
    if action in ("prove", "verify_recovery"):
        reply = AuthenticationResponse.from_dict(response)
        require(reply.response.user_handle in (None, b"", bytes.fromhex(state["handle"])))
        latest = AttestedCredentialData(bytes.fromhex(state["keys"][-1]))
        rp.authenticate_complete(state["request"], [latest], reply)
        del state["request"]
        if action == "verify_recovery":
            consume(state, code)
            state["step"] = "verified_inactive"
            del state["sid"]
            return state["step"]
        if len(state["keys"]) == 1:
            return challenge(state, rp, now, "register")
        seed = secrets.token_bytes(20)
        state.update(seed=seed.hex(), step="totp", until=now+300)
        uri = TOTP(seed, 6, hashes.SHA1(), 30).get_provisioning_uri("Owner", "T-Career")
        png = io.BytesIO()
        qrcode.make(uri).save(png, format="PNG")
        return {"qr_png": base64.b64encode(png.getvalue()).decode("ascii")}
    if action == "totp":
        counter = now // 30
        last = state.get("counter", -1)
        require(counter > last and isinstance(code, str) and code.isascii() and len(code) == 6)
        expected = TOTP(bytes.fromhex(state["seed"]), 6, hashes.SHA1(), 30).generate(now)
        require(hmac.compare_digest(code.encode(), expected))
        state["counter"] = counter
        if counter != last+1:
            return "next_code"
        state.update(step="confirm_codes", until=now+300)
        return {"recovery_codes": issue_codes(state)}
    require(action == "confirm_codes")
    consume(state, code)
    state.update(step="waiting", ready=now+WAIT, initial_session=sid)
    del state["sid"]
    return "waiting"


def held_policy():
    policy = getattr(settings, "HELD_MFA_POLICY", None)
    require(held() and not getattr(settings, "FREE_PILOT", False) and isinstance(policy, dict)
            and all(policy.get(k) for k in (
                "owner", "created", "binding", "origin", "public_key", "issuer", "key")))
    require(isinstance(policy["key"], bytes) and len(policy["key"]) == 32)
    return policy


def require_owner(user, policy):
    require(str(user.pk) == policy["owner"] and highest(user)
            and user.role == "super_admin" and user.is_email_verified
            and not allows_email_reset(user) and user.created_at.isoformat() == policy["created"]
            and not StaffIdentityDecision.objects.filter(holder=user, local_qa=False).exists())


@sensitive_variables()
def associated_data(user, policy, encoded_password):
    return json.dumps([AUDIENCE, str(user.pk), policy["binding"], policy["origin"],
                       user.email, encoded_password, policy["issuer"]]).encode()


@sensitive_variables()
def rewrap_after_password_change(user, previous_hash):
    """Only inside the authenticated change transaction, with the owner row locked."""
    require(transaction.get_connection().in_atomic_block)
    row = HeldEnrollment.objects.select_for_update().filter(owner=user).first()
    if not row:
        return
    policy = held_policy()
    require_owner(user, policy)
    cipher = AESGCM(policy["key"])
    sealed = bytes(row.sealed)
    try:
        payload = cipher.decrypt(sealed[:12], sealed[12:], associated_data(user, policy, previous_hash))
    except (InvalidTag, ValueError):
        raise PermissionDenied("Enrollment unavailable.") from None
    # Rewrap the exact bytes. This is not an issuer decision: no new step,
    # restored codes, session transfer, extended deadline or version change.
    nonce = secrets.token_bytes(12)
    row.sealed = nonce + cipher.encrypt(nonce, payload, associated_data(user, policy, user.password))
    row.save(update_fields=["sealed", "updated_at"])
    AuditService.required(actor=user, target=user, action="owner.enroll.rewrap",
                          source="held enrollment", metadata={"scope": AUDIENCE})


@sensitive_variables()
def stage(access, action, *, issuer, password="", response=None, code=""):
    """Caller supplies authenticated session and a fresh signed operation receipt.

    No settings are installed by default. Versioned receipts must come from an
    external monotonic issuer, never the client or a restored local database.
    """
    require(action in ACTIONS or action == "status")
    policy = held_policy()
    rp = server(policy["origin"])
    auth = SessionAuthentication()
    token = auth.get_validated_token(access)
    sid = token.get("sid")
    subject = auth.get_user(token)
    require(isinstance(sid, str) and sid and str(subject.pk) == policy["owner"])
    with transaction.atomic(durable=True):
        user, = accounts(subject.pk)
        check_family(sid)
        # Authentication can predate a concurrent committed password change.
        require(hmac.compare_digest(subject.password, user.password))
        require_owner(user, policy)
        aad = associated_data(user, policy, user.password)
        cipher = AESGCM(policy["key"])
        row = HeldEnrollment.objects.select_for_update().filter(owner=user).first()
        if row:
            sealed = bytes(row.sealed)
            state = json.loads(cipher.decrypt(sealed[:12], sealed[12:], aad))
        else:
            state = dict(step="new", version=0, errors=0, locked=0)
        now = int(time.time())
        require(now >= state["locked"])
        if action == "status":
            # No credential, challenge or enrollment identifier is ever reissued.
            step = state["step"]
            if step == "verified_inactive":
                return step
            if step == "waiting" or (step == "verify_recovery" and now >= state["until"]):
                if now < state["ready"]:
                    return "waiting"
                return "sign_in" if sid == state["initial_session"] else "recheck"
            if step == "new" or now >= min(state["until"], state["deadline"]):
                return "begin"
            return "pending"
        if state["errors"] and now >= state["last_error"] + 300:
            state["errors"] = 0
        nonce = secrets.token_urlsafe(32)
        context = dict(sub=str(user.pk), sid=sid, origin=policy["origin"], binding=policy["binding"],
                       action=action, version=state["version"], nonce=nonce)
        try:
            proof = issuer(context)
            now = int(time.time())
            receipt(proof, policy, user, sid, action, state["version"], now, nonce)
            token.check_exp()
            check_family(sid)
        except (jwt.PyJWTError, TypeError, ValueError):
            raise PermissionDenied("Enrollment unavailable.") from None
        previous = state["step"]
        if previous == "verify_recovery" and now >= state["until"]:
            state["step"] = "waiting"
            state.pop("request", None)
            state.pop("sid", None)
        elif previous in ("register", "prove", "totp", "confirm_codes") and (
                now >= state["until"] or now >= state["deadline"]):
            for k in tuple(state):
                if k not in ("version", "errors", "locked", "last_error"):
                    del state[k]
            state["step"] = "new"
        # An interrupted proof must not mutate pending keys or consume recovery codes.
        candidate = deepcopy(state)
        try:
            result = advance(candidate, rp, user, sid, now, action, password, response, code)
        except (PermissionDenied, InvalidSignature, ValueError, TypeError, KeyError, IndexError, AttributeError):
            result = None
            if state["step"] == "verify_recovery":
                # A rejected recovery attempt needs a fresh signed challenge.
                state["step"] = "waiting"
                state.pop("request", None)
                state.pop("sid", None)
            state["last_error"] = now
            state["errors"] += 1
            if state["errors"] >= 5:
                state.update(locked=now+300, errors=0)
        else:
            state = candidate
        state["version"] += 1
        nonce = secrets.token_bytes(12)
        sealed = nonce + cipher.encrypt(nonce, json.dumps(state).encode(), aad)
        HeldEnrollment.objects.update_or_create(owner=user, defaults={"sealed": sealed})
        AuditService.required(actor=user, target=user, action="owner.enroll." + action,
                              source="held enrollment", previous=previous, result=state["step"],
                              outcome="denied" if result is None else "success",
                              metadata={"version": state["version"], "scope": AUDIENCE})
    require(result is not None)
    return result
