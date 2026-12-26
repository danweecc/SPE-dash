"""Startup and remote LCD regression with private inputs. Keep original ID ordering."""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from flash import Pair, catalog, digest, halves, parse, require
from startup import run_readback


def run(job):
    spec, data = job
    require(digest(data) == spec["sha256"], "package mismatch")
    pair = Pair()
    images = pair.install(data)
    assert images == halves(parse(data))
    assert [digest(x) for x in images] == [x["sha"] for x in spec["images"]]
    i = spec["id"]
    ee = bytearray([255]) * 262144
    if i == 6:
        ee[156] = 61
    elif i in (8, 2):
        ee[156] = 46
    elif i in (3, 20, 21, 22, 23):
        ee[156] = 25
    elif i == 25:
        ee[156] = spec["fixture_identity"]
    d, _ = run_readback(pair, images, bytes(ee), str(i), spec["name"])
    print(i, d["LCD"], d["SET"], d["wrong"], d["fault"], flush=True)
    return d


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    from emulator import builds, firmware

    extras = {p.name: p.read_bytes() for p in map(Path, sys.argv[2:])}
    jobs = [
        (s, firmware(builds[s["id"]]) if s["id"] < 25 else extras[s["name"]])
        for s in catalog()[:28]
    ]
    with ProcessPoolExecutor(5) as pool:
        rows = list(pool.map(run, jobs))
    with open("startup-28.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    assert len(rows) == 28
    for r in rows:
        assert (
            r["LCD"]
            and r["main_irq"]
            and r["peer_irq"]
            and r["main_active"]
            and r["peer_active"]
            and not r["fault"]
        ), r
        assert r["SET"] and not r["wrong"], r
