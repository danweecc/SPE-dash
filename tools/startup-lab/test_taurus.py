"""Firmware-free checks for the published Taurus records and calibration maps."""

import csv
from pathlib import Path
import unittest
from flash import catalog
from calibration import profiles


def rows(stem):
    with Path(__file__).with_name("taurus-" + stem + ".csv").open() as f:
        return list(csv.DictReader(f))


class Taurus(unittest.TestCase):
    def test_paths(self):
        for stem in ("14050", "14050.paths"):
            data = rows(stem)
            self.assertEqual(len(data), 8 if stem == "14050" else 4394)
            may, june = (
                [
                    dict(r, package="")
                    for r in data
                    if r["package"] == catalog()[i]["name"]
                ]
                for i in (28, 6)
            )
            self.assertEqual(len(may) * 2, len(data))
            self.assertEqual(may, june)
        self.assertEqual((may[-1]["rounds"], may[-1]["state"]), ("8", "9"))

    def test_guards(self):
        self.assertEqual(len(rows("boundary")), 15)
        for r in rows("boundary"):
            if r["series"] == "0":
                self.assertIn("Wrong Firmware", r["boot"])
            else:
                limit = 350 if r["package"].startswith("02") else 500
                self.assertEqual(
                    int(r["state"]), 12 if int(r["antenna_x100"]) >= limit else 0
                )
        self.assertEqual(
            [int(r["exit_state"]) for r in rows("loads")], [9, 9, 9, 12, 9, 9, 12, 9, 9]
        )

    def test_serial(self):
        for i in (28, 6):
            data = {
                r["test"]: r
                for r in rows("serial")
                if r["package"] == catalog()[i]["name"]
            }
            self.assertEqual(len(data), 18)
            self.assertTrue(all(r["writes"] == "0" for r in data.values()))
            self.assertEqual(
                [
                    int(data[k]["length"])
                    for k in ("bad sum", "wrong channel", "remote ASCII", "FA", "IF")
                ],
                [0, 0, 0, 14, 38],
            )
            self.assertEqual(data["announce"]["ram"], "2a 01 a8 c0")
            self.assertEqual(data["reopen"]["indicator"], "IP ADDR: 192.168.1.42")
            self.assertEqual(data["0x12ee"]["length"], "6" if i == 28 else "10")

    def test_fallbacks(self):
        records = rows("fallbacks")
        self.assertEqual(
            sum(r["may_default"] != r["june_default"] for r in records), 58
        )
        for i, label in ((28, "may"), (6, "june")):
            spec = catalog()[i]
            self.assertEqual(spec["fixture_identity"], 61)
            fields = profiles()[spec["images"][0]["sha"]]["t"]["rows"]
            for a, b in zip(records, fields, strict=True):
                self.assertEqual(
                    (
                        a["field"],
                        a["eeprom"],
                        int(a[label + "_default"]),
                        a[label + "_ram"],
                    ),
                    (b["field"], hex(b["ee"]), b["fallback"], hex(b["ram"])),
                )
