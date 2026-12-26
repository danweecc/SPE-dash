"""Long-window RF1 observations around the anomalous 2021 builds."""

from migration_series import (
    test,
    FAMILIES,
    ProcessPoolExecutor,
    all_jobs,
    Path,
    write,
    sys,
)


def trial(task):
    j, g, s, c, delay, drive = task
    row = test((g, s, c, j, False), delay, drive, 1800)
    return dict(
        file=j[1],
        series=s,
        settle=delay,
        adc_at=drive if drive < 1800 else "none",
        rf1_ms=row["rf1_ms"],
        power=row["power"],
        panel=row["pa_adc"],
    )


if __name__ == "__main__":
    jobs = all_jobs()
    tasks = [
        (jobs[i], g, s, c, delay, drive)
        for g, (ids, f) in FAMILIES.items()
        for i in ids
        if i in (0, 15, 20)
        for s, c in enumerate(f[0], 1)
        if i != 20 or s != 3
        for delay, drive in [(500, 180), (500, 1800), (1600, 1800)]
    ]
    with ProcessPoolExecutor(6) as pool:
        write(Path(sys.argv[6]) / "migration-delay.csv", list(pool.map(trial, tasks)))
