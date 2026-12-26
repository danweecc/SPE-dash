"""Offline bias timing after repeated CAT changes."""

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
)


def trial(task):
    j, g, s, c = task
    r = Rig(j[2:], populate(g, j, c))
    m = r.m
    r.advance(2200)
    assert "Standby" in str(m.screen())

    def wait(d):
        r.advance(r.time + d)

    rows = []
    for index, khz in enumerate([14050, 14050, 14150, 7100, 7100, 14050]):
        r.send(f"FA{khz * 1000:011d};".encode(), 1, True)
        wait(600)
        if index == 0:
            r.press(13)
            wait(1600)
        if m.c.get(m.rf["freq"][0]) != khz:
            r.send(f"FA{khz * 1000:011d};".encode(), 1, True)
            wait(400)
        flag = 0x3F0 if j[0] == 0 else 0x3F4 if j[0] == 15 else None

        def bit():
            return m.c.get(flag) & 255 if flag else ""

        pending = bit()
        m.adc[5] = 75
        r.p.adc[1] = 500
        t = r.time
        r.setptt(1)
        first = ""
        peak = 0
        while r.time < t + 700:
            r.step()
            peak = max(peak, m.c.get(0x23C) & 65535)
            if not m.lines.get(5, 0) & 2 and first == "":
                first = r.time - t
        rows.append(
            dict(
                file=j[1],
                series=s,
                step=index,
                khz=khz,
                observed=m.c.get(m.rf["freq"][0]),
                before=pending,
                after=bit(),
                peak=peak,
                rf1_ms=first,
            )
        )
        r.setptt(0)
        wait(500)
    return rows


if __name__ == "__main__":
    jobs = all_jobs()
    tasks = [
        (jobs[i], g, s, c)
        for g, (ids, f) in FAMILIES.items()
        for i in ids
        if i in (0, 15, 16, 7)
        for s, c in enumerate(f[int(i in NEW)], 1)
    ]
    with ProcessPoolExecutor(6) as pool:
        write(
            Path(sys.argv[6]) / "bias-cycles.csv",
            [x for rows in pool.map(trial, tasks) for x in rows],
        )
