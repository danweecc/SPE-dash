"""Verify the recorded switching studies without proprietary packages."""

import csv
from collections import defaultdict
from pathlib import Path


def traces(name, field):
    groups = defaultdict(list)
    with Path(__file__).with_name(name + ".csv").open(encoding="utf8") as f:
        for row in csv.DictReader(f):
            groups[row[field]].append(row)
    return groups


def check():
    race = traces("switch-race", "file")
    assert len(race) == 8
    for rows in race.values():
        assert [r["site"] for r in rows] == [
            "request",
            "guard",
            "arm",
            "load",
            "post3",
            "request",
            "guard",
            "clear",
        ]
        assert rows[4]["count"] == "240" and rows[4]["row"] == "81"
        assert (
            rows[6]["count"] == "186"
            and rows[6]["busy"] == "1"
            and rows[6]["row"] == "80"
        )
        assert rows[7]["request"] == "2" and rows[7]["count"] == "0"
    assert set(race) == {
        r["file"]
        for r in traces("switch-recall", "dwell")["160"]
        if r["stale_after_2000"] == "1"
    }
    routes = traces("relay-routes", "file")
    assert sorted(map(len, routes.values())) == [8, 12]
    for rows in routes.values():
        for row in rows:
            assert int(row["field"]) == [0, 3, 5, 9, 17, 33][int(row["antenna"]) - 1]
    samples = traces("relay-samples", "delay")
    full = traces("relay-full", "mode")
    for delay, expected in [("5", 0), ("35", 21), ("60", 32)]:
        block = [
            r
            for r in samples[delay]
            if r["pc"] == "0xcd34" and 563 <= float(r["ms"]) < 610
        ]
        assert [int(r["count"]) for r in block] == list(range(32, 0, -1))
        assert all(r["cmdC"] == "38" for r in block)
        assert sum(r["actualC"] != r["cmdC"] for r in block) == expected
        states = [r for r in full["auto"] if r["delay"] == delay and r["stage"] == "tx"]
        assert any(r["tuner"] == "9" for r in states)
        print(
            delay,
            "ms:",
            expected,
            "of 32 samples before target C, end SWR",
            states[-1]["swr"],
        )
    for key in "6857":
        rows = [r for r in full["manual"] if r["stage"] == key]
        assert [r["elapsed"] for r in rows] == ["0.5", "36.0", "41.5", "350.0"]
    final = {r["stage"]: r for r in full["recall"]}
    for stage, pair in [("lock", (4, 22)), ("return", (12, 90)), ("rekey", (4, 22))]:
        r = final[stage]
        assert r["slot"] == "60" and (int(r["actualL"]), int(r["actualC"])) == pair
        print(stage, "SWR", r["swr"], "reverse ADC", r["reverse"])
    print("PASS timer, routes, samples, manual keys and stale recall")


if __name__ == "__main__":
    check()
