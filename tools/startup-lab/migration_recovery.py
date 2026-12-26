"""Interrupt the independent virtual host at each page phase. No device I/O."""

from migration29 import (
    FAMILIES,
    Path,
    write,
    sys,
    all_jobs,
    populate,
    NEW,
    ProcessPoolExecutor,
)
from upload_cuts import sweep
from flash import halves, parse


def trial(t):
    g, a, b, old, new, ee = t
    cuts = list(sweep(old, new, ee))
    misleading = [
        x
        for x in cuts
        if x["markers_clear"] and not (x["main_exact"] and x["peer_exact"])
    ]
    return dict(
        model=g,
        source=a,
        target=b,
        cuts=len(cuts),
        clear=sum(x["markers_clear"] for x in cuts),
        clear_incomplete=len(misleading),
        peer_only=sum(x["peer_exact"] and not x["main_exact"] for x in cuts),
        retry=sum(x["retry_verified"] for x in cuts),
        restore=sum(x["restore_verified"] for x in cuts),
    )


if __name__ == "__main__":
    jobs = all_jobs()
    from emulator import builds, firmware

    files = [firmware(x) for x in builds[:25]] + [
        Path(sys.argv[i]).read_bytes() for i in range(2, 6)
    ]
    assert len(files) == len(jobs) == 29
    for i, j in enumerate(jobs):
        assert halves(parse(files[i])) == j[2:]
    tasks = []
    for g, (ids, f) in FAMILIES.items():
        for u, v in list(zip(ids, ids[1:])) or [(ids[0], ids[0])]:
            for a, b in [(u, v), (v, u)] if u != v else [(u, v)]:
                tasks.append(
                    (
                        g,
                        jobs[a][1],
                        jobs[b][1],
                        files[a],
                        files[b],
                        populate(g, jobs[a], f[int(a in NEW)][0]),
                    )
                )
    with ProcessPoolExecutor(4) as pool:
        write(
            Path(sys.argv[6]) / "migration-recovery.csv", list(pool.map(trial, tasks))
        )
