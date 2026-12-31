"""Validate the rendered connection package without opening sockets or loading credentials."""
from pathlib import Path
import stat
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

owner = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(owner / "connections"), str(owner / "tools/security")]
import candidate
import owner_gmail


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.files = candidate.render()

    def test_start_prerequisites(self):
        units = {name: text for name, text in self.files.items() if name.endswith((".service", ".socket"))}
        self.assertEqual(len(units), 10)
        for name, text in units.items():
            purpose = "inbox" if "inbox" in name else "notices" if "notice" in name else "dashboard"
            with self.subTest(unit=name):
                self.assertIn("AssertPathExists=/run/tcareer-owner-approved/" + purpose, text.splitlines())
                self.assertNotIn("[Install]", text)
                self.assertNotIn("@ROLE@", text)

    def test_dashboard(self):
        conf = self.files["gateway/nginx.conf"]
        self.assertEqual([s.strip() for s in conf.splitlines() if s.strip().startswith("listen ")],
                         ["listen unix:/run/tcareer-private-center/https.sock ssl;"])
        self.assertNotIn("/review.", conf)
        unit = self.files["systemd/tcareer-owner-gateway.service"]
        self.assertIn("Group=tc_owner_connector", unit.splitlines())
        self.assertIn("RestrictAddressFamilies=AF_UNIX", unit.splitlines())
        self.assertIn("LoadCredentialEncrypted=gateway.key:", unit)
        self.assertIn("ExecStartPost=/usr/bin/python3 -I -B /opt/tcareer-owner/gateway_ready.py", unit)

    def test_enrollment_profile(self):
        files = candidate.render_enrollment()
        runtime = "systemd/tcareer-owner-runtime.service"
        gateway = "gateway/nginx.conf"
        self.assertEqual(files.keys(), self.files.keys())
        self.assertEqual({k for k in files if files[k] != self.files[k]}, {runtime, gateway})
        unit = files[runtime]
        for line in ("User=tc_owner_enroll", "Group=tc_owner_enroll", "Restart=no",
                     "AssertPathExists=/run/tcareer-owner-approved/dashboard",
                     "AssertPathExists=/run/tcareer-owner-approved/enrollment"):
            self.assertIn(line, unit.splitlines())
        self.assertIn("apps.owner_reporting.enrollment_startup:create()", unit)
        self.assertIn("tcareer-owner.runtime:/etc/tcareer-owner/enrollment.encrypted", unit)
        self.assertNotIn("tc_owner_runtime", unit)
        self.assertNotIn("smtp", unit)
        self.assertIn("InaccessiblePaths=-/etc/tcareer-owner -/run/tcareer-owner-inbox ", unit)
        conf = files[gateway]
        self.assertIn("default deny;", conf)
        self.assertIn("github/callback", conf)
        self.assertIn("enrollment/(?:start|devices|finish)", conf)
        self.assertNotIn("reporting/", conf)
        self.assertNotIn("enrollment.encrypted", candidate.render_reporting()[runtime])

    def test_enrollment_rejects_mixed_templates(self):
        runtime = "systemd/tcareer-owner-runtime.service"
        for extra in ("  LoadCredentialEncrypted=tcareer-owner.notice-smtp:/tmp/other",
                      "EnvironmentFile=/tmp/other", "SupplementaryGroups=tc_owner_runtime",
                      "User=tc_owner_runtime", "ExecStartPre=/tmp/other"):
            altered = dict(self.files)
            altered[runtime] += "\n" + extra + "\n"
            with self.subTest(extra=extra), patch.object(candidate, "render", return_value=altered), \
                    self.assertRaises(ValueError):
                candidate.render_enrollment()
        for path, old, new in ((runtime, "--threads 1", "--threads 2"),
                               (runtime, "--timeout 35", "--timeout 35 --workers=2"),
                               (runtime, "owner-approved/dashboard", "owner-approved/notices"),
                               ("gateway/nginx.conf", "default deny;", "default api;"),
                               ("gateway/nginx.conf", "default deny;", "default deny; ~^GET:/owner/reporting/start$ api;"),
                               ("gateway/nginx.conf", "default deny;", "default deny;\n        ~^GET:/owner/.*$ api;"),
                               ("gateway/nginx.conf", "admission/request|", ".*|admission/request|")):
            altered = dict(self.files)
            altered[path] = candidate.replace(altered[path], old, new)
            with patch.object(candidate, "render", return_value=altered), self.assertRaises(ValueError):
                candidate.render_enrollment()

    def test_reporting_profile(self):
        files = candidate.render_reporting()
        runtime = "systemd/tcareer-owner-runtime.service"
        gateway = "gateway/nginx.conf"
        self.assertEqual(files.keys(), self.files.keys())
        self.assertEqual({k for k in files if files[k] != self.files[k]}, {runtime, gateway})
        unit = files[runtime]
        self.assertIn("apps.owner_reporting.reporting_startup:create()", unit)
        self.assertIn("AssertPathExists=/run/tcareer-owner-approved/dashboard", unit.splitlines())
        self.assertIn("PrivateNetwork=yes", unit.splitlines())
        self.assertIn("RestrictAddressFamilies=AF_UNIX", unit.splitlines())
        self.assertNotIn("AF_INET", unit)
        self.assertNotIn("tcareer-owner.github", unit)
        self.assertNotIn("enrollment", files[gateway])
        self.assertNotIn("callback", files[gateway])
        self.assertIn("default deny;", files[gateway])
        self.assertIn("reporting/(?:start|finish|mailbox/(?:send|confirm)|logout)", files[gateway])
        self.assertIn("github/callback", candidate.render()[gateway])

    def test_reporting_rejects_mixed_templates(self):
        for path, extra in (("systemd/tcareer-owner-runtime.service", "LoadCredential=other:/tmp/other"),
                            ("gateway/nginx.conf", "        ~^POST:/owner/enrollment/start$ api;")):
            altered = dict(self.files)
            altered[path] += "\n" + extra + "\n"
            with patch.object(candidate, "render", return_value=altered), self.assertRaises(ValueError):
                candidate.render_reporting()

    def test_mail_split(self):
        for role in ("inbox", "notices"):
            path = "systemd/tcareer-owner-" + role
            relay = self.files[path + ".service"].splitlines()
            self.assertIn("PrivateNetwork=yes", relay)
            self.assertIn("RestrictAddressFamilies=AF_UNIX", relay)
            self.assertIn("SupplementaryGroups=tc_owner_" + role, relay)
            sock = self.files[path + "-smtp.socket"].splitlines()
            self.assertIn("SocketUser=root", sock)
            self.assertIn("SocketGroup=tc_owner_" + role, sock)
            self.assertIn("SocketMode=0660", sock)
            self.assertEqual([s for s in sock if s.startswith("Listen")],
                             [f"ListenStream=/run/tcareer-owner-{role}-smtp.sock"])
            proxy = self.files[path + "-smtp.service"]
            self.assertNotIn("Credential", proxy)
            self.assertIn("DynamicUser=yes", proxy.splitlines())
            self.assertEqual([s for s in proxy.splitlines() if s.startswith("Exec")], [
                "ExecStart=/usr/lib/systemd/systemd-socket-proxyd --connections-max=2 "
                "--exit-idle-time=30s smtp.gmail.com:587"])

    def test_template_drift(self):
        for template in ("", "[Unit]\n[Unit]\n"):
            with self.assertRaises(ValueError):
                candidate.gate(template, "dashboard")


