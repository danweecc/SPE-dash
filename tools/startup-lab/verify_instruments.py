"""Validate recorded all-build results and make a one-row-per-package summary."""

import csv
import json
from pathlib import Path

from flash import catalog
from observer import profile

ROOT = Path(__file__).parent


def data(stem):
    rows = [json.loads(x) for x in (ROOT / f"{stem}-28.jsonl").read_text().splitlines()]
    assert [(x["id"], x["file"]) for x in rows] == [
        (s["id"], s["name"]) for s in catalog()[:28]
    ]
    return rows


def summary():
    for s, pa, local, cat, atu in zip(
        catalog()[:28], data("pa"), data("rx"), data("rx-cat"), data("rx-atu"), strict=True
    ):
        i = s["id"]
        p = profile(s["images"][0]["sha"])
        assert not pa["unexpected"] and pa["fields"] > 20, (i, pa["unexpected"])
        levels = sorted(pa["tx"])
        assert [x[0] for x in levels] == ([0, 1] if i == 25 else [0, 1, 2]), (i, levels)
        for level, cmd, v, tx, op, vi, amps in levels:
            assert (
                tx == op == 1 and amps == 3.5 and min(vi) > 0 and v == p["volts"][level]
            ), (i, level)
        a = local["steps"]
        b = cat["steps"]
        assert [x["key"] for x in a] == ["start", 4, "tx", "rx", 3, 2, 1, 1, 11, 9]
        assert [x["key"] for x in b] == ["start", 4, 11, "14MHz", "7MHz", 9]
        for seq in [a, b]:
            assert seq[1]["changes"] and not any(x["changes"] for x in seq[2:])
            assert seq[1]["mask"] == atu["ant"] and seq[0]["mask"] == atu["start"]

        assert b[2]["mask"] == b[1]["mask"]
        assert atu["release"] == atu["ant"] and atu["reboot"] == 5
        assert not atu["writes"] and atu["lc"] >= 2
        if p["two"]:
            assert atu["changed"] == [["0x8006" if i == 24 else "0x8105", 3, 19]]
            assert atu["ptt"] == ([5, 3] if i in (24, 26) else [3])
        elif i == 11:
            assert atu["changed"] == [["0x8105", 0, 16]]
        else:
            assert not atu["changed"] and atu["ant"] == 0 and atu["start"] == 5

        def band(x):
            return x["lcd"].split("|")[-1].replace(" ", "").split("~")[1]

        assert [band(a[4]), band(a[5]), band(b[3]), band(b[4])] == [
            "30m",
            "40m",
            "20m",
            "40m",
        ], i
        assert [x["lcd"].split("|")[-1][0] for x in a[6:8]] == ["2", "1"]
        yield {
            "id": i,
            "file": s["name"],
            "fields": pa["fields"],
            "selectors": " / ".join(x[1] for x in levels),
            "thermal": "/".join(map(str, p["limits"])),
            "drive": p["drive"],
            "swr": p["swr"],
            "start": a[0]["mask"],
            "ANT": a[1]["mask"],
            "PTT": a[2]["mask"],
            "release": a[3]["mask"],
            "band_up": a[4]["mask"],
            "band_back": a[5]["mask"],
            "input2": a[6]["mask"],
            "input1": a[7]["mask"],
            "power": b[2]["mask"],
            "cat20": b[3]["mask"],
            "cat40": b[4]["mask"],
            "ANT_writes": a[1]["changes"],
            "ANT_changed": len(atu["changed"]),
            "reboot": atu["reboot"],
            "tune_ptt": "/".join(map(str, atu["ptt"])),
            "LC_states": atu["lc"],
            "tune_release": atu["release"],
            "tune_writes": atu["writes"],
        }


if __name__ == "__main__":
    rows = list(summary())
    with (ROOT / "instruments-28.csv").open("w", newline="") as out:
        w = csv.DictWriter(out, rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(
        len(rows), "packages", sum(x["fields"] for x in rows), "calibration comparisons"
    )
