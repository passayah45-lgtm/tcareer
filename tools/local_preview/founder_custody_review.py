"""Sole-controller acceptance on the isolated test DB. No route, staff decision or live grant."""
import hashlib
import hmac
import json
import secrets
import time
from datetime import timedelta

import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.apps.registry import Apps
from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.db import models, transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import UntypedToken

from apps.users.governance import accounts
from apps.users.password_reset import PasswordResetToken
from apps.users.session_security import SessionAuthentication, check_family
from apps.users.staff_access import highest, identity
from common.audit import AuditService
from founder_accounts_review import FounderAccounts
from founder_bootstrap_review import ADDRESS, TARGETS, WINDOW, check_observers, require, verify_observations
from founder_mfa_review import Candidate, generator, recovery_codes
from founder_security_settings import consume_stored, notify, require_lab

WAIT = 48 * 3600
ISSUER = "https://assurance.example.invalid"
AUDIENCE = "tc-owner-acceptance-v1"


class Claim(models.Model):
    owner = models.UUIDField(primary_key=True)
    phase = models.CharField(max_length=24, default="new")
    pin = models.CharField(max_length=64)
    ready = models.BigIntegerField(default=0)
    failures = models.PositiveSmallIntegerField(default=0)
    locked = models.BigIntegerField(default=0)
    pending = models.JSONField(default=dict)
    device = models.JSONField(default=dict)

    class Meta:
        apps = Apps([])
        app_label = "founder_lab"


