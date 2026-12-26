"""Compare the simulation-only C guest with unmodified dual-PIC32 trials."""

import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from run import SIM, Bench, build

# isort: split

from detector import PROFILES, Detector
from plant import gamma, network, swr
from sweep import Sweep


def guest(args):
    model, f, z, profile, seed, loss, full, *near = args
    b = Bench(model)
    b.scope = None
    b.freq(f)
    b.m.c.put(SIM + 28, 2)
    b.m.c.put(SIM + 92, int(full))
    b.m.c.put(SIM + 96, int(bool(near and near[0])))
    b.setptt(True)
    detector = Detector(seed, *PROFILES[profile])
    last = None
    start = None
    moves = 0
    seen = z
    for i in range(52000):
        state = b.m.c.get(SIM + 32)
        if state == 2 or b.m.report()["fault"]:
            break
        if state:
            if start is None:
                start = i
            d = b.m.i2c.decode()
            assert d["C_IN"] + d["C_OUT"] == 1
            p = (d["L"], d["C"], d["C_IN"])
            if p != last:
                if last is not None:
                    moves += 1
                last = p
                seen = network(f, z, *p)
            power = 0 if loss and i - start >= 200 else 10
            b.m.adc[0], b.m.adc[1] = detector.sample(power, gamma(seen), 0.5)
        b.advance(18000, True)
        if b.m.c.get(0x118) or b.p.c.get(0x118):
            raise AssertionError("PA permission")
    else:
        raise RuntimeError("tuning timeout")
    assert not b.m.changes and not b.p.changes
    if start is None:
        raise RuntimeError("no start")
    return {
        "board": model,
        "confirmed": b.m.c.get(SIM + 100),
        "guest_ms": (i - start) * 0.5,
        "guest_moves": moves,
        "guest_fault": b.m.report()["fault"],
        "stops": b.m.c.get(SIM + 84),
        "probes": b.m.c.get(SIM + 80),
        "guest_swr": round(swr(seen), 4) if state == 2 else "",
        "guest_L": last[0],
        "guest_C": last[1],
        "guest_side": last[2],
    }


def compare(sweep, stock, out, workers):
    with stock.open() as f:
        rows = list(csv.DictReader(f))

    def key(r):
        f = int(r["kHz"])
        z = sweep.impedance(f)
        if (round(z.real, 4), round(z.imag, 4)) != (float(r["R"]), float(r["X"])):
            raise ValueError("load mismatch")
        model = {".pk1": "2k", ".pk5": "1k-taurus"}.get(
            Path(r["build"]).suffix, "small"
        )
        return model, f, z, r["profile"], int(r["seed"]), False, False

    tasks = list(dict.fromkeys(map(key, rows)))
    tasks += [(*t[:-1], True) for t in tasks]
    with ProcessPoolExecutor(workers) as pool:
        results = dict(zip(tasks, pool.map(guest, tasks), strict=True))
    with out.open("x", newline="") as f:
        for i, r in enumerate(rows):
            g = results[key(r)]
            row = {
                k: r[k]
                for k in (
                    "build",
                    "kHz",
                    "profile",
                    "seed",
                    "exit_state",
                    "first_ms",
                    "stop_ms",
                    "transitions",
                    "final_SWR",
                )
            }
            row.update(g)
            control = results[(*key(r)[:-1], True)]
            for k in ["guest_ms", "guest_swr", "guest_fault", "guest_moves"]:
                row["full_" + k] = control[k]
            row["active_ms"] = (
                float(r["stop_ms"]) - float(r["first_ms"]) if r["first_ms"] else ""
            )
            if not i:
                w = csv.DictWriter(f, fieldnames=list(row))
                w.writeheader()
            w.writerow(row)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sweep", type=Path)
    p.add_argument("stock", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--workers", type=int, default=5)
    a = p.parse_args()
    build()
    compare(Sweep(a.sweep), a.stock, a.out, a.workers)
