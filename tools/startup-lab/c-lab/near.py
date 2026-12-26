"""Paired simulation-only near-match regression, fixed seeds and synthetic loads."""

import argparse
import csv
from concurrent.futures import ProcessPoolExecutor

from plateau_bench import PROFILES, build, guest


def paired(t):
    a = guest(t)
    b = guest((*t, True))
    _, f, z, profile, seed, *_ = t
    return dict(
        kHz=f,
        R=z.real,
        X=z.imag,
        profile=profile,
        seed=seed,
        confirmed=b["confirmed"],
        **{
            p + k: g["guest_" + k]
            for p, g in [("old_", a), ("new_", b)]
            for k in ("ms", "moves", "swr", "fault")
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", default="near-local.csv")
    args = parser.parse_args()
    build()
    tasks = [
        ("small", f, z, p, 11 + i, False, False)
        for f in (1850, 3600, 7148, 10120, 14050, 18100, 21200, 24930, 28500)
        for i, z in enumerate(
            (
                50 + 0j,
                49 + 0.5j,
                51 + 1j,
                35 - 12j,
                25 + 18j,
                80 - 35j,
                120 + 20j,
                12 + 50j,
            )
        )
        for p in PROFILES
    ]
    tasks.sort(key=lambda t: t[2].real == 50)
    with ProcessPoolExecutor(6) as pool, open(args.output, "x", newline="") as out:
        for i, row in enumerate(pool.map(paired, tasks)):
            if not i:
                w = csv.DictWriter(out, fieldnames=list(row), lineterminator="\n")
                w.writeheader()
            w.writerow(row)
            out.flush()
