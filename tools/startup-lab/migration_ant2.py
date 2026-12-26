"""Cross-check antenna assignment and recall with a non-default port."""

from migration29 import (
    FAMILIES,
    NEW,
    populate,
    boot,
    all_jobs,
    write,
    ProcessPoolExecutor,
    Path,
    sys,
)


def trial(t):
    g, s, code, old, new = t
    e = bytearray(populate(g, old, code))
    base = 0x8001 if old[0] == 24 else 0x8100
    count = 20 if old[0] == 24 else 22 if g == "2K" else 24
    e[base : base + 2 * count] = bytes([2, 0]) * count
    if g == "2K":
        e[0x80DA] = 255
    else:
        e[0x80E2:0x80E4] = bytes([255, 255])
    row = dict(model=g, series=s, older=old[1], newer=new[1])
    for stage, j in zip(
        ("initial", "upgrade", "downgrade", "reupgrade"), (old, new, old, new)
    ):
        e, x = boot((j, e))
        for col in ("status", "panel", "route", "atu_reads", "cat1", "cat2", "sha"):
            row[stage + "_" + col] = x[col]
    return row


if __name__ == "__main__":
    jobs = all_jobs()
    tasks = []
    for g, (ids, formats) in FAMILIES.items():
        for a, b in list(zip(ids, ids[1:])) or [(ids[0], ids[0])]:
            for s, c in enumerate(formats[int(a in NEW)], 1):
                tasks.append((g, s, c, jobs[a], jobs[b]))
    with ProcessPoolExecutor(7) as pool:
        write(Path(sys.argv[6]) / "migration-ant2.csv", list(pool.map(trial, tasks)))
