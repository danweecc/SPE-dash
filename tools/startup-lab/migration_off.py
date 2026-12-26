"""Keep firmware OFF stores between adjacent releases on virtual boards."""

from migration29 import (
    populate,
    all_jobs,
    FAMILIES,
    NEW,
    Rig,
    write,
    ProcessPoolExecutor,
    Path,
    sys,
    hashlib,
)


def trial(t):
    g, s, code, old, new = t
    e = populate(g, old, code)
    out = []
    for stage, j in zip(
        ("initial", "upgrade", "downgrade", "reupgrade"), (old, new, old, new)
    ):
        r = Rig(j[2:], e)
        r.board.mode(True)
        r.advance(2400)
        m = r.m
        lcd = " ".join(m.screen())
        if "Standby" not in lcd and "Wrong Firmware" not in lcd:
            r.advance(9500)
            lcd = " ".join(m.screen())
        state = next((x for x in ("Standby", "Wrong Firmware") if x in lcd), "Other")
        before = bytes(m.ee)
        panel = m.screen()[-1].strip()
        m.changes.clear()
        if state == "Standby":
            r.press(10)
            r.advance(r.time + 5500)
        z = bytes(m.ee)

        def diff(a, b):
            return (
                " ".join(
                    f"{k:05x}:{x:02x}>{y:02x}"
                    for k, (x, y) in enumerate(zip(a, b))
                    if x != y
                )
                if a != b
                else ""
            )

        out.append(
            dict(
                model=g,
                series=s,
                older=old[1],
                newer=new[1],
                stage=stage,
                status=state,
                panel=panel,
                start=diff(e, before),
                off=diff(before, z),
                writes=len(m.changes),
                down=int(not r.board.live),
                sha=hashlib.sha256(z).hexdigest(),
            )
        )
        e = z
    return out


if __name__ == "__main__":
    jobs = all_jobs()
    tasks = []
    for g, (ids, formats) in FAMILIES.items():
        for a, b in list(zip(ids, ids[1:])) or [(ids[0], ids[0])]:
            for s, c in enumerate(formats[int(a in NEW)], 1):
                tasks.append((g, s, c, jobs[a], jobs[b]))
    with ProcessPoolExecutor(8) as pool:
        write(
            Path(sys.argv[6]) / "migration-off.csv",
            [row for trial_rows in pool.map(trial, tasks) for row in trial_rows],
        )
