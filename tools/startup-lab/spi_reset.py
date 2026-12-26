"""Independently restart each application while REMOTE ON remains asserted."""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor

from fw import group, images
from lab import Rig


def trial(job):
    i, name, a, b, cpu, start = job
    r = Rig((a, b))
    if i in (2, 3, 6, 8, 20, 21, 22, 23):
        r.m.ee[156] = 61 if i == 6 else 46 if i in (2, 8) else 25
    r.board.schematic = True
    r.io.set(4, True)
    r.advance(start)
    pin, rx, _age, ram = r.remote_status()
    assert (pin, rx, ram) == (1, 1, 1), name
    baseline = bytes(r.m.ee)
    r.m.changes.clear()
    seq = r.n
    other = (r.m, r.p)[1 - cpu]
    r.reset_cpu(cpu)
    assert other is (r.m, r.p)[1 - cpu] and baseline == bytes(r.m.ee)
    _, cached, _, initial = r.remote_status()
    assert cached == (1 if cpu else None)
    first_ram = None
    low = 0
    while r.time < start + 2000 and r.board.live:
        r.step()
        if r.m.u.mem_read(r.m.remote_slot, 1)[0] == 0:
            low += 1
        elif first_ram is None:
            first_ram = r.time
    messages = [x for x in r.trace if x[0] > seq]
    delivered = [x for x in messages if x[8] and x[3] >> 26 == 7]

    def first(rows):
        return rows[0][1] - start if rows else None

    monitor = r.spi_restart
    assert (monitor.clock, monitor.report) == (first(messages), first(delivered)), (
        name,
        start,
        vars(monitor),
        first(messages),
        first(delivered),
    )
    # External polling is every half tick. Timer collisions split a step in two.
    if cpu:
        assert monitor.match == first(delivered)
    else:
        assert first_ram - start - monitor.match in (0, 0.25)
    assert monitor.report < monitor.read
    assert r.board.live and r.remote_status()[1] == r.remote_status()[3] == 1
    return {
        "reset_at": start,
        "ram_agrees": monitor.match,
        "first_read": monitor.read,
        "writes": " ".join(
            f"{addr}:{old:02X}>{new:02X}" for _, addr, old, new in r.m.changes
        ),
        "file": name,
        "reset": "MP"[cpu],
        "cached": cached,
        "initial_ram": initial,
        "first_clock": first(messages),
        "first_rx07": first(delivered),
        "zero_reports": sum(not (x[3] & 16) for x in delivered),
        "ram_low_ticks": low * 0.5,
        "first_ram_high": first_ram - start if first_ram else None,
        "stores": len(r.m.changes),
        "changed_bytes": sum(x != y for x, y in zip(baseline, r.m.ee)),
        "live": int(r.board.live),
        "final_rx": r.remote_status()[1],
        "final_ram": r.remote_status()[3],
        "lcd": "|".join(w.strip(" ~") for w in r.m.screen()[:5]).strip("|"),
    }


if __name__ == "__main__":
    jobs = []
    for i, n, p in images(sys.argv[1]):
        a, b = group(p, 0), group(p, 1)
        jobs.extend((i, n, a, b, cpu, 2000) for cpu in (0, 1))
        if i == 7:
            jobs.extend(
                (i, n, a, b, 0, 2000 + t)
                for t in (
                    8,
                    16,
                    24,
                    31.5,
                    32,
                    40,
                    48,
                    56,
                    64,
                    72,
                    80,
                    88,
                    96,
                    104,
                    112,
                    120,
                )
            )
    assert len(jobs) == 66
    with ProcessPoolExecutor(10) as pool, open("spi-reset.csv", "w", newline="") as out:
        for j, row in enumerate(pool.map(trial, jobs)):
            if not j:
                writer = csv.DictWriter(out, fieldnames=row)
                writer.writeheader()
            writer.writerow(row)
            out.flush()
            print(row, flush=True)
