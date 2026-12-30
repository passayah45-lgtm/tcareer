"""Dedicated notice service entry. Never run from an application shell."""
import os
import sys


def main():
    import pwd
    import resource
    if not (sys.platform == "linux" and sys.flags.isolated and len(sys.argv) == 1
            and os.getuid() == os.geteuid() == pwd.getpwnam("tc_owner_notice_worker").pw_uid != 0
            and resource.getrlimit(resource.RLIMIT_CORE) == (0, 0)
            and not any(key.startswith(("DJANGO_", "PG", "OWNER_")) for key in os.environ)):
        sys.exit(77)
    sys.path.insert(0, "/opt/tcareer-owner/backend")
    from apps.owner_reporting.background import serve
    serve()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(77)
