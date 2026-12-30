"""Review-only owner gateway checks. No service manager actions, release, or network access."""
import configparser
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

OWNER = Path(__file__).resolve().parents[1]
EDGE = OWNER / "gateway"
UNITS = OWNER / "tools/security/systemd"
SOCKET = "tcareer-owner-runtime.socket"
RUNTIME = "tcareer-owner-runtime.service"
GATEWAY = "tcareer-owner-gateway.service"
DROP_IN = RUNTIME + ".d/review-socket.conf"


def read_unit(path):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.optionxform = str
    cfg.read_string(path.read_text("ascii"))
    return cfg


class GatewayReview(unittest.TestCase):
    def test_socket_scope(self):
        sock = read_unit(EDGE / SOCKET)
        self.assertEqual(sock.sections(), ["Unit", "Socket"])
        self.assertEqual(sock["Unit"]["PartOf"], RUNTIME)
        self.assertEqual(sock["Unit"]["StopWhenUnneeded"], "yes")
        self.assertEqual(dict(sock["Socket"]), {
            "ListenStream": "/run/tcareer-owner-reporting.sock", "SocketMode": "0660",
            "SocketUser": "root", "SocketGroup": "tc_owner_gateway", "Service": RUNTIME,
            "Accept": "no", "RemoveOnStop": "yes",
        })
        override = read_unit(EDGE / DROP_IN)
        self.assertEqual(dict(override["Service"]), {"Sockets": SOCKET})
        self.assertEqual(dict(override["Unit"]), {"BindsTo": SOCKET, "After": SOCKET})
        runtime = (UNITS / RUNTIME).read_text("ascii").splitlines()
        self.assertIn("RuntimeDirectoryMode=0700", runtime)
        self.assertIn("Group=tc_owner_runtime", runtime)

    def test_isolated_gateway(self):
        unit = read_unit(EDGE / GATEWAY)
        self.assertEqual(unit.sections(), ["Unit", "Service"])
        self.assertEqual(set(unit["Unit"]["BindsTo"].split()), {RUNTIME, SOCKET})
        s = unit["Service"]
        for key, val in {"User": "tc_owner_gateway", "Group": "tc_owner_gateway",
                         "PrivateNetwork": "yes", "Restart": "no", "NoNewPrivileges": "yes",
                         "UMask": "0077", "RuntimeDirectoryMode": "0700", "ProtectSystem": "strict",
                         "CapabilityBoundingSet": "", "StandardError": "null"}.items():
            self.assertEqual(s[key], val)
        self.assertFalse({"SupplementaryGroups", "Environment", "EnvironmentFile"} & set(s))
        for name in ("inbox", "notices", "authority", "notice-authority", "runtime"):
            self.assertIn("-/run/tcareer-owner-" + name, s["InaccessiblePaths"].split())
        self.assertIn("-/run/postgresql", s["InaccessiblePaths"].split())
        for name in ("inbox", "notices", "notice-worker"):
            lines = (UNITS / ("tcareer-owner-" + name + ".service")).read_text("ascii").splitlines()
            self.assertIn("PrivateNetwork=yes", lines)
            self.assertIn("RestrictAddressFamilies=AF_UNIX", lines)
            self.assertNotIn("[Install]", lines)

    def test_proxy_boundary(self):
        lines = [s.strip() for s in (EDGE / "nginx.conf").read_text("ascii").splitlines()]
        for directive in ("listen 127.0.0.1:18443 ssl;", "access_log off;", "error_log /dev/null;",
                          "proxy_pass http://unix:/run/tcareer-owner-reporting.sock;",
                          "proxy_pass_request_headers off;", "proxy_next_upstream off;",
                          "proxy_set_header X-Forwarded-Proto https;",
                          "proxy_set_header Cookie $owner_cookies;", "default deny;"):
            self.assertEqual(lines.count(directive), 1)
        for prefix in ("listen ", "proxy_pass ", "access_log ", "error_log "):
            self.assertEqual(sum(line.startswith(prefix) for line in lines), 1)
        self.assertNotIn("$http_authorization;", " ".join(lines))
        self.assertNotIn("proxy_set_header Cookie $http_cookie;", lines)


def verify_systemd(scratch):
    # Verify syntax and dependency ordering only. Candidate executable paths
    # are not installed; never run the templates or load actual credentials.
    with tempfile.TemporaryDirectory(dir="/dev/shm") as folder:
        files = []
        for source, name in ((EDGE, SOCKET), (EDGE, GATEWAY), (UNITS, RUNTIME), (EDGE, DROP_IN)):
            target = Path(folder) / name
            target.parent.mkdir(exist_ok=True)
            raw = (source / name).read_text("ascii")
            target.write_text(raw.replace("/usr/sbin/nginx ", "/usr/bin/true ").replace(
                "/opt/tcareer-owner/venv/bin/python ", "/usr/bin/python3 "), "ascii")
            target.chmod(0o644)
            if name != DROP_IN:
                files.append(target)
        with (Path(scratch) / "gateway-unit-check.log").open("x") as log:
            subprocess.run(["systemd-analyze", "verify", "--man=no", *files], check=True,
                           timeout=20, stdout=log, stderr=subprocess.STDOUT)
            if log.tell():
                raise RuntimeError("Review unit diagnostics in the evidence directory")
        print("UNIT_SYNTAX_OK NO_INSTALL")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--verify-systemd"] and len(sys.argv) == 3:
        verify_systemd(sys.argv[2])
    else:
        unittest.main()
