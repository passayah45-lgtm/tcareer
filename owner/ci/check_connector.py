"""Exercise the private stream endpoint without network, accounts, or credentials."""
from contextlib import nullcontext
from pathlib import Path
import selectors
import stat
import struct
import sys
from types import SimpleNamespace as Row
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "connections"))
# The CI runner does not have the production service accounts.
with patch.dict(sys.modules, grp=Mock(), pwd=Mock()):
    import owner_socket_link as link


class ConnectorTests(unittest.TestCase):
    def setUp(self):
        self.io, self.net = Mock(), Mock()
        self.io.getuid.return_value = self.io.geteuid.return_value = 31
        self.io.getgid.return_value = self.io.getegid.return_value = 32
        self.io.getgroups.return_value = [32]
        self.io.isatty.return_value = False
        self.directory, self.address = Mock(), Mock()
        self.directory.lstat.return_value = self.info(stat.S_IFDIR | 0o710)
        self.address.lstat.return_value = self.info(stat.S_IFSOCK | 0o660)
        self.stream = self.net.socket.return_value
        self.stream.getsockopt.return_value = struct.pack("3i", 10, 33, 32)
        users = {"tc_owner_connector": Row(pw_uid=31), "tc_owner_gateway": Row(pw_uid=33)}
        groups = {"tc_owner_connector": Row(gr_gid=32)}
        for ctx in (patch.multiple(link, os=self.io, socket=self.net, pwd=Row(getpwnam=users.__getitem__),
                                  grp=Row(getgrnam=groups.__getitem__)),
                    patch.object(sys, "argv", ["owner_socket_link.py"]),
                    patch.object(link.DIRECTORY.__class__, "lstat", autospec=True, side_effect=self.lookup)):
            ctx.start()
            self.addCleanup(ctx.stop)

    def lookup(self, path):
        return {link.DIRECTORY: self.directory, link.ENDPOINT: self.address}[path].lstat()

    @staticmethod
    def info(mode, inode=1):
        return Row(st_mode=mode, st_uid=33, st_gid=32, st_dev=1, st_ino=inode)

    def test_only_fixed_unix_socket(self):
        self.assertIs(link.checked_link(), self.stream)
        self.net.socket.assert_called_once_with(self.net.AF_UNIX)
        self.stream.connect.assert_called_once_with(str(Path("/run/tcareer-private-center/https.sock")))
        self.stream.getsockopt.assert_called_once_with(self.net.SOL_SOCKET, self.net.SO_PEERCRED, 12)
        self.assertEqual(self.address.lstat.call_count, 2)

    def test_process_restrictions_before_connect(self):
        for method, value in (("getuid", 0), ("geteuid", 33), ("getgid", 42), ("getegid", 0),
                              ("getgroups", [32, 33]), ("isatty", True)):
            with self.subTest(method=method), patch.object(self.io, method, return_value=value):
                with self.assertRaises(PermissionError):
                    link.checked_link()
        with patch.object(sys, "argv", ["link", "other"]), self.assertRaises(PermissionError):
            link.checked_link()
        self.net.socket.assert_not_called()

    def test_unsafe_path_refused(self):
        for obj, mode in ((self.directory, stat.S_IFDIR | 0o770), (self.address, stat.S_IFSOCK | 0o666),
                          (self.address, stat.S_IFLNK | 0o660), (self.address, stat.S_IFREG | 0o660)):
            with patch.object(obj, "lstat", return_value=self.info(mode)), self.assertRaises(PermissionError):
                link.checked_link()
        self.net.socket.assert_not_called()

    def test_wrong_peer_closes_stream(self):
        self.stream.getsockopt.return_value = struct.pack("3i", 10, 31, 32)
        with self.assertRaises(PermissionError):
            link.checked_link()
        self.stream.close.assert_called_once()

    def test_changed_socket_closes_stream(self):
        self.address.lstat.side_effect = [self.info(stat.S_IFSOCK | 0o660, n) for n in (1, 2)]
        with self.assertRaises(PermissionError):
            link.checked_link()
        self.stream.close.assert_called_once()


class RelayTests(unittest.TestCase):
    def setUp(self):
        self.stream, self.io, self.poll = Mock(), Mock(), Mock()
        self.stream.fileno.return_value = 9
        self.clock = Mock()
        events = Row(EVENT_READ=selectors.EVENT_READ, EVENT_WRITE=selectors.EVENT_WRITE,
                     DefaultSelector=lambda: nullcontext(self.poll))
        ctx = patch.multiple(link, os=self.io, time=self.clock, selectors=events)
        ctx.start()
        self.addCleanup(ctx.stop)

    def test_deadline_even_when_ready(self):
        self.poll.select.return_value = [(Row(fd=0), selectors.EVENT_READ)]
        for times, waits in (([0, 300], []), ([0, 299, 300], [call(1)])):
            self.poll.reset_mock()
            self.clock.monotonic.side_effect = times
            with self.assertRaises(TimeoutError):
                link.relay(self.stream)
            self.assertEqual(self.poll.select.call_args_list, waits)
        self.io.read.assert_not_called()
        self.io.write.assert_not_called()

    def test_idle(self):
        self.poll.select.return_value = []
        self.clock.monotonic.side_effect = [0, 2]
        with self.assertRaises(TimeoutError):
            link.relay(self.stream)
        self.poll.select.assert_called_once_with(45)

    def test_partial_writes_and_half_close(self):
        self.clock.monotonic.return_value = 1
        incoming = [(Row(fd=0), selectors.EVENT_READ)]
        send = [(Row(fd=9), selectors.EVENT_WRITE)]
        receive = [(Row(fd=9), selectors.EVENT_READ)]
        self.poll.select.side_effect = [incoming, send, send, incoming, receive,
                                        [(Row(fd=1), selectors.EVENT_WRITE)], receive]
        self.io.read.side_effect = [b"abcd", b"", b"reply", b""]
        self.io.write.side_effect = [1, 3, 5]
        link.relay(self.stream)
        self.assertEqual(self.io.write.call_args_list, [call(9, b"abcd"), call(9, b"bcd"), call(1, b"reply")])
        self.stream.shutdown.assert_called_once_with(link.socket.SHUT_WR)


if __name__ == "__main__":
    unittest.main()
