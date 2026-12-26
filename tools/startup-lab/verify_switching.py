"""Derive edges from masked latches, excluding writes to unrelated bits."""

import json, csv
from pathlib import Path
from collections import Counter


def read(name):
    rows = [json.loads(line) for line in Path(name + ".jsonl").read_text().splitlines()]
    assert all("error" not in x for x in rows)
    return sorted(rows, key=lambda x: (x["i"], x["case"]))


def edges(x, kind, bit):
    prev = 0
    t = x["stages"][2][1]
    for e in x["events"]:
        if e[1] != kind:
            continue
        value = e[2] >> bit & 1
        if value != prev:
            yield e[0] - t, value, e[3]
            prev = value


def fmt(seq):
    return " ".join(f"{t:g}={value}@{site}" for t, value, site in seq)


def summarize():
    trials = read("guard25")
    assert len(set((x["i"], x["case"]) for x in trials)) == 125 == len(trials)
    assert all(x["anchor"] for x in trials)
    late = []
    with open("switching.csv", "w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "index",
                "file",
                "case",
                "stimulus start ms",
                "RF1 from step",
                "RG14 from boot relative to step",
                "RA7 from step",
                "RF1 falling after release ms",
                "LCD at release",
                "LCD at end",
            ]
        )
        for x in trials:
            rf = [e for e in edges(x, "MF", 1) if e[0] >= 0]
            falls = [t for t, val, _ in rf if not val and t >= 1800]
            if falls:
                late.append((x["i"], x["case"], falls))
            w.writerow(
                [
                    x["i"],
                    x["n"],
                    x["case"],
                    x["anchor"][0] + 8 if x["case"] != "normal" else "",
                    fmt(rf),
                    fmt(edges(x, "MG", 14)),
                    fmt(e for e in edges(x, "MA", 7) if e[0] >= 0),
                    " ".join(map(str, falls)),
                    x["stages"][2][-1],
                    x["stages"][-1][-1],
                ]
            )
    print("RF1 reassertions with PTT released", late)
    print(
        "warning screens",
        Counter(x["case"] for x in trials if "WARNING" in x["stages"][2][-1]),
    )
    assert {(i, case) for i, case, _ in late} == {
        (i, case) for i in [0, 15] for case in ["SWR trip", "Drive trip", "heat"]
    }
    for x in trials:
        assert not list(edges(x, "PG", 14))
        if x["i"] in [0, 15] and x["case"] not in ("normal", "link"):
            after = [e for e in edges(x, "MF", 1) if e[0] >= 1800]
            assert [e[1] for e in after] == [0, 1] and after[1][0] - after[0][0] == 8.5
    rows = read("queue25")
    assert len(rows) == 8
    for x in rows:
        t = x["stages"][2][1]
        times = [e[0] - t for e in x["events"] if e[1] == "hook" and e[2] == "0x106a0"]
        assert times[0] == (198.5 if x["case"] == 1050 else 125.5)
    for x in read("dispatch25"):
        t = x["stages"][2][1]
        ticks = [e for e in x["events"] if e[1] == "tick"]
        mask, gate = [next(e[0] - t for e in ticks if e[k]) for k in [6, 7]]
        assert mask == 126 and gate == (199 if x["case"] == 1050 else 126)
    print("PASS 125 paired trials, 8 dispatch timings and two RAM traces")


if __name__ == "__main__":
    summarize()
