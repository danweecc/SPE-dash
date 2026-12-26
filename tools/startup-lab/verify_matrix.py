"""Consistency checks on packaged evidence. No firmware needed."""

import csv, json
from pathlib import Path


def rows(name):
    with open(name + ".csv", newline="") as f:
        return list(csv.DictReader(f))


p = rows("placement")
assert len(p) == 25 and len(set(x["sha256"] for x in p)) == 24
assert all(x["main_sentinel"] == x["peer_sentinel"] == "True" for x in p)
r = rows("startup")
assert len(r) == 34 and all(
    x["LCD"] == "True" and not x["fault"] and int(x["spi"]) > 0 for x in r
)
assert all(
    len(json.loads(Path("run-" + x["case"] + ".json").read_text())) == 4 for x in r
)
assert [x["profile"] for x in r[:25]] == [x["file"] for x in p]
assert sum(x["SET"] == "True" for x in r[:25]) == 13
assert sum(x["wrong"] == "True" for x in r[:25]) == 12
c = rows("interruptions")
assert len(c) == 84 and c[-1]["main_correct"] == c[-1]["peer_correct"] == "True"
assert (
    sum(
        x["main_marker_ff"] == x["peer_marker_ff"] == "True"
        and "False" in [x["main_correct"], x["peer_correct"]]
        for x in c
    )
    == 67
)
a = rows("characterization")
assert len(a) == 250 and all(x["state"] == "9" for x in a)
assert len(json.loads(Path("faults.json").read_text())) == 30
assert [x["peer"] for x in rows("peer-probes") if x["cat_message"] == "True"] == [
    "7",
    "6",
]
print("PASS: placement, startup, interruption, faults, peers and tuning evidence")
