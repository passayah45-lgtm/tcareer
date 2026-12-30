"""Loopback socket pair with a temporary certificate. Never connect to a mail provider."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email import message_from_bytes, policy
import socket
import ssl

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
import pytest

import owner_gmail as gmail


def credential(binding):
    return ("notice\n" + binding + "\nsyntheticsender@gmail.com\n" + "x"*16).encode()


def serve(peer, context, messages):
    def line():
        data = bytearray()
        while not data.endswith(b"\r\n"):
            b = peer.recv(1)
            assert b and len(data) < 4096
            data.extend(b)
        return bytes(data)

    with peer:
        peer.sendall(b"220 local test\r\n")
        assert line().startswith(b"ehlo ")
        peer.sendall(b"250-test\r\n250 STARTTLS\r\n")
        assert line() == b"STARTTLS\r\n"
        peer.sendall(b"220 start\r\n")
        with context.wrap_socket(peer, server_side=True) as peer:
            assert line().startswith(b"ehlo ")
            peer.sendall(b"250-test\r\n250 AUTH PLAIN\r\n")
            assert line().startswith(b"AUTH PLAIN ")
            peer.sendall(b"235 ok\r\n")
            for prefix in (b"mail FROM:", b"rcpt TO:"):
                assert line().startswith(prefix)
                peer.sendall(b"250 ok\r\n")
            assert line() == b"data\r\n"
            peer.sendall(b"354 continue\r\n")
            messages.append(message_from_bytes(b"".join(iter(line, b".\r\n")), policy=policy.default))
            peer.sendall(b"250 delivered\r\n")
            assert line() == b"QUIT\r\n"
            peer.sendall(b"221 bye\r\n")


@pytest.fixture
def receiver(monkeypatch, tmp_path):
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(timezone.utc)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, gmail.HOST)])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=5))
            .not_valid_after(now+timedelta(minutes=5))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(gmail.HOST)]), critical=False)
            .sign(key, hashes.SHA256()))
    path = tmp_path / "test.pem"
    path.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(str(path))
    client = ssl.create_default_context(cafile=str(path))
    monkeypatch.setattr(gmail.ssl, "create_default_context", lambda: client)
    messages, jobs = [], []
    with ThreadPoolExecutor(max_workers=1) as pool:
        def connect(self, host, port, timeout):
            assert (host, port) == ("smtp.gmail.com", 587) and not jobs
            left, right = socket.socketpair()
            left.settimeout(timeout)
            right.settimeout(timeout)
            jobs.append(pool.submit(serve, right, server, messages))
            return left
        monkeypatch.setattr(gmail.smtplib.SMTP, "_get_socket", connect)
        yield messages
        for job in jobs:
            job.result(timeout=4)


def test_separate_sender_credentials(monkeypatch):
    from apps.owner_reporting import github_storage
    from owner_mail_service import NoticeService

    pin = "a"*64
    def read(name, minimum, maximum, *, location):
        assert name == "tcareer-owner.notice-smtp"
        assert location == "/run/credentials/tcareer-owner-notices.service"
        return credential(pin)
    monkeypatch.setattr(github_storage, "_read", read)
    assert gmail.read_smtp("notice") == credential(pin)
    for purpose, binding, raw in [("verification", pin, credential(pin)), ("notice", "b"*64, credential(pin)),
                                  ("notice", pin, b"\xff"*128)]:
        with pytest.raises(ValueError, match="Relay unavailable"):
            gmail.GmailTransport(destination="syntheticfixture@gmail.com", purpose=purpose,
                                 binding=binding, credential=raw, current=lambda: pin)
    with pytest.raises(ValueError):
        NoticeService.from_protected_sender(approval=None)


def test_no_plaintext_or_redirect(monkeypatch):
    from unittest.mock import MagicMock

    peer = MagicMock()
    peer.ehlo.return_value = (250, b"")
    peer.has_extn.return_value = False
    peer.__enter__.return_value = peer
    monkeypatch.setattr(gmail.smtplib, "SMTP", lambda *a, **kw: peer)
    pin = "a"*64
    recipient = "syntheticfixture@gmail.com"
    transport = gmail.GmailTransport(destination=recipient, binding=pin, purpose="notice",
                                    credential=credential(pin), current=lambda: pin)
    for address, body in [(recipient, gmail.NOTICE), ("another@gmail.com", gmail.NOTICE), (recipient, "private")]:
        with pytest.raises(ValueError):
            transport(address, "New student registration", body)
    peer.login.assert_not_called()
    peer.send_message.assert_not_called()
