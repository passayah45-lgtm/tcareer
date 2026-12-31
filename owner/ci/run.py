"""Exercise the two runtimes together in a scratch copy, then test owner isolation."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
subprocess.run([sys.executable, "-I", "-B", str(here / "check_gateway.py")], check=True)
subprocess.run([sys.executable, "-I", "-B", str(here / "check_connections.py")], check=True)
subprocess.run([sys.executable, "-I", "-B", str(here / "check_connector.py")], check=True)
repo = here.parents[1]
ignore = shutil.ignore_patterns(".env*", "__pycache__", ".venv", "node_modules", "media", "staticfiles",
                                "*.sqlite3", ".pytest_cache", ".coverage*", "*.pem", "logs")
env = dict(os.environ, DJANGO_SETTINGS_MODULE="candidate_settings")
env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(here.parent / "tools/security"), env.get("PYTHONPATH"))))
env.pop("OWNER_ISOLATED_CI", None)
with tempfile.TemporaryDirectory() as folder:
    target = Path(folder) / "backend"
    shutil.copytree(repo / "backend", target, ignore=ignore)
    package = Path("apps/owner_reporting")
    shutil.copytree(here.parent / "backend" / package, target / package, ignore=ignore)
    shutil.copyfile(here / "candidate_settings.py", target / "candidate_settings.py")
    test = "apps/users/tests/test_owner_source.py"
    shutil.copyfile(here / "test_source.py", target / test)
    cmd = [sys.executable, "-B", "-u", "-m", "pytest", "-p", "no:cacheprovider", "-o", "addopts=--strict-markers",
           "--tb=short", "-q", "--disable-warnings", "--maxfail=3"]
    subprocess.run(cmd + [test, "apps/users/tests/test_founder_operations.py",
                          "apps/notifications/tests/test_registration_destination.py"],
                   cwd=target, env=env, check=True)
    env["OWNER_ISOLATED_CI"] = "1"
    subprocess.run(cmd + ["--noconftest", str(package)], cwd=target, env=env, check=True)
