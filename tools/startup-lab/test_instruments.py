"""Offline tests. The recorded studies require no application files to verify."""

import csv
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

import calibration
import observer
import pa_supply
from flash import MARK, Pair, catalog
from guest import Demo, upload
from scope import NAMES, Capture


class Instruments(unittest.TestCase):
    def test_transfer(self):
        pair = Pair()
        for c in pair.chips:
            c.mark()
            c.pf[9000] = 0x14
        with self.assertRaisesRegex(ValueError, "payload readback"):
            upload(pair, True)
        demo = Demo(pair)
        for c in pair.chips:
            self.assertEqual(c.pf[9000], 0x14)
            self.assertEqual(c.pf[MARK : MARK + 4], b"\xff" * 4)
        for k, linked in enumerate([True, True, False, False, True], 1):
            self.assertEqual(demo.tick(linked), [int(linked)] * 2)
            for i, b in enumerate(demo.boards):
                self.assertEqual(b.c.get(0x100), k)
                self.assertEqual(b.c.get(0x104), ((2 - i) << 16 | k) if linked else 0)
            self.assertEqual(
                bytes(demo.boards[0].lcd[3200:3212]),
                b"PIC32 LINK " + (b"+" if linked else b"-"),
            )

    def test_trigger(self):
        c = Capture()
        c.arm("PTT", 1)
        m = NS(i2c=NS(word=lambda a: 0), lines={}, adc=[6] * 16)
        r = NS(
            m=m, p=m, ptt=0, link=True, board=NS(vout=33, amps=2), trace=[], n=0, time=0
        )
        c.sample(r)
        r.ptt = r.n = 1
        r.trace.append((1, 0.5, 0x80000000, 4, 0, 0, 0, 0, True, True))
        for j in range(1, 8):
            r.time = j / 2
            c.sample(r)
        self.assertTrue(c.hold)
        self.assertEqual((c.trigger, c.rows[-1][0]), (0.5, 1.5))
        self.assertEqual(c.rows[1][14:17], (1, 0x80000000, 4))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "samples.csv"
            c.export(path)
            with path.open() as f:
                data = list(csv.reader(f))
            self.assertEqual(data[0], NAMES)
            self.assertEqual(len(data), 5)
            self.assertTrue(all(len(d) == len(NAMES) for d in data))
        c.arm()
        c.sample(r)
        self.assertEqual(c.rows[-1][0], 3.5)

    def test_maps(self):
        for build in catalog():
            sha = build["images"][0]["sha"]
            self.assertIn(build["name"], calibration.profiles()[sha]["names"])
            self.assertIn(build["name"], pa_supply.profiles()[sha]["files"])
            p = observer.profile(sha)
            mid, low, trip, clear = p["limits"]
            self.assertTrue(clear < mid < low < trip)
            if build["id"] >= 25:
                self.assertEqual(
                    p["limits"],
                    (75, 76, 77, 72) if build["id"] == 25 else (75, 77, 79, 70),
                )


if __name__ == "__main__":
    unittest.main()
