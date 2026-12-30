"""WSL-only service drill. No host-key initialization, installed units or real credentials."""
import configparser
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
UNIT = HERE / "systemd/tcareer-owner-reporting.service"
READER = HERE.parents[1] / "backend/apps/owner_reporting/github_storage.py"
CLIENT = b"test-client-00000001"


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def check_unit():
    spec = configparser.ConfigParser(interpolation=None)
    spec.optionxform = str
    spec.read(UNIT, encoding="ascii")
    require(spec.sections() == ["Unit", "Service"], "unexpected unit sections")
    service = dict(spec["Service"])
    fixed = {
        "Type": "oneshot", "User": "tc-owner-check",
        "LoadCredentialEncrypted": "tcareer-owner.github:/etc/tcareer-owner/tcareer-owner.github.encrypted",
        "LoadCredential": "tcareer-owner.client-id:/etc/tcareer-owner/github-client-id",
        "ExecStart": "/usr/bin/python3 -I -B /opt/tcareer-owner/github_storage.py",
    }
    for name, value in fixed.items():
        require(service.pop(name, None) == value, "unexpected " + name)
    expected = {
        "UMask": "0077", "LimitCORE": "0", "MemoryMax": "96M", "TasksMax": "8",
        "Restart": "no", "TimeoutStartSec": "15s", "ProtectSystem": "strict",
        "SystemCallFilter": "~@network-io", "CapabilityBoundingSet": "",
        "SystemCallErrorNumber": "EPERM",
        "StandardInput": "null", "StandardOutput": "null", "StandardError": "null",
    }
    for name in ("DynamicUser NoNewPrivileges PrivateNetwork PrivateDevices PrivateTmp ProtectHome "
                 "ProtectKernelTunables ProtectKernelModules ProtectKernelLogs ProtectControlGroups "
                 "ProtectClock ProtectHostname RestrictNamespaces RestrictRealtime RestrictSUIDSGID "
                 "LockPersonality MemoryDenyWriteExecute").split():
        expected[name] = "yes"
    require(service == expected, "service protections differ")
    with tempfile.TemporaryDirectory(dir="/run") as scratch:
        staged = Path(scratch) / UNIT.name
        staged.write_bytes(UNIT.read_bytes())
        staged.chmod(0o644)
        subprocess.run(["/usr/bin/systemd-analyze", "verify", "--man=no", str(staged)], check=True, timeout=20)
    print("UNIT_VERIFIED NO_INSTALL")
    return ["--property=" + key + "=" + value for key, value in service.items()]


def check_runtime_unit():
    unit = UNIT.with_name("tcareer-owner-runtime.service")
    text = unit.read_text(encoding="ascii")
    # Verification only; the reviewed venv path must not be installed by this drill.
    executable = "/opt/tcareer-owner/venv/bin/python"
    require(text.count(executable) == 1 and "[Install]" not in text, "unexpected runtime unit")
    lines = text.splitlines()
    require("LoadCredentialEncrypted=tcareer-owner.github:/etc/tcareer-owner/tcareer-owner.github.encrypted"
            in lines and "RuntimeDirectoryMode=0700" in lines and "User=tc_owner_runtime" in lines
            and "LimitCORE=0" in lines and "NoNewPrivileges=yes" in lines, "runtime protections differ")
    with tempfile.TemporaryDirectory(dir="/run") as scratch:
        staged = Path(scratch) / unit.name
        staged.write_text(text.replace(executable, "/usr/bin/python3"), encoding="ascii")
        staged.chmod(0o644)
        subprocess.run(["/usr/bin/systemd-analyze", "verify", "--man=no", str(staged)], check=True, timeout=20)
    print("RUNTIME_UNIT_SYNTAX_OK NO_INSTALL")


def check_notice_unit():
    unit = UNIT.with_name("tcareer-owner-notice-worker.service")
    text = unit.read_text(encoding="ascii")
    spec = configparser.ConfigParser(interpolation=None)
    spec.optionxform = str
    spec.read_string(text)
    require(spec.sections() == ["Unit", "Service"], "unexpected worker activation")
    service = spec["Service"]
    require(service["User"] == "tc_owner_notice_worker" and service["Restart"] == "no"
            and service["PrivateNetwork"] == "yes" and service["RestrictAddressFamilies"] == "AF_UNIX"
            and service["LoadCredentialEncrypted"] ==
            "tcareer-owner.notices:/etc/tcareer-owner/tcareer-owner.notices.encrypted"
            and service["LimitCORE"] == "0" and service["NoNewPrivileges"] == "yes"
            and "LoadCredential" not in service and "Environment" not in service, "worker protections differ")
    executable = "/opt/tcareer-owner/venv/bin/python"
    require(service["ExecStart"] == executable + " -I -B /opt/tcareer-owner/owner_notice_worker.py",
            "unexpected worker command")
    with tempfile.TemporaryDirectory(dir="/run") as scratch:
        staged = Path(scratch) / unit.name
        staged.write_text(text.replace(executable, "/usr/bin/python3"), encoding="ascii")
        staged.chmod(0o644)
        subprocess.run(["/usr/bin/systemd-analyze", "verify", "--man=no", str(staged)], check=True, timeout=20)
    print("NOTICE_UNIT_SYNTAX_OK NO_INSTALL")


