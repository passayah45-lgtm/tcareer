"""Isolated service entry point. The OS account determines purpose, never a request or flag."""
import os
import re
import select
import sys
import time


def require(ok):
    if not ok:
        raise ValueError("Private mail unavailable")


def load_service(unit):
    from apps.owner_reporting import delivery, github_storage, runtime
    from owner_mail_service import InboxService, NoticeService

    require(unit in ("inbox", "notices"))
    directory = f"/run/credentials/tcareer-owner-{unit}.service"

    def read(suffix, low, high):
        return github_storage._read("tcareer-owner." + suffix, low, high, location=directory)

    if unit == "notices":
        config = runtime.document(read("notices", 128, 2048))
        require(set(config) == {"approval", "enabled"} and config["enabled"] is True)
        permit = delivery.DeliveryApproval(**config["approval"])
        permit.current()
        return NoticeService.from_protected_sender(approval=permit)

    config = runtime.document(read("inbox-policy", 128, 1024))
    require(set(config) == {"enabled", "hold", "release", "pin", "gmail", "public_key", "until"})
    require(config["enabled"] is True and config["hold"] is False
            and type(config["until"]) is int and time.time() < config["until"])
    require(re.fullmatch("[0-9a-f]{64}", config["pin"]) and re.fullmatch("[0-9a-f]{64}", config["public_key"]))
    binding = runtime.Authority(config["release"]).reporting_binding(config["pin"])

    class BoundInbox(InboxService):
        def check_window(self):
            require(time.time() < config["until"] and self.authority.reporting_binding(self.pin) == binding)

        def ready(self, pin):
            return self.binding == binding and time.time() < config["until"] and super().ready(pin)

    return BoundInbox.from_protected_sender(
        release=config["release"], pin=config["pin"], destination=config["gmail"],
        public_key=bytes.fromhex(config["public_key"]), credential=read("inbox", 96, 96))


def identity():
    import grp
    import pwd
    import resource

    require(sys.platform == "linux" and sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv) == 1)
    require(os.getuid() == os.geteuid() != 0 and os.getgid() == os.getegid() != 0)
    require(resource.getrlimit(resource.RLIMIT_CORE) == (0, 0))
    require(not any(k.startswith(("DJANGO_", "PG", "OWNER_", "SMTP_", "EMAIL_", "SSL_CERT_"))
                    for k in os.environ))
    name = pwd.getpwuid(os.geteuid()).pw_name
    unit, caller, group = {
        "tc_owner_inbox": ("inbox", "tc_owner_runtime", "tc_owner_runtime"),
        "tc_owner_notices": ("notices", "tc_owner_notice_worker", "tc_owner_notice_readers"),
    }[name]
    caller_uid = pwd.getpwnam(caller).pw_uid
    require(caller_uid > 0 and caller_uid != os.geteuid())
    require(grp.getgrnam(group).gr_gid == os.getegid())
    require(set(os.getgroups()).issubset({os.getegid(), grp.getgrnam(name).gr_gid}))
    return unit, caller_uid


def run(service, caller_uid):
    from owner_mail_service import listen, serve_one, NoticeService

    # An expired or replaced grant ends the process even when the socket is idle.
    validate = service.approval.current if type(service) is NoticeService else service.check_window
    validate()
    with listen(service) as listener:
        while True:
            readable, _, _ = select.select([listener], [], [], 1)
            validate()
            if readable:
                serve_one(listener, service, caller_uid=caller_uid)


def main():
    unit, caller_uid = identity()
    sys.path[:0] = ["/opt/tcareer-owner/backend", "/opt/tcareer-owner"]
    run(load_service(unit), caller_uid)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # No credentials, provider responses or traces in the journal.
        sys.exit(77)
