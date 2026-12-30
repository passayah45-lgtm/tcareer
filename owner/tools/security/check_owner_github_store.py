"""Local disposable Linux drill only. Run in a fresh private mount, network and PID namespace."""
import os
from pathlib import Path
import secrets
import struct
import subprocess
import sys
import tempfile
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "backend/apps/owner_reporting"))
import owner_github_store as store
import github_storage as reader


def refused(action):
    try:
        action()
    except (ValueError, OSError):
        return
    raise RuntimeError("Expected refusal")


def mount(*args):
    subprocess.run(["/usr/bin/mount", *args], check=True)


def test_storage(base):
    client = "test-client-00000001"
    dummy = secrets.token_hex(20)
    store.DIRECTORY = str(base)
    destination = base / store.FILE
    refused(store.preflight)
    subprocess.run(["/usr/bin/systemd-creds", "setup"], check=True,
                   stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    directory = store.preflight()
    try:
        refused(lambda: store.seal(directory, client, dummy, "different"))
        store.check(not destination.exists())
        store.seal(directory, client, dummy, dummy)
        encrypted = destination.read_bytes()
        store.check(dummy.encode() not in encrypted)
        refused(store.preflight)
        refused(lambda: store.seal(directory, client, dummy, dummy))
        store.check(destination.read_bytes() == encrypted)
        refused(lambda: store.transform("decrypt", encrypted[:40] + b"!" + encrypted[41:]))
        with patch.object(store, "NAME", "different.name"):
            refused(lambda: store.transform("decrypt", encrypted))
        payload = store.transform("decrypt", encrypted)
        store.check(payload == client.encode() + b"\n" + dummy.encode())
        for name, other in ((store.RUNTIME, store.ISSUER), (store.ISSUER, store.RUNTIME),
                            (store.NOTICES, store.ISSUER), (store.NOTICE_SMTP, store.VERIFY_SMTP),
                            (store.VERIFY_SMTP, store.NOTICE_SMTP)):
            secret = secrets.token_hex(32).encode()
            package = name.encode() + b"\n" + secret
            if name in (store.NOTICE_SMTP, store.VERIFY_SMTP):
                purpose = b"notice" if name == store.NOTICE_SMTP else b"verification"
                secret = secrets.token_hex(8).encode()
                package = b"\n".join([purpose, secrets.token_hex(32).encode(), b"syntheticsender@gmail.com", secret])
                refused(lambda: store.seal_payload(directory, other, package, secret))
                refused(lambda: store.seal_payload(directory, name, package, secret[:-1]))
            store.seal_payload(directory, name, package, secret)
            sealed = (base / (name + ".encrypted")).read_bytes()
            store.check(secret not in sealed and store.transform("decrypt", sealed, name=name) == package)
            refused(lambda: store.transform("decrypt", sealed, name=other))
            refused(lambda: store.transform("decrypt", sealed))
            refused(lambda: store.preflight(name))
            refused(lambda: store.seal_payload(directory, name, package, secret))
        refused(lambda: store.seal_payload(directory, "../invalid", package, secret))
        print("RUNTIME_ISSUER_SEPARATION_OK")
    finally:
        os.close(directory)
    print("DISPOSABLE_SEAL_OK BINDING_OK NO_OVERWRITE_OK")

    # Simulate service credential mount; never access a real service directory.
    cred = base / reader.NAME
    reader.DIRECTORY = str(base)
    os.environ["CREDENTIALS_DIRECTORY"] = str(base)
    cred.write_bytes(payload)
    cred.chmod(0o400)
    os.chown(cred, 65534, 65534)
    mount("--bind", str(base), str(base))
    os.chmod(base, 0o711)

    def as_service(allowed):
        pid = os.fork()
        if pid == 0:
            try:
                os.setgroups([])
                os.setgid(65534)
                os.setuid(65534)
                if allowed:
                    store.check(reader.bound_secret(reader.read_credential(), client) == dummy)
                else:
                    refused(reader.read_credential)
            except BaseException:
                os._exit(1)
            os._exit(0)
        store.check(os.waitpid(pid, 0)[1] == 0)

    try:
        as_service(False)
        mount("-o", "remount,bind,ro", str(base))
        as_service(True)
        refused(reader.read_credential)
        mount("-o", "remount,bind,rw", str(base))
        cred.chmod(0o444)
        mount("-o", "remount,bind,ro", str(base))
        as_service(False)
        mount("-o", "remount,bind,rw", str(base))
        os.chown(cred, 0, 0)
        acl = reader._service_acl(65534)
        os.setxattr(cred, "system.posix_acl_access", acl)
        mount("-o", "remount,bind,ro", str(base))
        as_service(True)
        mount("-o", "remount,bind,rw", str(base))
        # Same 0440 mask, but an additional named reader. Mode bits alone cannot detect it.
        os.setxattr(cred, "system.posix_acl_access", acl[:12] + struct.pack("<HHI", 2, 4, 65533) + acl[12:])
        mount("-o", "remount,bind,ro", str(base))
        as_service(False)
    finally:
        subprocess.run(["/usr/bin/umount", str(base)], check=True)
    print("READ_ONLY_CREDENTIAL_OK ROOT_REFUSED ACL_EXTRA_READER_REFUSED")


def main():
    store.check(sys.flags.isolated and os.getpid() == 1 and os.getuid() == 0
                and "microsoft" in Path("/proc/version").read_text().lower())
    # Mask the host's systemd store before any credential operation.
    mount("-t", "tmpfs", "-o", "mode=0700,size=2M", "tmpfs", "/var/lib/systemd")
    mount("-t", "tmpfs", "-o", "mode=0711,size=2M", "tmpfs", "/dev/shm")
    store.check(not Path(store.HOST_KEY).exists())
    with tempfile.TemporaryDirectory(dir="/dev/shm") as scratch:
        test_storage(Path(scratch))


if __name__ == "__main__":
    main()
