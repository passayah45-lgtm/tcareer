"""Offline security-settings rehearsal on disposable PostgreSQL only. No HTTP or grant path."""
import hashlib
import hmac
import json
import secrets
import time

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.apps.registry import Apps
from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.core.mail import EmailMessage
from django.core.mail.backends.locmem import EmailBackend
from django.db import connection, models, transaction
from rest_framework.exceptions import PermissionDenied

from apps.users.governance import accounts
from apps.users.session_security import SessionAuthentication, check_family
from apps.users.staff_access import highest, identity
from common.audit import AuditService
from common.core_security import held
from founder_bootstrap_review import ADDRESS, TARGETS, WINDOW, check_observers, require, verify_observations
from founder_mfa_review import Candidate, consume_code, generator, recovery_codes
from founder_recovery_review import unambiguous_approval


def require_lab():
    db = connection.settings_dict
    require(settings.DEPLOY_ENVIRONMENT == "test"
            and connection.vendor == "postgresql" and db["HOST"] == "127.0.0.1"
            and db["NAME"] == "test_tc_founder_regression_04"
            and getattr(settings, "CLASSROOM_LOCAL", False) and held()
            and not getattr(settings, "FREE_PILOT", False)
            and settings.EMAIL_BACKEND == "django.core.mail.backends.locmem.EmailBackend")


class Staging(models.Model):
    """Only the QA fixture creates this table. Never part of the application's models."""

    owner = models.UUIDField(primary_key=True)
    phase = models.CharField(max_length=24, default="idle")
    attempts = models.PositiveSmallIntegerField(default=0)
    blocked_until = models.BigIntegerField(default=0)
    next_mail = models.BigIntegerField(default=0)
    issued = models.BigIntegerField(default=0)
    data = models.JSONField(default=dict)
    prior_device = models.JSONField(default=dict)

    class Meta:
        apps = Apps([])
        app_label = "founder_lab"

    def discard_pending(self):
        if self.phase == "staged_inactive":
            return
        self.data, self.prior_device = self.prior_device, {}
        self.phase = "staged_inactive" if self.data else "idle"


def consume_stored(backups, code):
    decoded = {i: (bytes.fromhex(salt), bytes.fromhex(digest)) for i, (salt, digest) in backups.items()}
    if not consume_code(decoded, code):
        return False
    del backups[code.partition("-")[0]]
    return True


def challenge(nonce, name):
    return json.dumps(["tc-settings-qa:v1", name, TARGETS[name], nonce]).encode()


def notify(message):
    require(EmailMessage("Synthetic settings review", message, "review@example.invalid",
                         [ADDRESS], connection=EmailBackend()).send() == 1)


