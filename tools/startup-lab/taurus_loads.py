"""Paired virtual antenna SWR comparison at 14.050 MHz with ideal resistive loads."""

import csv, sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from multiband_atu import fixture, job_for, select_band, Checkpoint, run


def case(args):
    path, z, identity, legacy = args
    job = job_for(path)
    r = fixture(job, cat=True, tuner=True, identity=identity)
    select_band(r, 4, 14050)
    addr = {28: 0x33E, 6: 0x34C}[job[0]]
    r.plant.legacy_antenna = legacy
    levels = []

    def capture(r, ms, state, bus):
        if state == 0:
            levels.append(
                (
                    r.m.c.get(addr) & 65535,
                    r.m.c.get(0x34A) & 65535 if job[0] == 6 else None,
                )
            )

    row = run(Checkpoint(r), 14050, complex(z), 120000, trace=capture)
    return dict(
        package=job[1],
        identity=identity,
        last_state0_antenna100=levels[-1][0],
        alternate100=levels[-1][1],
        **row,
    )


if __name__ == "__main__":
    may, june, out = map(Path, sys.argv[1:4])
    with ProcessPoolExecutor(6) as pool:
        data = list(
            pool.map(
                case,
                [
                    (p, z, i, "--legacy" in sys.argv)
                    for z in (150, 200, 300)
                    for p, i in ((may, 61), (june, 61), (june, 62))
                ],
            )
        )
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=data[0], lineterminator="\n")
        w.writeheader()
        w.writerows(data)
