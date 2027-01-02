"""Offline TC-PHOTO-1 drill. No AWS client, key discovery, files or live database."""
import base64
import hmac
import json
import re
from datetime import datetime, timezone
from uuid import UUID

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from apps.profiles.still_image import jpeg_size, still
from vault import Hold, MIB, PHOTO, require


def verify_photos(packet, stamp, private, media_key, expected):
    """Match a fetched version to the isolated database's non-empty owner/ref map."""
    try:
        return _verify(packet, stamp, private, media_key, expected)
    except Exception:
        # Never propagate decrypted values, file references or decoder details.
        raise Hold("photo recovery failed") from None


def _verify(packet, stamp, private, media_key, expected):
    require(type(expected) is dict and expected, "missing manifest")
    require(isinstance(private, rsa.RSAPrivateKey) and private.key_size == 3072
            and len(media_key) == 32, "recovery keys")
    require(469 <= len(packet) <= 64 * MIB and packet.startswith(PHOTO), "envelope")
    require(hmac.compare_digest(packet[-32:], hmac.digest(media_key, packet[:-32], "sha256")),
            "authentication")
    boundary = len(PHOTO) + private.key_size // 8
    header = packet[:boundary + 12]
    secret = private.decrypt(packet[len(PHOTO):boundary], padding.OAEP(
        mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=PHOTO))
    require(len(secret) == 32, "archive key")
    raw = AESGCM(secret).decrypt(header[-12:], packet[len(header):-32], header)
    capture, records = json.loads(raw)
    require(type(capture) is int and datetime.fromtimestamp(
        capture, timezone.utc).strftime("%Y%m%dT%H%M%SZ") == stamp, "capture time")
    require(type(records) is list and len(records) == len(expected), "manifest size")

    seen = set()
    total = 0
    box = AESGCM(media_key)
    for owner, ref, encoded in records:
        require(str(UUID(owner)) == owner and owner not in seen and expected.get(owner) == ref
                and re.fullmatch(rf"vps-learner-photos/{owner}/[a-f0-9]{{32}}\.jpg", ref),
                "owner reference")
        seen.add(owner)
        blob = base64.b64decode(encoded, validate=True)
        total += len(blob)
        require(28 < len(blob) <= 5 * MIB + 28 and total <= 32 * MIB, "photo size")
        data = box.decrypt(blob[:12], blob[12:], ref.encode("ascii"))
        require(max(jpeg_size(data)) <= 768, "dimensions")
        still(data, "JPEG", photo=True, check_only=True)
    return len(seen)
