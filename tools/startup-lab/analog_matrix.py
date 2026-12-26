"""Compare the two branches of the hypothetical 2K comparator in a virtual rig."""

import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from core_matrix import jobs
from paired_atu import ready


def probe(job):
    saved = ready(job)
    rows = []
    for mode, watts, load in [
        ("operate", 5, 50),
        ("operate", 86, 50),
        ("operate", 5, 200),
        ("operate", 86, 200),
        ("tune", 86, 50),
        ("sense", 86, 50),
    ]:
        r = saved.restore()
        q = r.plant
        q.drive.gain = 0
        q.drive.power = watts
        q.loads.profiles[1].values = [(load - 50) / (load + 50)] * 2
        q.loads.last = None
        b = r.board
        b.analog = True
        b.stuck = (0, 0, 0)  # Isolate the load from tuner recall and relay transitions.
        cputx = r.m.rf

        def flag(k, r=r, cputx=cputx):
            return r.m.c.get(cputx[k]) & 255

        c = b.comparators
        c.sense_passthrough = mode == "sense"
        c.swr_delay_ms = 8
        c.drive_delay_ms = 4
        c.pin_hold_ms = 2
        c.bias_hold_ms = 1
        with r.cores():
            if mode == "operate":
                r.press(13)
                r.advance(r.time + 550)
                r.setptt(1)
            elif cputx["ptt_first"]:
                r.setptt(1)
                r.advance(r.time + 300)
                r.press(9)
            else:
                r.press(9)
                r.advance(r.time + 500)
                r.setptt(1)
            t = r.time
            times = {}
            while r.time < t + (140 if mode == "operate" else 1800):
                r.step()
                if flag("enable") and flag("state") < 9:
                    times.setdefault("search", r.time - t)
                    if c.inhibit:
                        times.setdefault("search_inhibit", r.time - t)
                if c.inhibit:
                    times.setdefault("cut", r.time - t)
                if q.forward:
                    times.setdefault("rf", r.time - t)
                for bit, name in [(14, "drive"), (15, "swr")]:
                    if not r.m.pins(0) & (1 << bit):
                        times.setdefault(name, r.time - t)
            forward = q.forward
            op = flag("op")
            r.setptt(0)
            r.advance(r.time + 150)
            rows.append(
                {
                    "build": job[1],
                    "mode": mode,
                    "end_op": op,
                    "drive_W": watts,
                    "load_ohm": load,
                    **{
                        k + "_ms": times.get(k, "")
                        for k in (
                            "rf",
                            "cut",
                            "drive",
                            "swr",
                            "search",
                            "search_inhibit",
                        )
                    },
                    "final_W": forward,
                    "released": int(not c.inhibit and not c.pins),
                }
            )
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("firmware", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    os.environ["SPE_FAST"] = "native"
    with ProcessPoolExecutor(6) as pool, a.out.open("x", newline="") as out:
        for i, rows in enumerate(pool.map(probe, jobs(a.firmware))):
            if not i:
                w = csv.DictWriter(out, fieldnames=list(rows[0]))
                w.writeheader()
            w.writerows(rows)
            out.flush()
