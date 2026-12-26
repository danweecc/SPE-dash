"""Loopback regression. Supply a private package for the optional wake test."""

import socket
import sys
import unittest
from types import SimpleNamespace
from pathlib import Path
from bridge import Bridge
from connectors import Connectors


class Tests(unittest.TestCase):
    def setUp(self):
        self.bridge = Bridge(0)
        self.addCleanup(self.bridge.close)
        self.client = socket.create_connection(
            self.bridge.server.getsockname(), timeout=1
        )
        self.addCleanup(self.client.close)
        self.client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        cpu = SimpleNamespace(rx=[[], []], tx=[[], bytearray()], overrides={})
        self.r = SimpleNamespace(
            m=cpu,
            p=cpu,
            send=cpu.rx[1].extend,
            board=SimpleNamespace(live=True),
            note=lambda x: None,
        )
        self.r.io = Connectors(self.r)

    def feed(self, data):
        self.client.sendall(data)
        for _ in range(30):
            self.bridge.poll(self.r)

    def test_lines(self):
        self.feed(b"SPE")
        self.assertFalse(self.r.m.rx[1])
        self.feed(b"LAB1\n\x02\x01\x01\x01\x02X")
        self.assertEqual(self.client.recv(4), b"LAB1")
        self.assertTrue(self.r.io.effective(2))
        self.feed(b"Y\x03\x01\x01")
        self.assertTrue(self.r.io.effective(3))
        self.assertEqual(bytes(self.r.m.rx[1]), b"XY")
        self.bridge.drop()
        self.assertEqual(self.r.io.level[2:4], [False, False])

    def test_raw(self):
        self.feed(bytes.fromhex("555555019090"))
        self.assertEqual(bytes(self.r.m.rx[1]), bytes.fromhex("555555019090"))
        self.r.m.tx[1].extend(b"response")
        self.bridge.poll(self.r)
        self.assertEqual(self.client.recv(8), b"response")

    @unittest.skipUnless(
        len(sys.argv) == 2 and Path(sys.argv[1]).is_file(), "pass a package for wake"
    )
    def test_wake(self):
        from lab import Rig

        self.r = r = Rig(Path(sys.argv[1]))
        r.board.mode(True)
        r.board.off()
        self.feed(b"SPELAB1\n")
        self.assertEqual(self.client.recv(4), b"LAB1")

        def lines(d, s):
            self.feed(bytes([2, 1, d, 3, 1, s]))
            r.step()

        lines(1, 0)
        self.assertFalse(r.board.live)
        lines(0, 1)
        self.assertTrue(r.board.opto)
        r.advance(1000)
        self.assertTrue(r.board.live)
        lines(1, 0)
        r.advance(3000)
        lines(0, 0)
        self.assertTrue(r.board.live and r.board.hold)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
