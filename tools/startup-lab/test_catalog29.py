"""Replay the checked-in observations without proprietary package files."""

import csv, unittest
from eeprom_report import ROOT, decode, cat


def rows(name):
    with (ROOT / name).open() as f:
        return list(csv.DictReader(f))


class CatalogTests(unittest.TestCase):
    def test_saves(self):
        seen = set()
        for x in rows("cat-saves.csv"):
            e = bytearray([255]) * 262144
            i, side = int(x["id"]), int(x["input"])
            p = 0x8029 + (side - 1) * 27
            e[p : p + 27] = bytes.fromhex(x["block"])
            for pair in x["extra"].split():
                a, v = pair.split("=")
                e[int(a, 16)] = int(v, 16)
            y = cat(i, e, side)
            for k in ("radio", "model", "option", "civ", "rate"):
                self.assertEqual(
                    x[k], str(y.get("baud" if k == "rate" else k) or ""), (x, y)
                )
            seen.add((i, side))
        self.assertEqual(len(seen), 62)

    def test_addresses(self):
        for x in rows("cat-addresses.csv"):
            e = bytearray(262144)
            e[int(x["offset"], 16)] = int(x["value"], 16)
            self.assertEqual(cat(int(x["id"]), e, int(x["input"]))["civ"], x["display"])

    def test_layout(self):
        for i in range(31):
            d = decode(i, bytes([255]) * 262144)
            slots = d["atu"]
            self.assertEqual(len(slots), 12 * {24: 134, 25: 171}.get(i, 154))
            self.assertEqual(len({x["offset"] for x in slots}), len(slots))
            self.assertTrue(all(x["record"] == "erased" for x in slots))
            for item in d["cat"]:
                self.assertTrue(item["warnings"])

    def test_evidence(self):
        self.assertEqual(len(rows("durable-results.csv")), 49)
        self.assertEqual(len(rows("primer.csv")), 32)
        for x in rows("primer.csv"):
            self.assertIn("NOW LOAD THE FIRMWARE", x["at2500"])
            self.assertEqual(x["writes"], "0" if x["fixture"] == "initialized" else "4")
        for x in rows("bias-cycles.csv"):
            self.assertEqual(x["observed"], x["khz"])
