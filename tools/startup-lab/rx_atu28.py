"""Exercise receive routing during a bounded synthetic TUNE and restart."""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from lab import Rig
from rx28 import fixture, jobs
from service import spans


def run(job):
    i, n, a, b = job
    r = fixture(job, True)
    m = r.m

    def mask():
        return m.i2c.decode()["ant_mask"]

    start = mask()
    m.changes.clear()
    r.press(4)
    r.advance(r.time + 400)
    after = mask()
    diff = [[k, v, w] for _, k, v, w in m.changes if v != w]
    ee = bytes(m.ee)
    m.changes.clear()
    q = r.plant = SimpleNamespace(khz=7140, forward=True, drive=True)
    q.update = lambda rig: rig.board.inject(q)
    r.board.counter = True
    r.press(9)
    r.advance(r.time + 500)
    armed = mask()
    m.adc[:4] = [122, 41, 122, 37]
    r.setptt(1)
    lc = set()
    routes = []
    stop = r.time + 1450
    while r.time < stop:
        r.step()
        d = m.i2c.decode()
        lc.add((d["L"], d["C"], d["C_IN"], d["C_OUT"]))
        if not routes or routes[-1] != mask():
            routes.append(mask())
    lcd = "|".join(x.strip(" ~") for x in m.screen())
    r.setptt(0)
    q.forward = q.drive = False
    m.adc[:4] = [0] * 4
    r.advance(r.time + 600)
    end = mask()
    writes = spans([int(x[1], 16) for x in m.changes])
    reboot = Rig((a, b), ee)
    reboot.advance(2200)
    restored = reboot.m.i2c.decode()["ant_mask"]
    print(i, start, after, armed, routes, len(lc), end, restored, writes, flush=True)
    return {
        "id": i,
        "file": n,
        "start": start,
        "ant": after,
        "changed": diff,
        "armed": armed,
        "ptt": routes,
        "lc": len(lc),
        "lcd": lcd,
        "release": end,
        "writes": writes,
        "reboot": restored,
    }


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(run, list(jobs())[::-1]))
    Path("rx-atu-28.jsonl").write_text(
        "".join(json.dumps(x) + "\n" for x in reversed(rows))
    )