class Custody:
    """Server-pinned lab inputs. A signed gateway assertion is evidence, not a platform role."""

    def __init__(self, owner, controller, roster, observers, gateway, key):
        require_lab()
        check_observers(observers)
        require(isinstance(gateway, RSAPublicKey) and gateway.key_size >= 2048 and len(key) == 32)
        self.owner, self.controller = owner, controller
        self.roster, self.observers = dict(roster), dict(observers)
        self.gateway, self.key = gateway, key
        require(self.roster.get("super_admin") == owner and len(set(self.roster.values())) == 5)

    def _holder(self):
        rows = accounts(*self.roster.values())
        require(all(self.roster.get(u.role) == u.pk and u.is_active and u.is_email_verified
                    and u.email.endswith("@example.invalid") for u in rows))
        FounderAccounts(self.controller, rows)
        user = next(u for u in rows if u.pk == self.owner)
        require(highest(user) and user.email == "owner@example.invalid" and identity(user) is None)
        require(all(not (u.is_staff or u.is_superuser) for u in rows if u.pk != user.pk))
        material = [str(self.controller), ADDRESS, self.gateway.public_numbers().n,
                    sorted((str(u.pk), u.role, u.email, u.username, u.password) for u in rows),
                    sorted((k, v.public_bytes_raw().hex()) for k, v in self.observers.items())]
        pin = hmac.digest(self.key, json.dumps(material).encode(), "sha256").hex()
        return user, pin

    def _subject(self, access):
        auth = SessionAuthentication()
        token = auth.get_validated_token(access)
        require(token.get("sid") and auth.get_user(token).pk == self.owner)
        user, pin = self._holder()
        check_family(token["sid"])
        return user, pin, token["sid"]

    def _signed(self, assertion, nonce, sid, purpose):
        proof = jwt.decode(assertion, self.gateway, algorithms=["RS256"], issuer=ISSUER, audience=AUDIENCE,
                           options={"require": ["iat", "exp", "auth_time", "sub", "sid", "amr", "nonce",
                                                "purpose", "devices"]})
        now = int(time.time())
        require(all(type(proof[k]) is int for k in ("iat", "exp", "auth_time")))
        require(proof["sub"] == str(self.owner) and proof["sid"] == sid and proof["nonce"] == nonce
                and proof["purpose"] == purpose and isinstance(proof["amr"], list)
                and {"mfa", "webauthn", "user_verified"}.issubset(proof["amr"])
                and now - 120 <= proof["auth_time"] <= proof["iat"] <= now < proof["exp"] <= proof["iat"] + 120)
        devices = proof["devices"]
        expected = 1 if purpose == "recovery_freeze" else 2
        require(isinstance(devices, list) and len(devices) == expected
                and all(isinstance(d, str) and 16 <= len(d) <= 128 for d in devices)
                and len(set(devices)) == expected)
        return sorted(hashlib.sha256(d.encode()).hexdigest() for d in devices)

    def recovery_freeze(self, assertion, recovery_code):
        """Lost primary: one bound authenticator plus one offline code. No login or reset."""
        require_lab()
        with transaction.atomic():
            user, pin = self._holder()
            row = Claim.objects.select_for_update().get(owner=user.pk)
            now = int(time.time())
            require(hmac.compare_digest(row.pin, pin) and row.phase == "control_proved" and now >= row.locked)
            try:
                device, = self._signed(assertion, row.device["recovery_nonce"], "no-session", "recovery_freeze")
                require(device in row.device["devices"] and consume_stored(row.device["backups"], recovery_code))
            except (PermissionDenied, jwt.InvalidTokenError):
                row.device["recovery_nonce"] = secrets.token_hex(32)
                row.failures += 1
                if row.failures >= 5:
                    row.locked, row.failures = now + WINDOW, 0
                ok = False
            else:
                revoke_sessions(user)
                row.phase, row.ready = "frozen", now + WAIT
                del row.device["recovery_nonce"]
                ok = True
            row.save()
            AuditService.required(actor=user, target=user, action="qa.custody.recovery",
                                  source="isolated custody acceptance", result=row.phase,
                                  outcome="success" if ok else "denied",
                                  metadata={"controller": str(self.controller), "scope": AUDIENCE})
            if ok or row.locked > now:
                notify("Synthetic recovery freeze or lock. No login issued.")
        require(ok)
        return "frozen"

    def run(self, access, action, value="", *, proofs=None, assertion=None):
        require_lab()
        require(action in {"begin", "prove", "mail", "otp", "save", "confirm", "freeze"})
        require(isinstance(value, str) and len(value) <= 512)
        with transaction.atomic():
            user, pin, sid = self._subject(access)
            row, _ = Claim.objects.select_for_update().get_or_create(owner=user.pk, defaults={"pin": pin})
            now = int(time.time())
            require(hmac.compare_digest(row.pin, pin) and now >= row.locked)
            prior = row.phase
            try:
                with transaction.atomic():
                    result = self._advance(row, user, sid, now, action, value, proofs, assertion)
            except (PermissionDenied, jwt.InvalidTokenError):
                row.refresh_from_db()
                result = False
                row.failures += 1
                if row.failures >= 5:
                    row.locked, row.failures = now + WINDOW, 0
                    notify("Synthetic owner verification locked.")
            row.save()
            AuditService.required(actor=user, target=user, action="qa.custody." + action,
                                  source="isolated custody acceptance", previous=prior, result=row.phase,
                                  outcome="denied" if result is False else "success",
                                  metadata={"controller": str(self.controller), "scope": AUDIENCE})
            if result == "frozen":
                notify("Synthetic case frozen. No authorization.")
            elif result == "waiting":
                notify("Synthetic setup pending for 48 hours. No access granted.")
            elif result == "control_proved":
                notify("Synthetic control confirmed. Not an independent decision or account grant.")
        require(result is not False)
        return result

    def _advance(self, row, user, sid, now, action, value, proofs, assertion):
        p = row.pending
        if action == "begin":
            require(row.phase in ("new", "waiting") and now >= row.ready and check_password(value, user.password))
            require(not p or now >= p["until"])
            nonce = secrets.token_hex(32)
            row.pending = {"nonce": nonce, "until": now + WINDOW,
                           "session": hmac.digest(self.key, sid.encode(), "sha256").hex()}
            return nonce
        if action == "freeze":
            require(row.phase in ("waiting", "control_proved") and check_password(value, user.password))
            revoke_sessions(user, sid)
            row.phase, row.pending = "frozen", {}
            return row.phase
        require(p and p["until"] - WINDOW <= now < p["until"]
                and p["session"] == hmac.digest(self.key, sid.encode(), "sha256").hex())
        if action == "prove":
            require("devices" not in p)
            verify_observations(self.observers, proofs, lambda name: challenge(p["nonce"], name))
            devices = self._signed(assertion, p["nonce"], sid, row.phase)
            require(not row.device or row.device["devices"] == devices)
            code = secrets.token_urlsafe(24)
            notify(code)
            p.update(devices=devices, mail=hmac.digest(self.key, code.encode(), "sha256").hex())
            return "receipt_required"
        if action == "mail":
            require("mail" in p and hmac.compare_digest(
                p["mail"], hmac.digest(self.key, value.encode(), "sha256").hex()))
            del p["mail"]
            if row.phase == "waiting":
                p["receipt"] = True
                return "fresh_otp_required"
            device, qr = Candidate.enroll(str(user.pk), self.key, now)
            p["sealed"] = device.sealed.hex()
            return qr
        if action == "save":
            require("backups" in p and consume_stored(p["backups"], value))
            row.device = {k: p[k] for k in ("devices", "backups", "sealed", "step")}
            row.phase, row.ready, row.pending = "waiting", now + WAIT, {}
            return row.phase
        require(action in {"confirm", "otp"})
        final = action == "confirm"
        require((final and row.phase == "waiting" and p.get("receipt")) or
                (not final and row.phase == "new" and "sealed" in p and "backups" not in p))
        data = row.device if final else p
        sealed = bytes.fromhex(data["sealed"])
        seed = AESGCM(self.key).decrypt(sealed[:12], sealed[12:], ("tc-mfa-v1:" + str(user.pk)).encode())
        step = now // 30
        require(step > data.get("step", -1) and hmac.compare_digest(generator(seed).generate(now), value.encode()))
        consecutive = step == data.get("step", -2) + 1
        data["step"] = step
        if final:
            row.device["recovery_nonce"] = secrets.token_hex(32)
            row.phase, row.pending = "control_proved", {}
            return row.phase
        if not consecutive:
            return "next_step"
        backups, codes = recovery_codes()
        p["backups"] = {i: [salt.hex(), hashed.hex()] for i, (salt, hashed) in backups.items()}
        return codes


