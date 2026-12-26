"""Batch ATU exercise. Hold one RF frequency and initial settings per trial."""

from tuner import trial, settings
from sweep import Sweep
from plant import swr, network
from flash import load, Path
from math import pi
import csv, sys, argparse
from concurrent.futures import ProcessPoolExecutor


def optimal(f, z):
    # Enumerate every nominal L/C and both shunt placements with precomputed admittances.
    w = 2 * pi * f * 1000
    cap = [1 / network(f, 50, 0, c, False) - 1 / 50 for c in range(1024)]
    best = (float("inf"),)
    for side in [0, 1]:
        for l in range(128):
            x = 1j * w * l * 5e-8
            for c, y in enumerate(cap):
                zi = x + 1 / (1 / z + y) if side else 1 / (1 / (z + x) + y)
                best = min(best, (swr(zi), l, c, side))
    return best


def run(args):
    name, b, points, band = args
    out = []
    for f, z, ideal in points:
        for flip in (True, False):
            rows, end = trial(b, z, flip, f, band)
            moves = [p[1:4] for p in rows] + [end[:3]]
            changes = sum(
                sum((u ^ v).bit_count() for u, v in zip(a, c))
                for a, c in zip(moves, moves[1:])
            )
            terminal = rows[-1][-1]
            out.append(
                dict(
                    file=name,
                    kHz=f,
                    side0="load" if flip else "source",
                    bare=round(swr(z), 4),
                    initial=rows[0][4],
                    best_sample=min(r[4] for r in rows),
                    selected=end[3],
                    L=end[0],
                    C=end[1],
                    side=end[2],
                    best_possible=round(ideal[0], 4),
                    ideal_L=ideal[1],
                    ideal_C=ideal[2],
                    ideal_load_shunt=ideal[3],
                    windows=len(rows),
                    nominal_ms=len(rows) * settings(b)[0]["delay"],
                    observed_bit_changes=changes,
                    reason={
                        9: "complete",
                        10: "timeout",
                        11: "inhibit",
                        12: "antenna limit",
                        13: "signal loss",
                        14: "fault",
                        15: "inactive",
                    }.get(terminal, "bounded"),
                    state=terminal,
                )
            )
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("sweep")
    ap.add_argument("--band", type=int, required=True, choices=range(11))
    ap.add_argument("--khz", type=float, nargs="+")
    ap.add_argument("--builds", nargs="+")
    ap.add_argument("--library")
    ap.add_argument("--out", default="characterization.csv")
    a = ap.parse_args()
    s = Sweep(a.sweep)
    points = []
    # June ATU selector envelope, inclusive integer kHz endpoints
    low, high = [
        (1780, 2019),
        (3460, 4039),
        (6950, 7349),
        (10050, 10199),
        (13950, 14399),
        (18010, 18199),
        (20950, 21499),
        (24800, 25099),
        (27950, 29799),
        (49750, 54249),
        (4996, 5499),
    ][a.band]
    for f in a.khz or s.freq:
        if not low <= f < high + 1:
            if a.khz:
                ap.error(f"{f} kHz outside reference band {a.band}")
            continue
        try:
            z = s.impedance(f)
        except ValueError as e:
            print(f, e)
            continue
        points.append((f, z, optimal(f, z)))
    if not points:
        ap.error("No usable measurements")
    if a.library:
        from fw import images, group

        data = [(name, group(p, False)) for i, name, p in images(a.library)]
    elif a.builds:
        data = [(Path(fn).name, load(fn)[0]) for fn in a.builds]
    else:
        ap.error("Select --builds or --library")
    with open(a.out, "w", newline="") as fp, ProcessPoolExecutor(
        min(4, len(data))
    ) as pool:
        writer = None
        for rows in pool.map(run, [(name, b, points, a.band) for name, b in data]):
            if writer is None:
                writer = csv.DictWriter(fp, rows[0].keys())
                writer.writeheader()
            writer.writerows(rows)
            fp.flush()
    print(len(data), len(points), "both orientations")
