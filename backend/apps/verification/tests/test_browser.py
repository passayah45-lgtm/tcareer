"""Chrome contract check: this API has no applicant upload screen."""
import os
from pathlib import Path
import subprocess

import pytest
from rest_framework_simplejwt.tokens import AccessToken

from .test_verification import make_instructor_profile, make_user


@pytest.mark.skipif(os.environ.get("TCAREER_BROWSER_TEST") != "1", reason="requires local Chrome and Playwright")
@pytest.mark.django_db(transaction=True)
def test_applicant_contract_in_chrome(django_db_setup, live_server):
    applicant = make_user("verification-browser@example.test", role="instructor")
    make_instructor_profile(applicant)
    subprocess.run(
        ["node", "tests/verification-responses.mjs"], check=True, timeout=90,
        cwd=Path(__file__).resolve().parents[4] / "frontend",
        env={**os.environ, "STAGE1A_ORIGIN": live_server.url, "STAGE1A_TOKEN": str(AccessToken.for_user(applicant))},
    )
