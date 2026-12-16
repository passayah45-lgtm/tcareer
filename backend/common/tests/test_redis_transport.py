"""Exercise the production Redis path even when CI uses the in-memory task broker."""
from pathlib import Path
from types import SimpleNamespace

from kombu.transport.redis import Channel
from redis import Redis, __version__


def test_redis_transport_accepts_the_pinned_client_without_connecting():
    # The transport verifies the client version at channel startup, not pip install.
    client = Channel._get_client(SimpleNamespace(global_keyprefix=""))
    assert issubclass(client, Redis)
    requirements = Path(__file__).resolve().parents[2] / "requirements"
    for name in ("base.txt", "linux-production.lock"):
        fields = (requirements / name).read_text(encoding="utf-8").splitlines()
        assert [line.split()[0] for line in fields if line.startswith("redis==")] == ["redis==" + __version__]