def check_relay_units():
    executable = "/opt/tcareer-owner/venv/bin/python"
    for role, group, names in (
        ("inbox", "tc_owner_runtime", ["inbox-policy", "inbox", "verification-smtp"]),
        ("notices", "tc_owner_notice_readers", ["notices", "notice-smtp"]),
    ):
        unit = UNIT.with_name(f"tcareer-owner-{role}.service")
        text = unit.read_text(encoding="ascii")
        # LoadCredentialEncrypted is a repeated directive. Check the entire ordered set.
        grants = [line for line in text.splitlines() if line.strip().startswith("LoadCredentialEncrypted")]
        require(grants == [f"LoadCredentialEncrypted=tcareer-owner.{n}:/etc/tcareer-owner/tcareer-owner.{n}.encrypted"
                           for n in names], "credential scope differs")
        spec = configparser.ConfigParser(interpolation=None)
        spec.optionxform = str
        spec.read_string("\n".join(line for line in text.splitlines() if line not in grants))
        require(spec.sections() == ["Unit", "Service"], "unexpected relay activation")
        service = spec["Service"]
        expected = dict(User="tc_owner_" + role, Group=group, Restart="no", LimitCORE="0",
                        RuntimeDirectory="tcareer-owner-" + role, RuntimeDirectoryMode="0750",
                        StandardOutput="null", StandardError="null", StandardInput="null",
                        PrivateNetwork="yes", RestrictAddressFamilies="AF_UNIX", ProtectSystem="strict",
                        NoNewPrivileges="yes", CapabilityBoundingSet="", UMask="0077",
                        ExecStart=executable + " -I -B /opt/tcareer-owner/owner_mail_launcher.py")
        require(all(service.get(k) == v for k, v in expected.items()), "relay protections differ")
        require(not any(k.startswith(("Environment", "LoadCredential", "SetCredential", "PassEnvironment"))
                        or (k.startswith("Exec") and k != "ExecStart") for k in service), "extra relay input")
        with tempfile.TemporaryDirectory(dir="/run") as scratch:
            staged = Path(scratch) / unit.name
            staged.write_text(text.replace(executable, "/usr/bin/python3"), encoding="ascii")
            staged.chmod(0o644)
            subprocess.run(["/usr/bin/systemd-analyze", "verify", "--man=no", str(staged)], check=True, timeout=20)
        print("RELAY_UNIT_SYNTAX_OK", role, "NO_INSTALL")


def exercise(base, properties, case):
    # Never reference /etc/tcareer-owner or ask the WSL manager to create/use a host key.
    tag = secrets.token_hex(6)
    name = "tc-owner-test-" + tag + ".service"
    reader = base / "reader.py"
    source = READER.read_text(encoding="ascii")
    require(source.count(UNIT.name) == 1, "expected fixed service name")
    if case == "network_denied":
        # Try socket creation only, never connect or send.
        source = """import socket
try:
    with socket.socket():
        raise SystemExit(2)
except PermissionError:
    pass
"""
    reader.write_text(source.replace(UNIT.name, name), encoding="ascii")
    reader.chmod(0o444)
    pin = base / "client"
    credential = base / "synthetic"
    pin.write_bytes(CLIENT if case != "mismatch" else b"z" * 20)
    raw = CLIENT + b"\n" + secrets.token_hex(20).encode("ascii")
    credential.write_bytes(raw if case != "malformed" else raw + b"\n")
    pin.chmod(0o600)
    credential.chmod(0o600)
    base.chmod(0o711)
    command = ["/usr/bin/systemd-run", "--wait", "--collect", "--unit=" + name,
               "--service-type=oneshot", "--property=User=tc-qa-" + tag, *properties,
               "--property=LoadCredential=tcareer-owner.client-id:" + str(pin)]
    if case != "missing":
        command.append("--property=LoadCredential=tcareer-owner.github:" + str(credential))
    result = subprocess.run([*command, "/usr/bin/python3", "-I", "-B", str(reader)],
                            capture_output=True, timeout=30)
    require(raw.splitlines()[1] not in result.stdout + result.stderr, "unexpected output")
    if result.returncode != (0 if case in ("valid", "network_denied") else 77):
        print("SERVICE_HOLD", case, result.returncode)
        raise RuntimeError("unexpected service result")
    require(not (Path("/run/credentials") / name).exists(), "credential directory retained")
    print("SERVICE_CASE_OK", case)


def main():
    require(sys.flags.isolated and os.getuid() == 0 and sys.argv[1:] in ([], ["--runtime-only"])
            and "microsoft" in Path("/proc/version").read_text().lower()
            and Path("/proc/1/comm").read_text().strip() == "systemd", "local WSL systemd required")
    os.umask(0o077)
    check_runtime_unit()
    check_notice_unit()
    check_relay_units()
    if sys.argv[1:]:
        return
    properties = check_unit()
    for case in ("network_denied", "valid", "mismatch", "malformed", "missing"):
        with tempfile.TemporaryDirectory(dir="/run") as scratch:
            exercise(Path(scratch), properties, case)
    print("TRANSIENT_SERVICE_OK SYNTHETIC_ONLY")


if __name__ == "__main__":
    main()