def challenge(nonce, name):
    return json.dumps([AUDIENCE, name, TARGETS[name], nonce]).encode()


def revoke_sessions(user, sid=None):
    """Revoke the test subject's root and rotated refresh families together."""
    require_lab()
    require(user.email == "owner@example.invalid" and transaction.get_connection().in_atomic_block)
    instant = timezone.now()
    families = {sid} if sid else set()
    for token in OutstandingToken.objects.select_for_update().filter(user=user, expires_at__gt=instant):
        if token.jti.startswith("session:"):
            continue
        BlacklistedToken.objects.get_or_create(token=token)
        families.add(token.jti)
        # A rotated row may be all that survives of an old family. The trusted
        # ledger supplies the token; parse only with the configured verifier.
        if token.token:
            verified = UntypedToken(token.token)
            require(str(verified["user_id"]) == str(user.pk))
            families.add(verified.get("sid") or verified["jti"])
    lifetime = max(settings.SIMPLE_JWT.get(k, timedelta(days=1))
                   for k in ("REFRESH_TOKEN_LIFETIME", "ACCESS_TOKEN_LIFETIME"))
    for family in sorted(families):
        marker, _ = OutstandingToken.objects.get_or_create(
            jti="session:" + family, defaults={"user": user, "token": "", "created_at": instant,
                                              "expires_at": instant + lifetime})
        require(marker.user_id == user.pk)
        BlacklistedToken.objects.get_or_create(token=marker)
    PasswordResetToken.objects.filter(user=user, used_at=None).update(used_at=instant)
