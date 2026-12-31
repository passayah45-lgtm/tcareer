"""Render only the private connection delta. No installer, credentials, network or service actions."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
OWNER = HERE.parent
SECURITY = OWNER / "tools/security"
EDGE = OWNER / "gateway"


def replace(text, original, updated):
    if text.count(original) != 1:
        raise ValueError("Unexpected template layout: " + original)
    return text.replace(original, updated)


def gate(unit, purpose):
    # These absent runtime prerequisites are additional stop switches, never proof of authority.
    return replace(unit, "[Unit]\n", "[Unit]\nAssertPathExists=/run/tcareer-owner-approved/" + purpose + "\n")


def dashboard():
    conf = (EDGE / "nginx.conf").read_text("ascii")
    conf = replace(conf, "listen 127.0.0.1:18443 ssl;", "listen unix:/run/tcareer-private-center/https.sock ssl;")
    conf = conf.replace("/run/tcareer-owner-gateway/", "/run/tcareer-private-center/private/")
    conf = conf.replace("/review.crt;", "/gateway.crt;").replace("/review.key;", "/gateway.key;")
    conf = replace(conf, "# Isolated review listener only.", "# Private dashboard socket only.")
    # A single connector is expected. Never use session data or OAuth parameters as limit keys.
    conf = replace(conf, "    server {", """    limit_req_zone $server_name zone=owner_rate:1m rate=10r/s;
    limit_conn_zone $server_name zone=owner_connections:1m;
    server {
        limit_req zone=owner_rate burst=30 nodelay;
        limit_req_status 429;
        limit_conn owner_connections 16;""")
    gateway = (EDGE / "tcareer-owner-gateway.service").read_text("ascii")
    gateway = replace(gateway, " (offline review only)", "")
    gateway = replace(gateway, "Group=tc_owner_gateway", "Group=tc_owner_connector\nSupplementaryGroups=tc_owner_gateway")
    gateway = replace(gateway, "RuntimeDirectory=tcareer-owner-gateway\nRuntimeDirectoryMode=0700",
                      "RuntimeDirectory=tcareer-private-center\nRuntimeDirectoryMode=0710")
    gateway = replace(gateway, "RestrictAddressFamilies=AF_UNIX AF_INET", "RestrictAddressFamilies=AF_UNIX")
    gateway = replace(gateway, "LoadCredential=review.crt:/run/tcareer-owner-review/review.crt",
                      "LoadCredential=gateway.crt:/etc/tcareer-owner/gateway.crt")
    gateway = replace(gateway, "LoadCredentialEncrypted=review.key:/run/tcareer-owner-review/review.key.encrypted",
                      "LoadCredentialEncrypted=gateway.key:/etc/tcareer-owner/gateway.key.encrypted")
    gateway = replace(gateway, "-/run/tcareer-owner-review", "-/etc/tcareer-owner")
    gateway = replace(gateway, "ExecStart=/usr/sbin/nginx",
                      "ExecStartPre=/usr/bin/mkdir -m 0700 /run/tcareer-private-center/private\n"
                      "ExecStartPost=/usr/bin/python3 -I -B /opt/tcareer-owner/gateway_ready.py\n"
                      "TimeoutStartSec=15s\nExecStart=/usr/sbin/nginx")
    return conf, gate(gateway, "dashboard")


def render():
    conf, gateway = dashboard()
    runtime = "tcareer-owner-runtime.service"
    units = SECURITY / "systemd"
    files = {
        "gateway/nginx.conf": conf,
        "gateway_ready.py": (HERE / "gateway_ready.py").read_text("ascii"),
        "owner_gmail.py": (SECURITY / "owner_gmail.py").read_text("ascii"),
        "systemd/tcareer-owner-gateway.service": gateway,
        "systemd/" + runtime: gate((units / runtime).read_text("ascii"), "dashboard"),
        "systemd/" + runtime + ".d/private-socket.conf":
            (EDGE / (runtime + ".d/review-socket.conf")).read_text("ascii"),
        "systemd/tcareer-owner-runtime.socket": gate((EDGE / "tcareer-owner-runtime.socket").read_text(
            "ascii").replace(" (isolated review only)", ""), "dashboard"),
    }
    for role in ("inbox", "notices"):
        name = "tcareer-owner-" + role
        unit = (units / (name + ".service")).read_text("ascii")
        unit = replace(unit, " (offline review)", "")
        unit = replace(unit, "[Service]", f"BindsTo={name}-smtp.socket\nAfter={name}-smtp.socket\n\n"
                       f"[Service]\nSupplementaryGroups=tc_owner_{role}")
        files["systemd/" + name + ".service"] = gate(unit, role)
        for suffix in ("socket", "service"):
            proxy = (HERE / ("smtp." + suffix + ".in")).read_text("ascii").replace("@ROLE@", role)
            files["systemd/" + name + "-smtp." + suffix] = gate(proxy, role)
    worker = "tcareer-owner-notice-worker.service"
    unit = replace((units / worker).read_text("ascii"), "[Service]",
                   "BindsTo=tcareer-owner-notices.service\nAfter=tcareer-owner-notices.service\n\n[Service]")
    files["systemd/" + worker] = gate(unit, "notices")
    return files


def render_enrollment():
    """First use only. An alternative to reporting, not a second active listener."""
    files = render()
    path = "systemd/tcareer-owner-runtime.service"
    unit = files[path]
    for original, replacement in (
        ("User=tc_owner_runtime", "User=tc_owner_enroll"),
        ("Group=tc_owner_runtime", "Group=tc_owner_enroll"),
        ("apps.owner_reporting.runtime:create()", "apps.owner_reporting.enrollment_startup:create()"),
        ("/etc/tcareer-owner/tcareer-owner.runtime.encrypted", "/etc/tcareer-owner/enrollment.encrypted"),
        ("[Service]\n", "AssertPathExists=/run/tcareer-owner-approved/enrollment\n[Service]\n"
         "InaccessiblePaths=-/etc/tcareer-owner -/run/tcareer-owner-inbox -/run/tcareer-owner-notices "
         "-/run/tcareer-owner-notice-authority\n"),
    ):
        unit = replace(unit, original, replacement)
    inputs = ("User", "Group", "SupplementaryGroups", "LoadCredential", "SetCredential", "ImportCredential",
              "Environment", "PassEnvironment", "AssertPathExists")
    if [line.strip() for line in unit.splitlines() if line.lstrip().startswith(inputs)] != [
        "AssertPathExists=/run/tcareer-owner-approved/dashboard",
        "AssertPathExists=/run/tcareer-owner-approved/enrollment",
        "User=tc_owner_enroll",
        "Group=tc_owner_enroll",
        "LoadCredentialEncrypted=tcareer-owner.github:/etc/tcareer-owner/tcareer-owner.github.encrypted",
        "LoadCredentialEncrypted=tcareer-owner.runtime:/etc/tcareer-owner/enrollment.encrypted",
        "LoadCredential=tcareer-owner.client-id:/etc/tcareer-owner/github-client-id",
    ]:
        raise ValueError("Unexpected enrollment service inputs")
    # The request-scoped enrollment receiver cannot be shared by concurrent requests.
    if [line.strip() for line in unit.splitlines() if line.lstrip().startswith("Exec")] != [
        "ExecStart=/opt/tcareer-owner/venv/bin/python -I -B -m gunicorn "
        "--config /opt/tcareer-owner/backend/apps/owner_reporting/gunicorn_private.py "
        "--workers 1 --worker-class sync --threads 1 --timeout 35 --umask 0o077 "
        "--bind unix:/run/tcareer-owner-runtime/reporting.sock --access-logfile /dev/null "
        '--error-logfile /dev/null "apps.owner_reporting.enrollment_startup:create()"'
    ]:
        raise ValueError("Expected a single synchronous enrollment worker")
    files[path] = unit

    conf = files["gateway/nginx.conf"]
    conf = replace(conf, "(?:admission/csrf|reporting/dashboard)", "admission/csrf")
    conf = replace(conf, "|reporting/(?:start|finish|mailbox/(?:send|confirm)|logout)", "")
    # Validate the whole map: a wildcard can expose reporting without naming it.
    header = 'map "$request_method:$request_uri" $owner_route {'
    routes = conf.partition(header)[2].partition("\n    }")[0]
    if "reporting/" in conf or conf.count(header) != 1 or [line.strip() for line in routes.strip().splitlines()] != [
        "default deny;",
        "~^GET:/owner/center$ center;",
        r"~^GET:/owner/assets/(?:brand\.png|geist\.woff2|styles\.css|(?:react|dom|icons|center)\.js)$ asset;",
        "~^GET:/owner/admission/csrf$ api;",
        r'"~^GET:/owner/github/callback\?(?:code=[a-zA-Z0-9._~-]{1,512}&state=[a-f0-9]{64}|'
        r'state=[a-f0-9]{64}&code=[a-zA-Z0-9._~-]{1,512})$" callback;',
        "~^POST:/owner/(?:admission/request|enrollment/(?:start|devices|finish))$ api;",
    ]:
        raise ValueError("Unexpected enrollment routes")
    files["gateway/nginx.conf"] = conf
    return files


def render_reporting():
    """Post-enrollment profile only. Never reuse it for first-use enrollment."""
    files = render()
    path = "systemd/tcareer-owner-runtime.service"
    unit = replace(files[path], "LoadCredentialEncrypted=tcareer-owner.github:"
                   "/etc/tcareer-owner/tcareer-owner.github.encrypted\n", "")
    unit = replace(unit, "apps.owner_reporting.runtime:create()",
                   "apps.owner_reporting.reporting_startup:create()")
    unit = replace(unit, "RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6",
                   "PrivateNetwork=yes\nRestrictAddressFamilies=AF_UNIX\n"
                   "InaccessiblePaths=-/etc/tcareer-owner -/run/tcareer-owner-notices "
                   "-/run/tcareer-owner-notice-authority")
    credentials = [line for line in unit.splitlines() if line.startswith(("LoadCredential", "SetCredential",
                                                                          "ImportCredential"))]
    if credentials != [
        "LoadCredentialEncrypted=tcareer-owner.runtime:/etc/tcareer-owner/tcareer-owner.runtime.encrypted",
        "LoadCredential=tcareer-owner.client-id:/etc/tcareer-owner/github-client-id",
    ]:
        raise ValueError("Unexpected reporting credentials")
    files[path] = unit

    conf = files["gateway/nginx.conf"]
    callback, = [line for line in conf.splitlines() if line.strip().endswith(" callback;")]
    conf = replace(conf, callback + "\n", "")
    conf = replace(conf, "        callback origin;\n", "")
    conf = replace(conf, "enrollment/(?:start|devices|finish)|", "")
    if any(token in conf for token in ("enrollment", "github", "callback")):
        raise ValueError("Enrollment route in reporting profile")
    files["gateway/nginx.conf"] = conf
    return files
