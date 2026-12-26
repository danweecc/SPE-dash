"""Tiny original MIPS loops, no amplifier image or device needed."""

import unittest
from collections import Counter
from types import SimpleNamespace

from unicorn import UC_HOOK_CODE

from continuous import BASE, PC, Chip
from core_loop import cores
from fast_blocks import LIB, MappedCPU, attach, attach_io, attach_special


def chip(peer):
    # Each vector immediately returns. The foreground branch spins on itself.
    cpu = MappedCPU(bytes(4096) + bytes.fromhex("ffff001000000000"), None)
    u = cpu.u
    u.reg_write(PC, BASE + 4096)

    def fail(*args):
        raise AssertionError("unexpected instruction fallback")

    for vec in (0, 5, 9, 13, 17, 31, 32, 24):
        u.mem_write(0x1D000204 + 32 * vec, bytes.fromhex("ffff001000000000"))
        attach_special(u, BASE + 512 + 32 * vec, fail, ("eret", 0))
    regs = attach_io(u, fail)
    regs.peer = int(peer)
    c = Chip.__new__(Chip)
    c.u = u
    c.c = cpu
    c.backend = "native"
    c.tracker = attach(u)
    c.recent = regs
    c.io_words = cpu.words
    c.now = 0
    c.cp = Counter({(9, 0): 0xFFFFFFF0, (11, 0): 8, (12, 0): 1, (15, 1): BASE})
    c.irqs = Counter()
    c.wait = 4096
    c.seen = set()
    c.active = False
    c.mirror_gate = False
    c.partner = None
    c.peer = peer
    c.prepare_io = c.finish_io = lambda: None
    return c


def rig():
    return SimpleNamespace(m=chip(False), p=chip(True), _parallel=None)


def enable(c, vec):
    k = 0x81090 // 4 + 4 * (vec // 4)
    c.io_words[k] |= 2 << (8 * (vec % 4) + 2)
    c.io_words[0x81060 // 4] |= 1 << vec


@unittest.skipUnless(LIB.is_file(), "build native helper")
class CoreTest(unittest.TestCase):
    def test_count_wrap_priority_and_peer(self):
        for parallel in (False, True):
            r = rig()
            for c in (r.m, r.p):
                for vec in (0, 5, 13):
                    enable(c, vec)
                c.io_words[0x81030 // 4] = 8192
                c.ic1_after = True
            with cores(r, parallel):
                r._parallel(9000)
                for c in (r.m, r.p):
                    self.assertEqual(c.cp[9, 0], 8984)
                    self.assertEqual(c.cp[12, 0], 1)
                    self.assertEqual(c.cp[14, 0], BASE + 4096)
                    self.assertEqual(c.slice_limit, 1250)
                    self.assertEqual(c.irqs[0], 1)
                    self.assertEqual(c.irqs[5], 1)
                    self.assertEqual(c.irqs[13], int(c.peer))
                    c.cp[12, 0] = 1 | (2 << 10)
                r._parallel(18000)
                self.assertEqual(r.m.irqs[0], 1)
                self.assertEqual(r.p.irqs[13], 1)
            self.assertIsNone(r._parallel)

    def test_replacement_and_lifetime(self):
        for parallel in (False, True):
            r = rig()
            with cores(r, parallel):
                stale = r._parallel
                r._parallel(18000)
                old = r.p
                r.p = chip(True)
                r._parallel(9000)
                self.assertEqual((r.m.now, r.p.now, old.now), (27000, 9000, 18000))
                r.p = r.m
                with self.assertRaises(ValueError):
                    r._parallel(18000)
            with self.assertRaises(RuntimeError):
                stale(18000)

    def test_hook_error_and_shutdown(self):
        def bad(*args):
            raise LookupError("guest hook")

        for parallel in (False, True):
            r = rig()
            r.p.u.hook_add(UC_HOOK_CODE, bad, begin=BASE + 4096, end=BASE + 4096)
            with self.assertRaisesRegex(LookupError, "guest hook"), cores(r, parallel):
                r._parallel(18000)
            self.assertIsNone(r._parallel)


if __name__ == "__main__":
    unittest.main()
