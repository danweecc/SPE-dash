"""Firmware-free consistency checks for all application cycles."""

import unittest
from collections import Counter
from itertools import combinations_with_replacement
from hardware_cycles import FAMILIES
from hardware_view import read, build
from flash import catalog
from pathlib import Path


def path(r):
    return "".join(r[k][0] for k in ("initial", "upgrade", "downgrade", "reupgrade"))


class TestCycles(unittest.TestCase):
    def test_coverage(self):
        direct = read("matrix")
        self.assertEqual(len(direct), 155)
        self.assertEqual(
            Counter(r["status"] for r in direct), {"Standby": 105, "Wrong Firmware": 50}
        )
        self.assertEqual({r["file"] for r in direct}, {s["name"] for s in catalog()})
        for r in direct:
            self.assertGreater(int(r["spi"]), 0)
            if r["status"] == "Standby":
                self.assertIn("SYSTEM INFO", r["info"])
                if r["ram_series"] and r["series"] != "single":
                    self.assertEqual(r["series"], r["ram_series"])

    def test_pairs(self):
        records = read("cycles")
        expected = [
            (
                model,
                str(i + 1) if model != "1K Taurus" else "single",
                catalog()[a]["name"],
                catalog()[b]["name"],
            )
            for model, (ids, formats) in FAMILIES.items()
            for a, b in combinations_with_replacement(ids, 2)
            for i in range(len(formats[0]))
        ]
        self.assertCountEqual(
            [(r["model"], r["series"], r["older"], r["newer"]) for r in records],
            expected,
        )
        self.assertEqual(
            Counter(path(r) for r in records if r["kind"] == "pair"),
            dict(SSSS=194, SSWS=110, WSWS=64, WWWW=16, SWSW=5),
        )
        for r in records:
            self.assertEqual(r["upgrade_sha256"], r["reupgrade_sha256"])
            self.assertEqual(r["newer_lcd_equal"], "True")
            self.assertEqual(r["upgrade_series"], r["reupgrade_series"])
            if path(r) == "SSWS":
                self.assertEqual(r["upgrade_identity"], "True")

    def test_repeat(self):
        rows = read("confirm")
        self.assertEqual(len(rows), 24)
        for r in rows:
            (match,) = [
                s
                for s in read("cycles")
                if all(r[k] == s[k] for k in ("model", "series", "older", "newer"))
            ]
            self.assertEqual(path(r), path(match))

    def test_report(self):
        self.assertEqual(
            build(),
            Path(__file__).with_name("hardware-view.html").read_text(encoding="utf8"),
        )
