"""Explicit Windows local QA launcher. Never reads credentials from the live deployment."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from urllib.parse import quote

here = Path(__file__).resolve().parent
root = here.parents[1]
private = Path(os.environ["LOCALAPPDATA"]) / "TCareer-Classroom-Private"
portable = os.environ.get("TCAREER_CLASSROOM_PORTABLE") == "1"
if portable and not all((private / name).is_file() for name in ("media.env", "django.key")):
    raise SystemExit("Portable verification requires existing local classroom keys.")
private.mkdir(exist_ok=True)
envfile = private / "media.env"
if not envfile.exists():
    with envfile.open("x") as out:
        for k in ["CLASSROOM_SECRET", "CLASSROOM_CONTROL"]:
            print(k + "=" + secrets.token_hex(32), file=out)
env = dict(line.split("=", 1) for line in envfile.read_text().splitlines())
env["CLASSROOM_ENV_FILE"] = str(envfile)
os.environ.update(env)
action, *args = sys.argv[1:]
if action == "media":
    # Bind media only to the Windows host's private WSL interface, never Wi-Fi or 0.0.0.0.
    import ipaddress
    ip = subprocess.check_output(["powershell", "-NoProfile", "-Command",
        "(Get-NetIPAddress -AddressFamily IPv4 -AddressState Preferred | Where-Object InterfaceAlias -like 'vEthernet (WSL*' | Select-Object -First 1).IPAddress"],
        text=True).strip()
    if not ip or not ipaddress.ip_address(ip).is_private:
        raise SystemExit("A private WSL host adapter is required for this local preview.")
    os.environ["CLASSROOM_MEDIA_IP"] = ip
    sys.exit(subprocess.call(["docker", "compose", "-f", str(here / "compose.yml"), *args]))

if portable:
    from contextlib import redirect_stdout
    sys.path.insert(0, str(root / "tools/local_preview"))
    import portable_role_gate as gate
    # Django shell stdout is a data channel for the durable document assertions.
    with redirect_stdout(sys.stderr):
        gate.check()
    if (gate.HOST, gate.PORT) != ("127.0.0.1", 59880):
        raise SystemExit("Unexpected portable QA listener")
    creds = gate.USER + ":" + quote(gate.PASS.read_text().strip(), safe="")
else:
    data = json.loads(subprocess.check_output(["docker", "inspect", "tcareer-english-s2-qa"]))[0]
    ports = data["NetworkSettings"]["Ports"]["5432/tcp"]
    if ports != [{"HostIp": "127.0.0.1", "HostPort": "59880"}]:
        raise SystemExit("Refusing unexpected database port mapping")
    pg = dict(v.split("=", 1) for v in data["Config"]["Env"])
    creds = quote(pg.get("POSTGRES_USER", "postgres"), safe="") + ":" + quote(pg["POSTGRES_PASSWORD"], safe="")
django_key = private / "django.key"
if not django_key.exists():
    with django_key.open("x") as out:
        out.write(secrets.token_hex(48))
os.environ.update(SECRET_KEY=django_key.read_text().strip(), ALLOWED_HOSTS="localhost",
    GOOGLE_OAUTH_CLIENT_ID="disabled", GOOGLE_OAUTH_CLIENT_SECRET="disabled",
    DATABASE_URL="postgresql://" + creds + "@127.0.0.1:59880/tcareer_classroom_dev",
    DJANGO_SETTINGS_MODULE="classroom_settings", PYTHONPATH=os.pathsep.join([str(here),str(root/"backend")]))
os.chdir(root / "backend")
if action == "django":
    sys.exit(subprocess.call([sys.executable, "manage.py", *args]))
if action == "test":
    if "-p" in args and "observe_authorization" in args:
        os.environ["PYTHONPATH"] += os.pathsep + str(root / "docs" / "audit")
    sys.exit(subprocess.call([sys.executable, "-m", "pytest", "--ds=classroom_settings", *args]))
if action in {"demo","review-demo","fresh-review-demo","new-review-demo","qa-pair","extension-demo"}:
    sys.path[:0] = [str(here), str(root / "backend")]
    import django
    django.setup()
    from classroom_demo import prepare, review_demo
    if action=="extension-demo":
        from qa_clock.extension_fixtures import create
        create(private,*args)
    elif action in {"review-demo","fresh-review-demo","new-review-demo"}:
        review_demo(private,*args,fresh_waiting=action!="review-demo",new=action=="new-review-demo")
    elif action=="qa-pair":
        if len(args)!=1 or not args[0].startswith("qa-suite"):
            raise SystemExit("Expected a dedicated disposable suite pair")
        prepare(private,args[0],identities_only=True)
    else:
        prepare(private, args[0] if args else "")
else:
    raise SystemExit("Expected django, test, media or demo")
