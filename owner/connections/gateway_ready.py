"""Fail the private gateway start if the runtime directory or socket is not isolated."""
import os
from pathlib import Path
import stat
import sys
import time


def check(path, kind, mode):
    info = path.lstat()
    if not (kind(info.st_mode) and stat.S_IMODE(info.st_mode) == mode
            and info.st_uid == os.geteuid() != 0 and info.st_gid == os.getegid() != 0):
        sys.exit(77)


def ready():
    import grp
    import pwd
    if (not sys.flags.isolated or len(sys.argv) != 1
            or pwd.getpwuid(os.geteuid()).pw_name != "tc_owner_gateway"
            or grp.getgrgid(os.getegid()).gr_name != "tc_owner_connector"):
        sys.exit(77)
    directory = Path("/run/tcareer-private-center")
    check(directory, stat.S_ISDIR, 0o710)
    check(directory / "private", stat.S_ISDIR, 0o700)
    path = directory / "https.sock"
    for _ in range(100):
        try:
            info = path.lstat()
        except FileNotFoundError:
            time.sleep(.05)
            continue
        if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid():
            sys.exit(77)
        path.chmod(0o660)
        check(path, stat.S_ISSOCK, 0o660)
        return
    sys.exit(77)


if __name__ == "__main__":
    ready()
