"""Read-only post-enforcement preflight, not permission to deploy or reset.

Use a dedicated unprivileged process with only scope.json and the local evidence
broker. Never accept a saved observation or the enrollment issuer's private key.
"""
import json
import os
from pathlib import Path
import secrets
import sys
import time

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from enrollment_issuer import check_release, require
from issuer_host import credential, observations


AUDIENCE = "tcareer:enforced-rollback:v1"


def check(scope, observe):
    signer = serialization.load_pem_public_key(scope["observer_keys"]["vps"].encode("ascii"))
    require(isinstance(signer, Ed25519PublicKey))
    request = dict(sub=scope["owner"], binding=scope["binding"], origin=scope["origin"],
                   action="check_enforced_rollback", nonce=secrets.token_urlsafe(32),
                   running=scope["running"], fallback=scope["fallback"])
    require(request["sub"] and request["binding"]
            and request["origin"] in ("https://tcareerjobs.com", "https://www.tcareerjobs.com"))
    proof = observe(request.copy(), scope["broker_uid"])["vps"]
    claims = jwt.decode(proof, signer, algorithms=["EdDSA"], audience=AUDIENCE, issuer="vps",
                        options={"strict_aud": True, "require": ["iat", "exp"]})
    require(all(claims.get(k) == value for k, value in request.items()))
    now = int(time.time())
    issued, expires = claims["iat"], claims["exp"]
    require(type(issued) is int and type(expires) is int and issued <= now < expires <= issued+60)
    require(claims.get("verified") is True and claims.get("suspended") is False)
    current, external = claims.get("current_version"), claims.get("external_next_version")
    require(type(current) is int and type(external) is int and current == external and current > 0)
    check_release(claims.get("release"), running=scope["running"], fallback=scope["fallback"],
                  enforced=True)


def main():
    try:
        uid = os.geteuid()
        require(uid > 0)
        path = Path(os.environ["CREDENTIALS_DIRECTORY"])
        require(path.is_absolute() and path.resolve(strict=True) == path)
        scope = json.loads(credential(path / "scope.json", uid))
        require(type(scope["broker_uid"]) is int and scope["broker_uid"] > 0
                and len({uid, scope["broker_uid"], scope["web_uid"]}) == 3)
        check(scope, observations)
    except Exception:
        print("HOLD: enforced rollback not verified.")
        return 1
    print("Enforced rollback evidence verified. No switch performed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
