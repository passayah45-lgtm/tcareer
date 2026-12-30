"""One-time attended storage. No network, plaintext files, key setup or overwrite."""
import getpass
import hmac
import os
import re
import stat
import subprocess
import sys
import warnings

NAME = "tcareer-owner.github"
RUNTIME = "tcareer-owner.runtime"
ISSUER = "tcareer-owner.inbox"
INBOX_POLICY = "tcareer-owner.inbox-policy"
NOTICES = "tcareer-owner.notices"
VERIFY_SMTP = "tcareer-owner.verification-smtp"
NOTICE_SMTP = "tcareer-owner.notice-smtp"
NAMES = (NAME, RUNTIME, ISSUER, INBOX_POLICY, NOTICES, VERIFY_SMTP, NOTICE_SMTP)
DIRECTORY = "/etc/tcareer-owner"
FILE = NAME + ".encrypted"
HOST_KEY = "/var/lib/systemd/credential.secret"


def check(condition):
    if not condition:
        raise ValueError("Storage unavailable")


def preflight(name=NAME):
    check(name in NAMES)
    # Never invoke host encryption against an uninitialized machine.
    key = os.stat(HOST_KEY, follow_symlinks=False)
    check(stat.S_ISREG(key.st_mode) and key.st_uid == 0 and key.st_nlink == 1
          and key.st_size > 0 and not key.st_mode & 0o077)
    directory = os.open(DIRECTORY, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(directory)
        check(info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o700)
        try:
            os.stat(name + ".encrypted", dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            return directory
        raise FileExistsError
    except BaseException:
        os.close(directory)
        raise


def transform(action, data, *, name=None):
    name = NAME if name is None else name
    check(name in NAMES and action in ("encrypt", "decrypt"))
    options = ["--with-key=host"] if action == "encrypt" else []
    result = subprocess.run(
        ["/usr/bin/systemd-creds", "--name=" + name, *options, action, "-", "-"],
        env={"LANG": "C"}, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=10, check=False)
    check(result.returncode == 0 and 0 < len(result.stdout) <= 32768)
    return result.stdout


def seal(directory, client, first, repeat):
    check(re.fullmatch(r"[a-zA-Z0-9_-]{20}", client))
    check(re.fullmatch(r"[!-~]{32,512}", first) and hmac.compare_digest(first, repeat))
    payload = (client + "\n" + first).encode("ascii")
    seal_payload(directory, NAME, payload, first.encode("ascii"))


def seal_payload(directory, name, payload, sensitive):
    check(name in NAMES and 32 <= len(payload) <= 16384)
    if name in (VERIFY_SMTP, NOTICE_SMTP):
        purpose = b"verification" if name == VERIFY_SMTP else b"notice"
        check(payload.count(b"\n") == 3 and payload.startswith(purpose + b"\n")
              and re.fullmatch(rb"[!-~]{16,128}", sensitive)
              and hmac.compare_digest(payload.rsplit(b"\n", 1)[1], sensitive))
    else:
        check(len(sensitive) >= 32 and sensitive in payload)
    filename = name + ".encrypted"
    encrypted = transform("encrypt", payload, name=name)
    check(sensitive not in encrypted and
          hmac.compare_digest(transform("decrypt", encrypted, name=name), payload))
    # O_EXCL protects even against a second setup completing during the prompts.
    fd = os.open(filename, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600, dir_fd=directory)
    with os.fdopen(fd, "wb") as out:
        out.write(encrypted)
        out.flush()
        os.fsync(out.fileno())
    os.fsync(directory)
    fd = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    try:
        info = os.fstat(fd)
        check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == 0
              and stat.S_IMODE(info.st_mode) == 0o600 and os.read(fd, 32769) == encrypted)
    finally:
        os.close(fd)


def main():
    check(sys.platform == "linux" and sys.flags.isolated and len(sys.argv) == 1)
    check(os.getuid() == os.geteuid() == 0 and all(os.isatty(i) for i in range(3)))
    check(os.ttyname(0) == os.ttyname(1) == os.ttyname(2) and os.tcgetpgrp(0) == os.getpgrp())
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    warnings.simplefilter("error", getpass.GetPassWarning)
    directory = preflight()
    try:
        print("T-Career Owner Reporting only | Storage only, no activation")
        client = input("GitHub Client ID (not the numeric application ID): ")
        check(re.fullmatch(r"[a-zA-Z0-9_-]{20}", client))
        check(input("Type STORE to continue: ") == "STORE")
        seal(directory, client, getpass.getpass("GitHub client secret (hidden): "),
             getpass.getpass("Repeat client secret (hidden): "))
        print("ENCRYPTED_STORAGE_OK NO_ACTIVATION")
    finally:
        os.close(directory)


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt):
        sys.exit("HOLD STORAGE. Preserve existing files. Do not retry.")
