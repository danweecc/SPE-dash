"""Closed-loop tuning experiments on both virtual PIC32s, without a serial client."""
import argparse
import csv
from pathlib import Path

from checkpoint import Checkpoint
from plant import swr
from rx28 import fixture
from sweep import Sweep
from timeline import apply


def ready(job):
    r = fixture(job, tuner=True)
    apply(r, "load", [[1000, 0, 0], [60000, 0, 0]], 7140, 10)
    return Checkpoint(r)


def run(saved, khz, z, limit=16000, order="auto", power=10, side0="source", loss_after=None, trace=None):
    r = saved.restore()
    q, m = r.plant, r.m
    cfg = m.rf
    if not (z.real > 0 and abs(z) < float("inf") and limit > 0):
        raise ValueError("Expected a finite passive load and positive limit")
    if order not in ("auto", "ptt-first", "tune-first") or side0 not in ("source", "load"):
        raise ValueError("Unknown activation order or capacitor placement")
    q.flip = side0 == "load"
    if order == "auto":
        order = "ptt-first" if cfg["ptt_first"] else "tune-first"
    load = q.loads.profiles[1]
    load.values = [(z-50)/(z+50)] * 2
    q.loads.last = None  # A restored rig may have cached another load at this frequency.
    q.drive.khz, q.drive.power = khz, power
    q.drive.__post_init__()
    m.changes.clear()
    before = bytes(m.ee)
    start = r.time
    if order == "ptt-first":
        r.setptt(1)
        r.advance(start+300)
        r.press(9)
    else:
        r.press(9)
        r.advance(start+500)
        r.setptt(1)
    both = r.time
    peak = changes = contacts = 0
    states = set()
    best = first = None
    seen = False
    outcome = "limit"
    prev = None
    while r.time < both + limit:
        if loss_after is not None and r.time - both >= loss_after:
            q.drive.enabled = False
        r.step()
        st = m.c.get(cfg["state"]) & 255
        active = (m.c.get(cfg["enable"]) & 255) and st < 9
        seen |= bool(active)
        d = m.i2c.decode()
        current = d["L"], d["C"], d["C_IN"], d["C_OUT"]
        if trace is not None:
            trace(r, r.time-both, st, current)
        if q.forward:
            if not peak and (q.khz != khz or abs(q.load-z) > 1e-8 * abs(z)):
                raise RuntimeError("RF stimulus differs from requested impedance or frequency")
            peak = max(peak, q.forward)
            states.add(current)
            if prev and current != prev:
                changes += 1
                contacts += sum((a ^ b).bit_count() for a,b in zip(current, prev))
            prev = current
            if active:
                v = swr(q.z)
                if first is None:
                    first = r.time - both
                best = v if best is None else min(best, v)
        if seen and not active:
            outcome = "state-exit"
            break
        if not seen and r.time - both >= 3500:
            outcome = "no-search"
            break
    elapsed = r.time - both
    if outcome == "state-exit":
        r.advance(r.time+150)
    final = round(swr(q.z), 4) if q.forward else None
    lc = q.lc
    r.setptt(0)
    r.advance(r.time+500)
    changed = [i for i,(a,b) in enumerate(zip(before,m.ee)) if a!=b]
    return dict(kHz=khz, R=round(z.real,4), X=round(z.imag,4), order=order,
                peak_W=peak, bare_SWR=round(swr(z),4), first_ms=first,
                stop_ms=elapsed, outcome=outcome, exit_state=st,
                min_search_SWR=round(best,4) if best is not None else None,
                final_SWR=final, L=lc[0], C=lc[1], side=lc[2],
                states=len(states), transitions=changes, relay_bits=contacts,
                ee_writes=len(m.changes), changed_bytes=len(changed),
                changed_offsets=" ".join(map(hex,changed)))


def job_for(path):
    from flash import load, profile
    h = profile(path.read_bytes())
    if not h:
        raise ValueError("Unknown firmware")
    return (h["id"], h["name"], *load(path))


def grid():
    for resistance in (10, 15, 20, 25, 32, 40, 50, 65, 80, 100):
        for reactance in (-60, -40, -25, -12, 0, 8, 18, 30, 45, 65):
            yield complex(resistance, reactance)


def batch(task):
    job, inputs, limit, order, side, loss = task
    saved = ready(job)
    return [dict(package=job[1], side0=side, loss_ms=loss,
                 **run(saved, f, z, limit, order, side0=side, loss_after=loss)) for f, z in inputs]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path)
    p.add_argument("output", type=Path)
    source = p.add_mutually_exclusive_group()
    source.add_argument("--sweep", type=Path)
    source.add_argument("--grid", action="store_true", help="100 synthetic loads per frequency")
    p.add_argument("--workers", type=int, default=1, choices=range(1,9))
    p.add_argument("--khz", type=int, nargs="+", default=[7140])
    p.add_argument("--limit", type=int, default=16000)
    p.add_argument("--order", choices=["auto","ptt-first","tune-first"], default="auto")
    p.add_argument("--side0", choices=["source","load"], default="source")
    p.add_argument("--loss-after", type=int, help="Mute RF this many ms after both controls, leaving PTT down")
    a = p.parse_args()
    if a.loss_after is not None and a.loss_after < 0:
        p.error("Negative signal-loss delay")
    if a.limit < 1:
        p.error("Positive simulated millisecond limit required")
    sweep = Sweep(a.sweep) if a.sweep else None
    job = job_for(a.package)
    inputs = []
    for khz in a.khz:
        loads = [sweep.impedance(khz)] if sweep else grid() if a.grid else [50+0j, 25+20j, 100-30j]
        inputs.extend((khz,z) for z in loads)
    from concurrent.futures import ProcessPoolExecutor
    tasks = [(job, inputs[i:i+5], a.limit, a.order, a.side0, a.loss_after) for i in range(0,len(inputs),5)]
    with a.output.open("x", newline="") as f, ProcessPoolExecutor(a.workers) as pool:
        writer = None
        for group in pool.map(batch, tasks):
            for row in group:
                if writer is None:
                    writer = csv.DictWriter(f, fieldnames=row, lineterminator="\n")
                    writer.writeheader()
                writer.writerow(row)
                f.flush()
                print(row, flush=True)


if __name__ == "__main__":
    main()
