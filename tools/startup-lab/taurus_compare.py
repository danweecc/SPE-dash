"""Compare Taurus relay command paths on the TR0003 20 m sample."""

import csv, sys, hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from multiband_atu import fixture, job_for, select_band, Checkpoint, run
from reference_tune import configure
from search_builds import Z


def trial(task):
    path, model, side = task
    job = job_for(path)
    r = fixture(job, cat=True, tuner=True)
    select_band(r, 4, 14050)
    if model != "ideal":
        configure(r.plant, model)
    buspath = []
    times = []
    ratio, block = {28: (0x312, 0x3D4), 6: (0x31E, 0x3E4)}[job[0]]
    last = None

    def capture(r, ms, state, bus):
        nonlocal last
        if not r.plant.forward:
            return
        move = not buspath or buspath[-1] != bus
        if move:
            buspath.append(bus)
        if move or last != state:
            read = r.m.c.get
            times.append(
                (
                    ms,
                    len(buspath) - 1,
                    state,
                    *bus,
                    read(ratio) & 65535,
                    read(block) & 65535,
                    read(block + 7) & 255,
                    read(block + 8) & 255,
                )
            )
            last = state

    row = run(Checkpoint(r), 14050, Z, 120000, side0=side, trace=capture)
    assert row["outcome"] == "state-exit" and len(buspath) == row["transitions"] + 1, (
        row
    )
    return dict(
        package=job[1],
        model=model,
        side0=side,
        **row,
        ordered_path=hashlib.sha256(str(buspath).encode()).hexdigest(),
    ), times


if __name__ == "__main__":
    may, june, out = map(Path, sys.argv[1:])
    assert [job_for(p)[0] for p in (may, june)] == [28, 6]
    tasks = [
        (p, m, s)
        for m, s in [
            ("ideal", "source"),
            ("quiet", "source"),
            ("nominal", "source"),
            ("ideal", "load"),
        ]
        for p in (may, june)
    ]
    with ProcessPoolExecutor(6) as pool:
        results = list(pool.map(trial, tasks))
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=results[0][0], lineterminator="\n")
        w.writeheader()
        for row, times in results:
            w.writerow(row)
    with out.with_suffix(".paths.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            "package model side0 ms transition state L C C_IN C_OUT ratio100 first100 pass_index rounds".split()
        )
        for row, times in results:
            for t in times:
                w.writerow([row["package"], row["model"], row["side0"], *t])
