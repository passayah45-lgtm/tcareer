"""Loopback demonstration only. No network, object store or shared PDF cache."""
import logging
import os
import secrets
import subprocess
from pathlib import Path
from threading import BoundedSemaphore

from django.template.loader import render_to_string
from .services import _generate_qr_base64

slot = BoundedSemaphore(1)


def render(award, origin):
    if not slot.acquire(blocking=False):
        return None
    try:
        url = f"{origin}/verify/{award.cert_number}"
        html = render_to_string("certificates/demonstration.html", dict(
            award=award, data=award.evidence, url=url, qr=_generate_qr_base64(url), nonce=secrets.token_urlsafe(20)))
        env = {k: v for k, v in os.environ.items() if k.upper() in {
            "PATH", "SYSTEMROOT", "TEMP", "TMP", "LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "USERPROFILE"}}
        script = Path(__file__).resolve().parents[3] / "frontend" / "tests" / "print-demonstration.mjs"
        result = subprocess.run(["node", str(script)], input=html.encode(), env=env,
                                capture_output=True, timeout=25, check=True)
        if result.stdout.startswith(b"%PDF-"):
            return result.stdout
    except (OSError, subprocess.SubprocessError):
        logging.getLogger(__name__).exception("Local demonstration print failed")
    finally:
        slot.release()
    return None
