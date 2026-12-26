"""Compare original application pairs on synthetic hardware identities."""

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
    Reads,
)
from rf_layout import route


def test(task, delay=500, stimulus=180, window=630):
    g, s, c, j, flags = task
    e = bytearray(populate(g, j, c))
    if flags:
        e[0x80DF:0x80E1] = b"\x01\x01"
    r = Rig(j[2:], e)
    m = r.m
    m.ee = Reads(m.ee)
    m.ee.log = []
    r.advance(2100)

    def status():
        return next(
            (x for x in ("Standby", "Wrong Firmware") if x in " ".join(m.screen())),
            "Other",
        )

    if status() == "Other":
        r.advance(9500)
    row = dict(
        model=g,
        series=s,
        id=j[0],
        file=j[1],
        status=status(),
        changes=" ".join(
            f"{k:05x}:{a:02x}>{b:02x}"
            for k, (a, b) in enumerate(zip(e, m.ee))
            if a != b
        ),
        writes=len(m.changes),
    )
    if flags:
        row["events"] = " ".join(f"{k}:{a:02x}>{b:02x}" for _, k, a, b in m.changes)
        return row
    row.update(
        dict(
            input2="",
            khz2="",
            input1="",
            khz1="",
            route="",
            reads="",
            lc="",
            power="",
            rf1_ms="",
            pots="",
            swr="",
            fault_ms="",
            after="",
            pa_adc="",
        )
    )
    if status() != "Standby":
        return row

    def wait(ms):
        r.advance(r.time + ms)

    for inp, f in [(1, 7100), (0, 14050)]:
        r.press(1)
        wait(500)
        row["input" + str(inp + 1)] = route(m, m.rf)[0] + 1
        r.send(f"FA{f * 1000:011d};".encode(), 1 - inp, True)
        wait(600)
        row["khz" + str(inp + 1)] = m.c.get(m.rf["freq"][inp])
    row["route"] = str(route(m, m.rf))
    row["reads"] = " ".join(hex(k) for k in dict.fromkeys(m.ee.log))
    row["lc"] = hex(m.c.get(m.rf["lc"]) & 0xFFFFFF)
    r.press(13)
    wait(delay)
    m.adc[5] = 75
    r.p.adc[1] = 500
    row["power"] = m.screen()[-1].strip()
    r.setptt(1)
    t = r.time
    while r.time < t + stimulus:
        r.step()
        if not m.lines.get(5, 0) & 2 and row["rf1_ms"] == "":
            row["rf1_ms"] = round(r.time - t, 3)
    row["pots"] = str(m.pots)
    if stimulus < window:
        m.adc[:4] = [111, 22, 155, 43]
    while r.time < t + window:
        r.step()
        if not m.lines.get(5, 0) & 2 and row["rf1_ms"] == "":
            row["rf1_ms"] = round(r.time - t, 3)
    row["swr"] = m.c.get(m.rf["antenna_swr"]) & 65535
    row["pa_adc"] = m.screen()[-1].strip()
    if not m.lines.get(5, 0) & 2:
        r.board.faults.add("SWR trip")
        t = r.time
        while r.time < t + 200:
            r.step()
            if m.lines.get(5, 0) & 2:
                row["fault_ms"] = round(r.time - t, 3)
                break
        wait(350)
        row["after"] = " / ".join(x.strip(" ~") for x in m.screen() if x.strip(" ~"))
    return row


if __name__ == "__main__":
    jobs = all_jobs()
    with ProcessPoolExecutor(7) as pool:
        for flag, name in [(True, "init"), (False, "series")]:
            tasks = [
                (g, s, c, jobs[i], flag)
                for g, (ids, f) in FAMILIES.items()
                for i in ids
                for s, c in enumerate(f[int(i in NEW)], 1)
            ]
            write(
                Path(sys.argv[6]) / ("migration-" + name + ".csv"),
                list(pool.map(test, tasks)),
            )
