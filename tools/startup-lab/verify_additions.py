"""Offline checks on captured 2K-FA evidence and the 28-build matrix."""

import csv
import json
from pathlib import Path


def evidence(group):
    return json.loads(Path("early2k-" + group + ".json").read_text())


def check():
    with open("startup-28.csv", newline="") as f:
        matrix = list(csv.DictReader(f))
    assert len(matrix) == 28 and len({r["profile"] for r in matrix}) == 28
    for row in matrix:
        assert (
            row["LCD"] == row["SET"] == "True"
            and not row["fault"]
            and row["wrong"] == "False"
        )
        assert all(
            int(row[key])
            for key in ("main_irq", "peer_irq", "main_active", "peer_active")
        )
    rows = evidence("protection")
    assert len(rows) == 2
    for row in rows:
        assert row["threshold"][2:4] == [[3000, 1, 2, 0], [3001, 2, 1, 16]]
        assert row["below"][-1][2] == 2
        assert ("0x20" in row["alarm"]["labels"]) == row["file"].startswith("11_")
    for t in evidence("fixed"):
        one = t["case"] == "fixed1"
        new = t["file"].startswith("11_")
        mask = 0 if one else 3
        trace = t["rows"]
        assert [x["bus"][-1][1] for x in trace] == [
            5,
            mask if new else 5,
            mask,
            mask if new else 5,
            5,
            0,
            5,
            mask if new else 5,
            5,
        ]
        assert all(
            x["addresses"] == ("8100-8115" if x["key"] == "ANT" else "") for x in trace
        )
    r = evidence("restarts")
    for name, trial in r.items():
        marked = name in ("factory", "main", "clear")
        assert trial[-1]["marker"] == (1 if marked else 255)
        assert ("2K-FA *" in trial[-1]["lcd"]) == marked
    assert [x["rx"] for x in r["rx"]] == [5, 3, 5]
    assert r["log"][-2]["writes"] == 172 and r["factory"][-2]["writes"] == 65614
    print(
        "PASS 28 startup profiles, duty timers, alarm masks, RX-only routing and retained EEPROM"
    )


if __name__ == "__main__":
    check()
