"""Native path differential tests. Build with python fast_blocks.py first."""

import ctypes as ct
import unittest
from collections import Counter, deque
from types import SimpleNamespace

from continuous import IO, Chip
from fast_blocks import LIB, MappedCPU, Registers, Tracker, attach_io, library
from lab import UC_MEM_READ, UC_MEM_WRITE, Device
from matrix import BASE, CPU


class FastTests(unittest.TestCase):
    @unittest.skipUnless(LIB.is_file(), "build the optional native hook first")
    def test_boundaries(self):
        stopped = []
        stop = ct.CFUNCTYPE(ct.c_int, ct.c_void_p)(
            lambda _: stopped.append("native") or 0
        )
        hook = library().track
        hook.argtypes = [ct.c_void_p, ct.c_uint64, ct.c_uint32, ct.POINTER(Tracker)]
        hook.restype = None
        for active in (False, True):
            for pc, size in ((BASE + 4096, 4), (BASE + 4092, 8), (BASE + 0x1F34, 16)):
                for remaining in (0, 1, 2, 53, 54, 55):
                    stopped.clear()
                    cpu = SimpleNamespace(
                        seen=set(),
                        active=active,
                        wait=0x1F34,
                        budget=remaining,
                        slice_limit=100,
                    )
                    u = SimpleNamespace(emu_stop=lambda: stopped.append("python"))
                    s = Tracker(
                        stop=ct.cast(stop, ct.c_void_p),
                        remaining=remaining,
                        limit=100,
                        wait=0 if active else BASE + cpu.wait,
                    )
                    Chip.block(cpu, u, pc, size, None)
                    hook(None, pc, size, ct.byref(s))
                    self.assertEqual(stopped.count("python"), stopped.count("native"))
                    self.assertEqual(
                        (s.last, s.remaining, set(s.added[: s.used])),
                        (cpu.last, cpu.budget, cpu.seen),
                    )

    def test_mapped_registers(self):
        def stub(impl):
            d = Device.__new__(Device)
            d.c = impl(bytes(4), None)
            d.io_words = getattr(d.c, "words", None)
            d.samples = 0
            d.adcounts = Counter()
            d.peer = d.ee_absent = False
            d.adc = list(range(16))
            d.port = {3: 0x4000, 5: 0x1000}
            d.overrides = {}
            d.recent = deque(maxlen=10)
            return d

        pair = [stub(CPU), stub(MappedCPU)]
        if LIB.is_file():
            native = stub(MappedCPU)
            native.recent = attach_io(native.c.u, native.io)
            native.recent.peer = 1
            native.recent.port_d = native.pins(3)
            native.recent.port_f = native.pins(5)
            pair.append(native)
            hook = library().access_sfr
            hook.argtypes = [
                ct.c_void_p,
                ct.c_int,
                ct.c_uint64,
                ct.c_int,
                ct.c_int64,
                ct.POINTER(Registers),
            ]
            hook.restype = None
        for d in pair:
            d.c.put(IO + 0x9040, 11 << 16)
            for k in (0x5000, 0x81030, 0x81040, 0x81070, 0x81100, 0x5A00):
                d.c.put(IO + k, 0xFFFFFFFF)
        for k in (
            0x5000,
            0x5010,
            0x5200,
            0x860D0,
            0x86150,
            0x7010,
            0x7040,
            0x81038,
            0x81048,
            0x81078,
            0x81108,
            0x5A08,
            0x9000,
            0x9070,
            0x81040,
            0x81030,
            0x860E0,
            0x81034,
            0x81044,
            0x81074,
            0x81104,
            0x5A04,
            0x9004,
            0x9008,
        ):
            op = UC_MEM_READ if k % 16 == 0 else UC_MEM_WRITE
            for v in (0, 1, 2, 0xFF00FFFF):

                def apply(d, op=op, k=k, v=v):
                    if isinstance(d.recent, Registers):
                        hook(d.c.u._uch, op, IO + k, 4, v, ct.byref(d.recent))
                        if d.c.u._hook_exception:
                            raise d.c.u._hook_exception
                    else:
                        d.io(d.c.u, op, IO + k, 4, v, None)
                    return (
                        d.c.get(IO + (k & ~15)),
                        d.c.get(IO + 0x9070),
                        d.adcounts.copy(),
                        d.samples,
                        list(d.recent),
                    )

                expected = apply(pair[0])
                for d in pair[1:]:
                    self.assertEqual(expected, apply(d), hex(k))
        if LIB.is_file():
            self.assertGreater(native.recent.handled, 0)
            self.assertGreater(native.recent.delegated, 0)

    @unittest.skipUnless(LIB.is_file(), "build the optional native hook first")
    def test_native_stream_and_latches(self):
        d = Device.__new__(Device)
        d.c = MappedCPU(bytes(4), None)
        d.io_words = d.c.words
        d.recent = s = attach_io(d.c.u, d.io)
        d.bus, d.lines, d.now = [[], []], {}, 123
        frames = []
        d.i2c = SimpleNamespace(write=lambda t, data: frames.append((t, tuple(data))))
        d.peer, d.count = True, 0
        s.fast = s.mirror = s.missing = 1
        hook = library().access_sfr
        hook.argtypes = [
            ct.c_void_p,
            ct.c_int,
            ct.c_uint64,
            ct.c_int,
            ct.c_int64,
            ct.POINTER(Registers),
        ]
        hook.restype = None

        def access(offset, value=0, op=UC_MEM_WRITE):
            hook(d.c.u._uch, op, IO + offset, 4, value, ct.byref(s))
            if d.c.u._hook_exception:
                raise d.c.u._hook_exception

        for n in range(130):
            access(0x5008, 1)
            access(0x5050, n)
        self.assertEqual(len(frames), 128)
        access(0x5210, op=UC_MEM_READ)
        self.assertEqual(d.c.get(IO + 0x5210) & 0x8000, 0x8000)
        access(0x860D0, 0x12345)
        access(0x86050, 7)
        self.assertEqual(d.c.get(IO + 0x860E0), 0x2345)
        d.c.u.reg_write(s.pc_id, BASE + 48)
        access(0x5A20, 1)
        access(0x5A20, 42)
        d.args, d.cmd, d.writes = [], {}, 0
        pixels = (ct.c_uint8 * 65536)()
        s.lcd = ct.addressof(pixels)
        s.panel = 1
        for args, cmd in [
            ([255, 255], 0x24),
            ([1], 0xC4),
            ([2], 0xC0),
            ([3], 0xC4),
            ([], 0xC0),
        ]:
            access(0x7020, 4)
            for byte in args:
                access(0x7040, byte)
            access(0x7020, 5)
            access(0x7040, cmd)
        self.assertEqual((pixels[65535], pixels[0]), (2, 3))
        access(0x7020, 4)
        for byte in range(65):
            access(0x7040, byte)
        self.assertIsNone(s.lcd)
        self.assertEqual(d.args, list(range(65)))
        self.assertEqual(
            (d.pointer, d.writes, d.cmd), (0, 3, {0x24: 1, 0xC4: 2, 0xC0: 2})
        )
        d.finish_io()
        self.assertEqual(frames, [(123, (n,)) for n in range(130)])
        self.assertEqual(d.lines, {1: 7, 3: 0x2345})
        self.assertEqual((d.origin, d.count, d.pending, d.latch), (48, 2, 42, 42))
        self.assertEqual((s.fast, s.used, s.tx_count, s.dirty), (0, 0, 0, 0))


if __name__ == "__main__":
    unittest.main()
