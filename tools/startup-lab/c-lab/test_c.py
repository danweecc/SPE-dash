"""Exercise compiled applications using the same electrical interfaces as the CLI."""

import unittest

import sys
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parent.parent))

from scope import NAMES

from run import MODELS, SIM, Bench, Core, Pair, build, install, readback


def setUpModule():
    build()
    build(watch=True)


class Tests(unittest.TestCase):
    def ready(self, model="small"):
        b = Bench(model)
        self.assertEqual(b.run(80), ("READY", "READY"))
        b.enable(True)
        b.setptt(True)
        self.assertEqual(b.run(5), ("TX", "TX"))
        return b

    def test_remote(self):
        b = Bench("small")
        b.run(80)

        def request(cmd):
            start = len(b.m.tx[1])
            b.send(bytes([85, 85, 85, 1, cmd, cmd]))
            b.run(20)
            return bytes(b.m.tx[1][start:])

        data = request(0x90)
        self.assertEqual(len(data), 76)
        self.assertEqual(sum(data[4:71]), int.from_bytes(data[71:73], "little"))
        self.assertEqual(data[20], 49)
        lcd = request(0x80)
        self.assertEqual(len(lcd), 371)
        self.assertEqual(sum(lcd[7:-2]) & 65535, int.from_bytes(lcd[-2:], "little"))
        self.assertEqual(request(4), bytes([170, 170, 170, 1, 4, 4]))
        b.run(80)
        self.assertEqual(request(0x90)[20], 50)
        self.assertEqual(request(0x81), bytes([170, 170, 170, 1, 129, 129]))

    def test_boot(self):
        for model in MODELS:
            b = Bench(model)
            self.assertEqual(b.run(4), ("WAIT_POWER", "WAIT_POWER"))
            self.assertFalse(b.p.c.get(SIM + 24))
            b.run(76)
            for c in b.boards:
                self.assertEqual(c.irqs[0], 160)
                self.assertEqual(c.report()["ms"], 80)
                self.assertEqual(c.report()["permit"], 0)
                self.assertEqual(c.tx[0][-1], 10)
            self.assertEqual(b.m.screen()[1].strip(), "READY")
            self.assertEqual(b.m.eeops["r"], 3)
            self.assertEqual(b.m.eeops["w"], 0)
            b.setptt(True)
            self.assertEqual(b.run(10), ("READY", "READY"))

    def test_cut(self):
        for i in range(2):
            pair = Pair()
            images = [readback(1), readback(2)]
            with self.assertRaisesRegex(ValueError, "payload readback"):
                install(pair, images, (i, 8192))
            self.assertEqual(install(pair, images), images)

    def test_latched_fault(self):
        for model in MODELS:
            for fault in (
                "link",
                "power",
                "hot",
                "protect",
                "invalid",
                "absent",
                "bad_c",
            ):
                with self.subTest(model=model, fault=fault):
                    b = self.ready(model)
                    before = b.m.i2c.decode()
                    if fault == "link":
                        b.link = False
                    if fault == "power":
                        b.power(False)
                    if fault == "hot":
                        b.p.adc[0] = 245
                    if fault == "protect":
                        b.m.port[0] &= ~0x8000
                    if fault == "invalid":
                        b.freq(0)
                    if fault in ("absent", "bad_c"):
                        if fault == "absent":
                            b.m.ee_absent = True
                        else:
                            b.m.ee[0x10400 + 77 * 3 + 1] = 255
                        b.freq(14200)
                    self.assertEqual(b.run(3), ("FAULT", "FAULT"))
                    self.assertEqual(before, b.m.i2c.decode())
                    b.link = True
                    b.power(True)
                    b.p.adc[0] = 75
                    self.assertEqual(b.run(10), ("FAULT", "FAULT"))
                    self.assertFalse(b.p.c.get(SIM + 24))
                    for c in b.boards:
                        self.assertFalse(c.report()["permit"])

    def test_no_power(self):
        b = Bench()
        b.power(False)
        self.assertEqual(b.run(60), ("FAULT", "FAULT"))
        self.assertFalse(b.m.eeops["r"])

    def test_scalar_admission_and_scratch(self):
        for reject in (False, True):
            b = Bench()
            b.scope = None
            b.m.c.put(SIM + 28, 1)
            b.freq(14050)
            b.setptt(True)
            b.m.adc[0], b.m.adc[1] = 158, 0
            b.m.adc[2], b.m.adc[3] = 158, 90 if reject else 0
            b.m.ee[0x300:0x303] = bytes([0, 0, 0])
            b.run(100 if reject else 900)
            self.assertEqual(bool(b.m.report()["fault"]), reject)
            self.assertEqual(b.m.c.get(SIM + 32), 1 if reject else 2)
            self.assertFalse(b.m.changes)

    def test_scalar_stops(self):
        self.check_stops(1)

    def test_watch_faults(self):
        for kind, expected in (("enable", 16), ("thermal", 4), ("pin", 8)):
            with self.subTest(kind=kind):
                c = Core(readback("1watch"), 0, 0)
                if kind == "enable":
                    c.c.put(SIM + 16, 1)
                elif kind == "thermal":
                    c.adc[5] = 255
                else:
                    c.port[0] &= ~0x4000
                c.step(18000)
                c.c.put(SIM + 16, 0)
                c.adc[5] = 75
                c.port[0] |= 0xC000
                for _ in range(3):
                    c.spi.append(7 << 26)
                    c.step(18000)
                self.assertEqual(c.report()["fault"], expected)
                self.assertEqual(c.report()["permit"], 0)
                self.assertFalse(c.changes)

    def test_plateau_stops(self):
        self.check_stops(2)

    def check_stops(self, mode):
        for event in ("signal", "ptt", "frequency", "spi", "drive", "hot"):
            with self.subTest(event=event):
                b = Bench()
                b.scope = None
                b.m.c.put(SIM + 28, mode)
                b.freq(14050)
                b.setptt(True)
                b.m.adc[0], b.m.adc[1] = 158, 50
                b.m.adc[2], b.m.adc[3] = 158, 45
                b.run(100)
                self.assertEqual(b.m.c.get(SIM + 32), 1)
                if event == "signal":
                    b.m.adc[0] = 0
                elif event == "ptt":
                    b.setptt(False)
                elif event == "frequency":
                    b.freq(14051)
                elif event == "spi":
                    b.link = False
                elif event == "drive":
                    b.enable(True)
                else:
                    b.p.adc[0] = 255
                b.run(25)
                self.assertTrue(b.m.report()["fault"])
                self.assertFalse(b.m.changes)
                for core in b.boards:
                    self.assertFalse(core.report()["permit"])

    def test_switching(self):
        for model in MODELS:
            b = self.ready(model)
            for f in [7160, 7140, 14200, 7140]:
                b.freq(f)
                self.assertEqual(b.run(70), ("TX", "TX"))
                self.assertEqual(b.m.report()["band"], 20 if f == 14200 else 40)
                self.assertEqual(
                    b.m.i2c.decode()["L"],
                    77
                    if f == 14200
                    else (80 if model == "1k-taurus" else 60) + int(f == 7160),
                )
            b.setptt(False)
            b.key(4)
            self.assertEqual(b.run(80), ("READY", "READY"))
            self.assertEqual(b.m.i2c.decode()["ant_mask"], 3)
            self.assertEqual(b.m.eeops["w"], 0)
            prev = None
            for row in b.scope.rows:
                x = dict(zip(NAMES, row, strict=True))
                if prev and any(
                    x[k] != prev[k] for k in ("ANT", "M22A", "M21_index", "L", "C")
                ):
                    self.assertEqual(x["RF1"], 1)
                    self.assertEqual(x["RF0"], int(model != "2k"))
                prev = x

    def test_retarget(self):
        for delay in (1, 8, 26, 28, 33, 42):
            b = self.ready()
            b.freq(14200)
            b.run(delay)
            b.freq(7140)
            self.assertEqual(b.run(75), ("TX", "TX"))
            self.assertEqual(b.m.i2c.word(34) & 255, 128)
            self.assertEqual(b.m.i2c.decode()["L"], 60)


if __name__ == "__main__":
    unittest.main()
