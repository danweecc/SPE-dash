"""Firmware-free summary and consistency checks."""

from pathlib import Path
from collections import Counter
import csv, unittest
from hardware_cycles import write

ROOT = Path(__file__).resolve().parent


def read(which):
    with (ROOT / f"migration-{which}.csv").open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def paths():
    groups = {}
    for x in read("29"):
        key = tuple(x[k] for k in ("model", "series", "older", "newer"))
        groups.setdefault(key, []).append(x)
    return groups


def summary():
    for key, t in paths().items():
        a, b, c, d = t
        both = a["status"] == b["status"] == "Standby"
        yield dict(
            zip(("model", "series", "older", "newer"), key),
            cycle="".join(x["status"][0] for x in t),
            cat_both=(
                "Kenwood"
                if b["cat1"] == "14050" and b["cat2"] == "7100"
                else "YAESU"
                if all("YAESU" in b[k] for k in ("panel", "second"))
                else "review"
            )
            if both
            else "unpaired",
            upgrade_panel=b["panel"],
            calibration_difference=" | ".join(
                sorted(
                    {
                        v.split("=")[0].rstrip(" 0123456789")
                        for v in b["different"].split("|")
                    }
                )
            ),
            atu_records_changed=max(int(x["atu_lost"]) for x in t),
            upgrade_changes=b["changes"],
            reupgrade_same=b["sha"] == d["sha"],
        )


class TestMigration(unittest.TestCase):
    def test_paths(self):
        groups = paths()
        self.assertEqual(len(groups), 427)
        self.assertEqual({int(x["build"]) for x in read("29")}, set(range(29)))
        for key, t in groups.items():
            self.assertEqual(
                [x["leg"] for x in t], ["initial", "upgrade", "downgrade", "reupgrade"]
            )
            for field in [
                "sha",
                "panel",
                "second",
                "route",
                "cat1",
                "cat2",
                "atu_reads",
                "different",
                "status",
            ]:
                self.assertEqual(t[1][field], t[3][field], (key, field))
            for x in t:
                self.assertEqual(x["atu_lost"], "0")
                self.assertTrue(
                    all(
                        int(z.split(":")[0], 16) in (156, 190, 191, 199, 200)
                        for z in x["changes"].split()
                    )
                )
                self.assertFalse(
                    any(int(z.split(":")[0], 16) >= 32768 for z in x["events"].split())
                )
            self.assertFalse(t[2]["changes"] or t[3]["changes"])

    def test_cat(self):
        cases = [x for x in summary() if x["older"] != x["newer"]]
        self.assertEqual(
            Counter(x["cat_both"] for x in cases),
            {"unpaired": 70, "YAESU": 104, "Kenwood": 170},
        )
        for x in read("29"):
            if x["cat1"] == "0":
                self.assertIn("YAESU", x["panel"])
                self.assertIn("YAESU", x["second"])
                self.assertEqual(x["cat2"], "0")

    def test_ant(self):
        r = read("ant2")
        self.assertEqual(len(r), 72)
        for x in r:
            self.assertEqual(x["upgrade_sha"], x["reupgrade_sha"])
            if x["older"] == "17_05_11_A.pk1":
                self.assertIn("1b", x["upgrade_panel"])
                self.assertIn("0x108db", x["downgrade_atu_reads"])
                self.assertFalse(x["upgrade_atu_reads"])

    def test_flags(self):
        self.assertEqual(sum("80df" in x["changes"] for x in read("init")), 80)
        self.assertEqual(sum("80a1:fd>ff" in x["changes"] for x in read("init")), 59)
        self.assertEqual(
            sum(x["khz1"] == "14050" and x["khz2"] == "7100" for x in read("series")),
            74,
        )

    def test_shutdown(self):
        rows = read("off")
        self.assertEqual(len(rows), 288)
        for x in rows:
            self.assertEqual(x["status"] == "Standby", x["down"] == "1")
            self.assertEqual(x["down"] == "1", int(x["writes"]) > 0)
            self.assertTrue(
                all(int(z.split(":")[0], 16) < 65536 for z in x["off"].split())
            )
        for b, d in zip(rows[1::4], rows[3::4]):
            self.assertEqual(b["sha"], d["sha"])

    def test_recovery(self):
        self.assertEqual(len(read("handoff")), 29)
        r = read("recovery")
        self.assertEqual(sum(int(x["cuts"]) for x in r), 5852)
        self.assertEqual(sum(int(x["clear_incomplete"]) for x in r), 4482)
        for x in r:
            self.assertEqual(x["cuts"], x["retry"])
            self.assertEqual(x["cuts"], x["restore"])


if __name__ == "__main__":
    write(ROOT / "migration-summary.csv", list(summary()))
    unittest.main()