class RestrictedSettings:
    """Trusted test harness pins the principals and keys. The applicant supplies none of them."""

    def __init__(self, owner, verifier, keys, wrapping_key, *, recovery_review_key=None):
        require_lab()
        self.owner = owner
        self.verifier = verifier
        self.keys = dict(keys)
        check_observers(self.keys)
        require(len(wrapping_key) == 32)
        self.key = wrapping_key
        self.reviewer = recovery_review_key
        if self.reviewer is not None:
            require(isinstance(self.reviewer, Ed25519PublicKey)
                    and self.reviewer not in self.keys.values())

    def _subject(self, access):
        auth = SessionAuthentication()
        token = auth.get_validated_token(access)
        user = auth.get_user(token)
        require(token.get("sid") and user.pk == self.owner)
        decision = identity(user)
        ids = [user.pk]
        if decision:
            ids.append(decision.verifier_id)
        user, *reviewers = accounts(*ids)
        check_family(token["sid"])
        require(highest(user) and user.role == "super_admin" and user.is_email_verified
                and user.email == "owner@example.invalid" and identity(user) == decision)
        if not decision:
            return user, None, "independent_review_required"
        reviewer = reviewers[0]
        if not (unambiguous_approval(user, decision)
                and reviewer.pk == self.verifier and reviewer.pk != user.pk
                and highest(reviewer) and reviewer.is_email_verified
                and reviewer.email == "reviewer@example.invalid"):
            return user, None, "review_blocked"
        fields = [str(user.pk), str(reviewer.pk), str(decision.pk), user.password,
                  user.email, token["sid"], ADDRESS]
        binding = hmac.digest(self.key, json.dumps(fields).encode(), "sha256").hex()
        return user, binding, "eligible_for_rehearsal"

    def _review_pin(self):
        if self.reviewer is None:
            return None
        raw = self.reviewer.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        return hashlib.sha256(raw).hexdigest()

    def run(self, access, action="status", value="", proofs=None, *, recovery_code=None):
        require_lab()
        require(isinstance(value, str) and len(value) <= 512)
        with transaction.atomic():
            user, binding, status = self._subject(access)
            row = Staging.objects.select_for_update().filter(owner=user.pk).first()
            now = int(time.time())
            pending = row and row.phase not in {"idle", "staged_inactive"}
            invalid = pending and (not binding or (row.prior_device and
                                   row.data.get("review_pin") != self._review_pin()))
            stale = pending and (invalid or not 0 <= now - row.issued < WINDOW)
            if action == "status" and not stale:
                if not binding or not row:
                    return status
                return "locked" if now < row.blocked_until else row.phase
            require(stale or (binding and action in {
                "begin", "recover", "resume", "send", "address", "device", "confirm", "cancel",
                "restart_device", "reissue"
            }))
            if row is None:
                require(action == "begin")
                row = Staging(owner=user.pk)
            require(now >= row.blocked_until)
            if not stale:
                require((row.phase == "staged_inactive") == (action == "recover"))
            prior = row.phase
            if stale:
                row.discard_pending()
                event, result = "invalidated" if invalid else "expired", False
            else:
                result = self._step(row, user, binding, action, value, proofs, now, recovery_code)
                event = {"recover": "recovery_pending", "resume": "resumed",
                         "cancel": "cancelled"}.get(action, row.phase)
                if result is False:
                    row.attempts += 1
                    event = "denied"
                    if row.attempts >= 5:
                        row.blocked_until = now + WINDOW
                        row.discard_pending()
                        row.attempts = 0
                        event = "locked"
            row.save()
            AuditService.required(actor=user, target=user, action="qa.settings." + event,
                                  source="local restricted settings", previous=prior, result=row.phase,
                                  outcome="denied" if result is False else "success")
            if action == "status" and stale:
                return row.phase if binding and row.phase == "staged_inactive" else status
            if action == "send" and result is not False:
                notify(result)
                result = "address_pending"
            elif event in {"locked", "staged_inactive", "recovery_pending", "reissue_pending"}:
                notify("Local settings review: " + event + ". No access granted.")
        # Commit the attempt budget and denial audit before raising.
        if result is False:
            raise PermissionDenied()
        return result

    def _challenges(self, row):
        challenges = {name: challenge(nonce, name) for name, nonce in row.data["nonces"].items()}
        if row.prior_device:
            # An independent recovery decision is not an infrastructure proof.
            challenges["review"] = json.dumps([
                "tc-replace-inactive-device-qa:v2", str(self.owner), str(self.verifier),
                "reissue" if row.data.get("restarted") else "initial", row.data["review_pin"],
                row.data["case"], row.data["binding"], row.issued + WINDOW,
            ]).encode()
        return challenges

    def _step(self, row, user, binding, action, value, proofs, now, recovery_code):
        data = row.data
        if action in {"begin", "recover"}:
            if action == "begin":
                require(row.phase == "idle" and not row.prior_device)
            else:
                require(self.reviewer is not None and data["contact"] == ADDRESS and now >= row.next_mail)
            if not check_password(value, user.password):
                return False
            if action == "recover":
                if not consume_stored(data["backups"], recovery_code):
                    return False
                # Lock and retain the old inactive device until the final atomic swap.
                row.prior_device = data
                data = row.data = {"case": secrets.token_urlsafe(32), "review_pin": self._review_pin()}
            row.phase, row.issued = "controls_pending", now
            data["binding"] = binding
            data["nonces"] = {name: secrets.token_urlsafe(32) for name in TARGETS}
            return self._challenges(row)

        require(row.phase != "idle" and hmac.compare_digest(binding, data["binding"]))
        if action == "cancel":
            row.discard_pending()
            return "cancelled"
        if action == "resume":
            require(row.prior_device)
            return self._challenges(row) if check_password(value, user.password) else False
        if action == "restart_device":
            # One lost-response restart after address confirmation. Keep the original
            # deadline, attempt budget and prior device; never redisplay a secret.
            require(row.prior_device and not data.get("restarted")
                    and row.phase in {"first_totp", "second_totp", "backup_pending"})
            if not check_password(value, user.password):
                return False
            row.data = {"case": data["case"], "binding": binding, "restarted": True,
                        "review_pin": data["review_pin"],
                        "nonces": {name: secrets.token_urlsafe(32) for name in TARGETS}}
            row.phase = "reissue_pending"
            return self._challenges(row)
        try:
            if row.prior_device:
                require(self.reviewer is not None and isinstance(proofs, dict))
                proofs = proofs.copy()
                signature = proofs.pop("review", None)
                require(isinstance(signature, bytes) and len(signature) == 64)
                self.reviewer.verify(signature, self._challenges(row)["review"])
            verify_observations(self.keys, proofs, lambda name: challenge(data["nonces"][name], name))
        except (PermissionDenied, InvalidSignature):
            return False

        if action == "send":
            require(row.phase == "controls_pending" and now >= row.next_mail)
            row.next_mail = now + WINDOW
            code = secrets.token_urlsafe(24)
            data["mail"] = hmac.digest(self.key, code.encode(), "sha256").hex()
            row.phase = "address_pending"
            return code
        if action in {"address", "reissue"}:
            if action == "address":
                require(row.phase == "address_pending")
                if not hmac.compare_digest(data["mail"], hmac.digest(self.key, value.encode(), "sha256").hex()):
                    return False
                del data["mail"]
            else:
                require(row.prior_device and data.get("restarted") and row.phase == "reissue_pending")
            data["device"] = str(user.pk) + ":" + secrets.token_hex(12)
            device, qr = Candidate.enroll(data["device"], self.key, now)
            data["sealed"] = device.sealed.hex()
            row.phase = "first_totp"
            return qr
        if action == "device":
            require(row.phase in {"first_totp", "second_totp"})
            sealed = bytes.fromhex(data["sealed"])
            seed = AESGCM(self.key).decrypt(sealed[:12], sealed[12:],
                                            ("tc-mfa-v1:" + data["device"]).encode())
            step = now // 30
            if not hmac.compare_digest(generator(seed).generate(now), value.encode()):
                return False
            if row.phase == "second_totp" and step <= data["step"]:
                return False
            consecutive = step == data.get("step", -2) + 1
            data["step"] = step
            if not consecutive:
                row.phase = "second_totp"
                return "next_time_step_required"
            hashes, codes = recovery_codes()
            data["backups"] = {i: [salt.hex(), hashed.hex()] for i, (salt, hashed) in hashes.items()}
            row.phase = "backup_pending"
            return codes

        require(action == "confirm" and row.phase == "backup_pending")
        if not consume_stored(data["backups"], value):
            return False
        row.data = {k: data[k] for k in ("sealed", "device", "backups", "step")}
        row.data["contact"] = ADDRESS
        row.prior_device = {}
        row.attempts = 0
        row.phase = "staged_inactive"
        return row.phase
