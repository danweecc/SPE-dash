import csv, unittest
from pathlib import Path
from antenna_detector import ratio, stimulus, family, gains
from flash import catalog
from calibration import profiles


def read(stem):
    with Path(__file__).with_name(stem + ".csv").open() as f:
        return list(csv.DictReader(f))


class Tests(unittest.TestCase):
    def test_transfer(self):
        rows = read("detector-29")
        self.assertEqual(len(rows), 118)
        self.assertEqual(set(int(x["id"]) for x in rows), set(range(29)))
        for row in rows:
            model = family(catalog()[int(row["id"])]["images"][0]["sha"])
            series = 1 if row["identity"] == "61" else 2
            op = int(row["operate"])
            self.assertEqual(
                ratio(model, series, 0, 155, 43, 111), int(row["tagged_tune"])
            )
            for swr in (1, 2, 3, 4, 6):
                f, r = stimulus(model, series, op, 158, (swr - 1) / (swr + 1), 158)
                self.assertEqual(
                    ratio(model, series, op, f, r, 158), int(row[f"swr{swr}"])
                )
                self.assertTrue(
                    all(
                        0 <= x <= 1023
                        for x in stimulus(model, series, op, 1023, 1, 1023)
                    )
                )

    def test_calibration(self):
        rows = read("selector-29")
        self.assertEqual(len(rows), 53)
        for row in rows:
            info = profiles()[catalog()[int(row["id"])]["images"][0]["sha"]]
            default = next(
                x["fallback"] for x in info["t"]["rows"] if x["field"] == "P1 MAX"
            )
            self.assertEqual(default, int(row["max_at_2s"]))

    def test_serial(self):
        rows = read("cat-cable-29")
        self.assertEqual(len(rows), 68)
        for row in rows:
            self.assertEqual(row["khz"], "14050")
            self.assertIn(
                "0x140036e2" if row["input"] == "1" else "0x180036e2", row["reports"]
            )
            if row["choice"]:
                passive = "STANDARD" not in row["choice"]
                self.assertEqual(bool(int(row["spi"], 16) & 32768), passive)
                self.assertEqual(bool(row["polls"]), not passive)

    def test_startup(self):
        rows = read("startup-migration")
        self.assertEqual(len(rows), 16)
        for row in rows:
            standard = not row["older"].endswith("pk4")
            self.assertEqual(
                row["old_after_new"], "Wrong Firmware" if standard else "Standby"
            )
            self.assertEqual(int(row["changed_bytes"]), int(standard))
        self.assertEqual(len(read("package-map-29")), 29)
        self.assertTrue(all(r["unassigned"] == "0" for r in read("package-map-29")))

    def test_atu(self):
        self.assertEqual(
            [int(r["exit_state"]) for r in read("detector-loads")],
            [9, 9, 9, 12, 9, 9, 12, 12, 12],
        )
        self.assertEqual(
            sorted(int(r["transitions"]) for r in read("search-29")), [321] + [625] * 28
        )
