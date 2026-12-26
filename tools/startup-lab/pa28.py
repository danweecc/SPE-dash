"""Replay all catalogued PA and calibration fixtures against private packages."""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cal_live
import calibration
import guard_supply
from flash import digest
from rx28 import jobs


def test(job):
    i, n, a, b = job
    t = calibration.profiles()[digest(a)]["t"]
    result = guard_supply.run((n, a, b))
    tx = [
        (s["level"], s["cmd"], s["target"], s["tx"], s["operate"], s["vi"], s["amps"])
        for s in result["rows"]
        if s["tag"] == "tx"
    ]
    print(i, tx, flush=True)
    live = cal_live.run((a, b, t))
    print(i, live["unexpected"], flush=True)
    return {
        "id": i,
        "file": n,
        "tx": tx,
        "unexpected": live["unexpected"],
        "fields": len(live["loaded"]),
    }


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(test, list(jobs())[::-1]))
    Path("pa-28.jsonl").write_text(
        "".join(json.dumps(x) + "\n" for x in reversed(rows))
    )
