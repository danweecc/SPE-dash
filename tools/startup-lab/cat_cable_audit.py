"""Paired CPU1 menu -> SPI2 -> CPU2 Kenwood UART capture."""

from detector_fixtures import all_jobs
from concurrent.futures import ProcessPoolExecutor
import csv, sys
from rx28 import fixture


def probe(job, inp, standard):
    r = fixture(job, True, True)
    m = r.m
    for k in (
        ([1] if inp else [])
        + [17, 16]
        + ([] if job[0] in (9, 11, 24, 26, 27) else [16])
        + [17, 16, 17]
    ):
        r.press(k)
        r.advance(r.time + 350)
    screens = [m.screen()[0]]
    if "CABLE" in screens[0] or "CAT MODE" in screens[0]:
        if ("STANDARD" in m.screen()[2]) != standard:
            for k in [16, 17]:
                r.press(k)
                r.advance(r.time + 350)
            r.press(16)
            r.advance(r.time + 350)
        screens.append(m.screen()[2])
        r.press(17)
        r.advance(r.time + 350)
    m.changes.clear()
    r.press(17)
    r.advance(r.time + 2200)
    r.trace.clear()
    r.p.tx[1 - inp].clear()
    r.advance(r.time + 2200)
    polls = bytes(r.p.tx[1 - inp])
    words = sorted({hex(x[2]) for x in r.trace if x[2] >> 26 == 33 + inp})
    ch = 1 - inp
    r.send(b"FA00014050000;", ch, True)
    r.advance(r.time + 500)

    assert m.c.get(m.rf["freq"][inp]) == 14050, (job[1], inp, screens)
    reports = sorted({hex(x[3]) for x in r.trace if x[3] >> 26 == 5 + inp})
    return dict(
        reports=" ".join(reports),
        id=job[0],
        name=job[1],
        input=inp + 1,
        menu=screens[0].strip(" ~"),
        choice=screens[-1].strip(" ~") if len(screens) > 1 else "",
        lcd=m.screen()[-1].strip(),
        polls=polls.decode("ascii", "backslashreplace"),
        spi=" ".join(words),
        khz=m.c.get(m.rf["freq"][inp]),
        saved=bytes(m.ee[0x8029:0x805F]).hex(),
    )


def task(t):
    return probe(*t)


if __name__ == "__main__":
    tasks = [
        (j, inp, s)
        for j in all_jobs()
        for inp in (0, 1)
        for s in ((True, False) if j[0] in (1, 6, 7, 8, 25) else (True,))
    ]
    with ProcessPoolExecutor(6) as pool, open(sys.argv[6], "w", newline="") as f:
        writer = None
        for row in pool.map(task, tasks):
            if writer is None:
                writer = csv.DictWriter(f, fieldnames=row, lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
            f.flush()
