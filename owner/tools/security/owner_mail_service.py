"""Private relay endpoints. The launcher provides separate service identities and credentials."""
import os
import socket
import stat

from apps.owner_reporting import private_mail as wire
from apps.owner_reporting.runtime import Authority
from owner_mail_relay import InboxVerifier, RegistrationDelivery, check
from owner_gmail import GmailTransport, read_smtp


class Relay:
    def gmail(self, credential, purpose, binding):
        def current():
            check(self.ready(self.pin))
            return binding
        return GmailTransport(destination=self.destination, binding=binding, purpose=purpose,
                              credential=credential, current=current)

    def __init__(self, *, release, pin, destination, deliver):
        self.authority = Authority(release)
        self.pin, self.destination, self.deliver = pin, destination, deliver
        self.binding = None

    def ready(self, pin):
        return pin == self.pin and self.authority.reporting_binding(pin) == self.binding

    def handle(self, message):
        action, pin, binding, *fields = message
        self.binding = binding
        try:
            check(self.ready(pin))
            result = self.perform(action, fields)
            check(self.ready(pin))
            return result
        finally:
            self.binding = None


class InboxService(Relay):
    path = wire.INBOX

    @classmethod
    def from_protected_sender(cls, **options):
        return cls(smtp=read_smtp("verification"), **options)

    def __init__(self, *, credential, public_key, smtp=None, deliver=None, **options):
        check((smtp is None) != (deliver is None))
        super().__init__(deliver=deliver, **options)
        if smtp is not None:
            self.deliver = self.gmail(smtp, "verification", self.pin)
        self.verifier = InboxVerifier.from_credential(
            credential, pin=self.pin, destination=self.destination, public_key=public_key,
            ready=self.ready, deliver=self.deliver)
        self.issued_for = None

    def perform(self, action, fields):
        reference, value = fields
        if action == "issue":
            check(type(value) is int)
            self.verifier.issue(self.pin, reference, value)
            self.issued_for = self.binding
            return True
        check(action == "confirm" and self.binding == self.issued_for)
        return self.verifier.confirm(self.pin, reference, value).hex()


class NoticeService(Relay):
    path = wire.NOTICES

    @classmethod
    def from_protected_sender(cls, *, approval):
        return cls(approval=approval, smtp=read_smtp("notice"))

    def __init__(self, *, approval, deliver=None, smtp=None):
        from apps.owner_reporting.delivery import DeliveryApproval
        check(type(approval) is DeliveryApproval and (smtp is None) != (deliver is None))
        self.approval = approval
        self.pin, self.destination, self.binding = approval.pin, approval.gmail, None
        if smtp is not None:
            deliver = self.gmail(smtp, "notice", approval.binding)
        self.delivery = RegistrationDelivery(pin=self.pin, destination=self.destination,
                                             ready=self.ready, deliver=deliver)

    def ready(self, pin):
        return pin == self.pin and self.approval.current() == self.binding

    def perform(self, action, fields):
        index, = fields
        check(action == "notice" and type(index) is int and 0 <= index < len(wire.SUBJECTS))
        return self.delivery(self.destination, wire.SUBJECTS[index])


def listen(service):
    """Never replace a stale socket. Require an exclusive, service-owned runtime directory."""
    meta = os.stat(os.path.dirname(service.path), follow_symlinks=False)
    check(stat.S_ISDIR(meta.st_mode) and stat.S_IMODE(meta.st_mode) == 0o750
          and meta.st_uid == os.geteuid() != 0 and meta.st_gid == os.getegid())
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        listener.bind(service.path)
        os.chmod(service.path, 0o660)
        listener.listen(4)
        return listener
    except BaseException:
        listener.close()
        raise


def serve_one(listener, service, *, caller_uid):
    # Synchronous, one request per connection. No transport retries or exception logging.
    conn, _ = listener.accept()
    with conn:
        try:
            wire.peer(conn, caller_uid)
            result = service.handle(wire.receive(conn))
        except Exception:
            result = False
        try:
            conn.settimeout(1)
            wire.send(conn, [result])
        except OSError:
            pass
