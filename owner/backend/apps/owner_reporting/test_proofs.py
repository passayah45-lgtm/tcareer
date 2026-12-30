"""Exercise the GitHub protocol without DNS, credentials, sockets or real user data."""
import json
from types import SimpleNamespace
from urllib.parse import parse_qs
from unittest.mock import Mock

from django.core.exceptions import PermissionDenied
import pytest

from apps.owner_reporting import proofs


@pytest.fixture
def exercise(settings, monkeypatch):
    settings.DEBUG = False
    monkeypatch.setattr(proofs, "read_credential", lambda: b"test-client-00000001\n" + b"x"*40)
    policy = SimpleNamespace(callback="https://owner.invalid/callback", owner_id=5,
                             repository_id=23, client_id="test-client-00000001")
    channels = []
    def connect(host, *, timeout):
        connection = Mock()
        channels.append((host, connection))
        def response():
            reply = Mock(status=200)
            if connection.request.call_args.args[0] == "DELETE":
                reply.status = replies[3]
            else:
                reply.read.return_value = replies[len(channels)-1]
            return reply
        connection.getresponse.side_effect = response
        return connection
    monkeypatch.setattr(proofs, "HTTPSConnection", connect)
    replies = [
        b'{"token_type":"bearer","scope":"","access_token":"fixtureonlytesttoken"}',
        b'{"type":"User","id":5}',
        b'{"id":23,"owner":{"type":"User","id":5},"private":false,"archived":false,'
        b'"disabled":false,"fork":false}',
        204,
    ]
    def verify(state="expected"):
        proofs.verify_github(policy, "expected", "verifier", state, "fixture-code")
    return verify, replies, channels


def test_fixed_back_channel(exercise):
    verify, _, channels = exercise
    verify()
    assert [host for host, _ in channels] == ["github.com"] + ["api.github.com"] * 3
    exchange, actor, repository, cleanup = [connection.request.call_args for _, connection in channels]
    assert cleanup.args == ("DELETE", "/applications/test-client-00000001/token")
    assert cleanup.kwargs["headers"]["Authorization"].startswith("Basic ")
    assert json.loads(cleanup.kwargs["body"]) == {"access_token": "fixtureonlytesttoken"}
    assert exchange.args == ("POST", "/login/oauth/access_token")
    assert "Authorization" not in exchange.kwargs["headers"]
    assert parse_qs(exchange.kwargs["body"])["code_verifier"] == ["verifier"]
    assert parse_qs(exchange.kwargs["body"])["client_secret"] == ["x"*40]
    assert actor.args == ("GET", "/user")
    assert repository.args == ("GET", "/repositories/23")
    for call in (actor, repository):
        assert call.kwargs["headers"]["Authorization"] == "Bearer fixtureonlytesttoken"
        assert call.kwargs["body"] is None
    assert all(conn.close.called for _, conn in channels)


def test_state_before_exchange(exercise):
    verify, _, channels = exercise
    with pytest.raises(PermissionDenied):
        verify("stale")
    assert not channels


@pytest.mark.parametrize("position,body", [
    (0, b'{"token_type":"bearer","scope":"repo","access_token":"fixtureonlytesttoken"}'),
    (0, b"not-json"), (0, b"x" * 65537), (0, b"[]"),
    (1, b'{"type":"User","id":6}'), (1, b'{"type":"Organization","id":5}'),
    (2, b'{"id":23,"owner":{"id":5,"type":"User"}}'),
])
def test_unexpected_response(exercise, position, body):
    verify, replies, channels = exercise
    replies[position] = body
    with pytest.raises(PermissionDenied):
        verify()
    issued = position > 0 or b'"access_token"' in body
    assert len(channels) == position + 1 + int(issued)
    if issued:
        assert channels[-1][1].request.call_args.args[0] == "DELETE"
    assert all(conn.close.called for _, conn in channels)


@pytest.mark.parametrize("status", [301, 302, 307, 401, 403, 429, 500])
def test_no_redirect_or_retry(monkeypatch, status):
    transport = Mock()
    monkeypatch.setattr(proofs, "HTTPSConnection", transport)
    connection = transport.return_value
    connection.getresponse.return_value.status = status
    with pytest.raises(PermissionDenied):
        proofs.github_request("api.github.com", "/user", bearer="fixtureonlytesttoken")
    assert transport.call_count == 1 and connection.request.call_count == 1
    connection.getresponse.return_value.read.assert_not_called()
    connection.close.assert_called_once()


@pytest.mark.parametrize("case", ["extra_scope", "revocation_failed", "unexpected_type"])
def test_cleanup_required(exercise, case):
    verify, replies, channels = exercise
    if case == "revocation_failed":
        replies[3] = 500
    elif case == "extra_scope":
        replies[0] = replies[0].replace(b'"scope":""', b'"scope":"repo"')
    else:
        replies[0] = replies[0].replace(b'"bearer"', b'"other"')
    with pytest.raises(PermissionDenied):
        verify()
    assert len(channels) == (4 if case == "revocation_failed" else 2)
    assert channels[-1][1].request.call_args.args[0] == "DELETE"


def test_wrong_host_before_connection(monkeypatch):
    transport = Mock()
    monkeypatch.setattr(proofs, "HTTPSConnection", transport)
    with pytest.raises(PermissionDenied):
        proofs.github_request("github.com", "/user", bearer="fixtureonlytesttoken")
    transport.assert_not_called()


@pytest.mark.parametrize("case", ["debug", "setting", "permission", "missing", "other_client",
                                  "short", "oversize", "newline", "binary"])
def test_only_bound_service_credential(exercise, settings, monkeypatch, case):
    verify, _, channels = exercise
    if case == "debug":
        settings.DEBUG = True
    elif case == "setting":
        settings.OWNER_GITHUB_CLIENT_SECRET = "x"*40
    else:
        def reader():
            if case == "permission":
                raise PermissionError("private detail")
            if case == "missing":
                raise FileNotFoundError("private detail")
            if case == "other_client":
                return b"test-client-00000002\n" + b"x"*40
            return b"test-client-00000001\n" + {
                "short": b"x"*31, "oversize": b"x"*513, "newline": b"x"*40 + b"\n",
                "binary": b"x"*40 + b"\xff"}[case]
        monkeypatch.setattr(proofs, "read_credential", reader)
    with pytest.raises(PermissionDenied, match="^Owner reporting unavailable\\.$"):
        verify()
    assert not channels
