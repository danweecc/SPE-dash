"""Test measured HF samples after confirming virtual CI-V band selection."""
import argparse
import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from paired_atu import Checkpoint, Sweep, apply, fixture, job_for, run
from rf_layout import route

BANDS = [(160,1800,2000), (80,3500,4000), (40,7000,7300),
         (30,10100,10150), (20,14000,14350), (17,18068,18168),
         (15,21000,21450), (12,24890,24990), (10,28000,29700)]


def samples(sweep):
    for band, (_, low, high) in enumerate(BANDS):
        for f, gamma in zip(sweep.freq, sweep.values):
            if low <= f <= high and f == round(f) and abs(gamma) < 1:
                yield band, int(f), sweep.impedance(f)


def select_band(r, band, f):
    apply(r, "load", [[1000, 0, 0], [60000, 0, 0]], f, 10)
    m = r.m
    cfg = m.rf
    packet = bytes.fromhex("fefe00a400") + bytes.fromhex(f"{f*1000:010}")[::-1] + b"\xfd"
    for _ in range(3):
        r.send(packet, 1, True)
        r.advance(r.time+450)
        if (m.c.get(cfg["freq"][0]) == f and m.c.get(cfg["band"]) & 255 == band
                and route(m,cfg) == (0,0,1) and not m.c.get(cfg["bypass"]) & 255):
            break
    else:
        raise RuntimeError(f"Could not verify ANT1 and CAT at {f} kHz")


def trial(task, sides=("source","load"), trace=None):
    job, band, f, z, limit = task
    r = fixture(job, cat=True, tuner=True)
    select_band(r, band, f)
    saved = Checkpoint(r)
    return [dict(package=job[1], band_m=BANDS[band][0], side0=side,
                 **run(saved, f, z, limit, side0=side, trace=trace)) for side in sides]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path)
    p.add_argument("sweep", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--workers", type=int, default=1, choices=range(1,9))
    p.add_argument("--limit", type=int, default=30000, help="Simulated milliseconds per trial")
    p.add_argument("--khz", type=int, nargs="+", help="Restrict to exact measured frequencies")
    a = p.parse_args()
    job = job_for(a.package)
    points = list(samples(Sweep(a.sweep)))
    if a.khz:
        points = [pt for pt in points if pt[1] in a.khz]
        if set(a.khz) != {pt[1] for pt in points}:
            p.error("Requested point missing from usable HF samples")
    if not points:
        p.error("No passive whole-kHz HF samples")
    print(len(points), "measured points", flush=True)
    with a.output.open("x", newline="") as out, ProcessPoolExecutor(a.workers) as pool:
        writer = None
        for rows in pool.map(trial, [(job,*pt,a.limit) for pt in points]):
            if writer is None:
                writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
                writer.writeheader()
            writer.writerows(rows)
            out.flush()
            print(rows[0]["kHz"], [x["exit_state"] for x in rows], flush=True)


if __name__ == "__main__":
    main()