class SocketTests(unittest.TestCase):
    def setUp(self):
        self.os = Mock()
        self.os.getgroups.return_value = [31]
        self.info = SimpleNamespace(st_uid=0, st_gid=31, st_mode=stat.S_IFSOCK | 0o660)
        self.os.lstat.return_value = self.info
        self.net = Mock()
        self.stream = self.net.socket.return_value
        self.stream.getsockopt.return_value = struct.pack("3i", 1, 0, 0)
        self.grp = Mock()
        self.grp.getgrnam.return_value.gr_gid = 31
        for ctx in (patch.dict(sys.modules, grp=self.grp), patch.object(owner_gmail, "os", self.os),
                    patch.object(owner_gmail, "socket", self.net)):
            ctx.start()
            self.addCleanup(ctx.stop)
        with patch.object(owner_gmail.smtplib.SMTP, "__init__", return_value=None):
            self.client = owner_gmail.PrivateSMTP("notice")

    def connect(self):
        return self.client._get_socket("smtp.gmail.com", 587, 2)

    def test_exact_socket(self):
        self.assertIs(self.connect(), self.stream)
        self.net.socket.assert_called_once_with(self.net.AF_UNIX, self.net.SOCK_STREAM)
        self.stream.connect.assert_called_once_with("/run/tcareer-owner-notices-smtp.sock")
        self.grp.getgrnam.assert_called_once_with("tc_owner_notices")

    def test_invalid_endpoint(self):
        for host, port in (("example.invalid", 587), ("smtp.gmail.com", 25)):
            with self.assertRaises(ValueError):
                self.client._get_socket(host, port, 2)
        self.net.socket.assert_not_called()

    def test_invalid_socket(self):
        for fields in (dict(st_uid=9), dict(st_gid=5), dict(st_mode=stat.S_IFSOCK | 0o666),
                       dict(st_mode=stat.S_IFLNK | 0o660), dict(st_mode=stat.S_IFREG | 0o660)):
            with patch.multiple(self.info, **fields), self.assertRaises(ValueError):
                self.connect()
        self.os.getgroups.return_value = []
        with self.assertRaises(ValueError):
            self.connect()
        self.net.socket.assert_not_called()

    def test_wrong_peer(self):
        self.stream.getsockopt.return_value = struct.pack("3i", 1, 9, 0)
        with self.assertRaises(ValueError):
            self.connect()
        self.stream.close.assert_called_once()

    def test_timeout(self):
        self.stream.connect.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            self.connect()
        self.stream.close.assert_called_once()
        self.net.socket.assert_called_once_with(self.net.AF_UNIX, self.net.SOCK_STREAM)


if __name__ == "__main__":
    unittest.main()
