"""Notice relay only: fixed SMTP peer, protected sender credential, no retries."""
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
import os
import re
import smtplib
import socket
import ssl
import stat
import struct
import time

from owner_mail_relay import SUBJECTS, check

HOST = "smtp.gmail.com"
PORT = 587
NOTICE = "A new registration was recorded on T-Career."
UNITS = {"notice": "notices", "verification": "inbox"}


class PrivateSMTP(smtplib.SMTP):
    """Keep the SMTP TLS hostname, but never dial an IP from the credential holder."""

    def __init__(self, purpose):
        self.unit = UNITS[purpose]
        super().__init__(HOST, PORT, local_hostname="tcareerjobs.com", timeout=2)

    def _get_socket(self, host, port, timeout):
        import grp

        check((host, port) == (HOST, PORT))
        path = f"/run/tcareer-owner-{self.unit}-smtp.sock"
        info = os.lstat(path)
        gid = grp.getgrnam("tc_owner_" + self.unit).gr_gid
        check(stat.S_ISSOCK(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o660
              and info.st_uid == 0 and info.st_gid == gid and gid != 0 and gid in os.getgroups())
        stream = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            stream.settimeout(timeout)
            stream.connect(path)
            # The system manager, not the unprivileged forwarder, created the listener.
            peer = stream.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
            check(struct.unpack("3i", peer)[1] == 0)
            return stream
        except BaseException:
            stream.close()
            raise


def read_smtp(purpose):
    from apps.owner_reporting.github_storage import _read

    unit = UNITS[purpose]
    return _read("tcareer-owner." + purpose + "-smtp", 65, 512,
                 location=f"/run/credentials/tcareer-owner-{unit}.service")


class GmailTransport:
    def __init__(self, *, destination, binding, purpose, credential, current):
        check(purpose in ("notice", "verification") and re.fullmatch("[0-9a-f]{64}", binding))
        check(re.fullmatch(r"[a-z0-9]{6,30}@gmail\.com", destination))
        check(type(credential) is bytes and 64 < len(credential) <= 512)
        check(credential.isascii() and credential.count(b"\n") == 3)
        kind, pin, sender, secret = credential.decode("ascii").split("\n")
        check(kind == purpose and pin == binding)
        check(re.fullmatch(r"[a-z0-9][a-z0-9.]{5,63}@gmail\.com", sender)
              and sender.replace(".", "") != destination.replace(".", ""))
        check(re.fullmatch("[!-~]{16,128}", secret))
        self.destination, self.binding, self.purpose = destination, binding, purpose
        self.sender, self._secret, self.current = sender, secret, current

    def __call__(self, recipient, subject, body):
        check(recipient == self.destination)
        if self.purpose == "notice":
            check(subject in SUBJECTS and body == NOTICE)
        else:
            check(subject == "Confirm registration inbox" and re.fullmatch(
                r"Confirm T-Career registration alerts only\. This cannot sign you in\.\n"
                r"Reference: [0-9a-f]{64}\nCode: [0-9a-f]{16}\n"
                r"Expires within two minutes\. Ignore this if you did not request it\.", body))
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = self.sender, recipient, subject
        message["Date"], message["Message-ID"] = formatdate(usegmt=True), make_msgid(domain="tcareerjobs.com")
        message.set_content(body)
        deadline = time.monotonic() + 4
        try:
            check(self.current() == self.binding)
            context = ssl.create_default_context()
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            with PrivateSMTP(self.purpose) as smtp:
                check(smtp.ehlo()[0] == 250 and smtp.has_extn("starttls"))
                check(smtp.starttls(context=context)[0] == 220 and smtp.ehlo()[0] == 250)
                check(time.monotonic() < deadline and self.current() == self.binding)
                smtp.login(self.sender, self._secret)
                check(time.monotonic() < deadline and self.current() == self.binding)
                return not smtp.send_message(message, from_addr=self.sender, to_addrs=[recipient])
        except Exception:
            # Never expose server text, credentials or codes. An uncertain send is not retryable.
            raise ValueError("Mail handoff not confirmed") from None
