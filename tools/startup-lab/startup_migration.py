"""Cold application startup only. No updater, real loader, transfer or hardware."""

import sys, csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from lab import Rig
from flash import catalog, parse, halves, digest
from detector_fixtures import all_jobs


def boot(job, ee):
    r = Rig(job[2:], ee)
    r.advance(2100)
    screen = " ".join(r.m.screen())
    if "Standby" not in screen and "Wrong Firmware" not in screen:
        r.advance(9500)
        screen = " ".join(r.m.screen())
    assert r.n and ("Standby" in screen or "Wrong Firmware" in screen), screen
    return bytes(r.m.ee), "Wrong Firmware" if "Wrong Firmware" in screen else "Standby"


def compare(task):
    old, new, idx, value = task
    ee = bytearray([255]) * 262144
    ee[156] = value
    initial, a = boot(old, ee)
    current, b = boot(new, initial)
    after, c = boot(old, current)
    return dict(
        older=old[1],
        newer=new[1],
        series=idx,
        initial=a,
        new=b,
        old_after_new=c,
        changed_bytes=sum(x != y for x, y in zip(initial, current)),
        identity_changed=initial[156] != current[156],
    )


def write(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    data = all_jobs()
    from hardware import SERIES
    from emulator import builds, firmware

    out = Path(sys.argv[6])
    records = []
    for (i, n, a, b), spec in zip(data, catalog(), strict=True):
        raw = firmware(builds[i]) if i < 25 else Path(sys.argv[i - 23]).read_bytes()
        pages = parse(raw)
        assert halves(pages) == (a, b) and digest(raw) == spec["sha256"]
        records.append(
            dict(
                id=i,
                name=n,
                bytes=len(raw),
                cpu1_pages=len(a) // 4096,
                cpu2_pages=len(b) // 4096,
                unassigned=len(raw) - 10 - len(pages) * 4101,
                cpu1=digest(a),
                cpu2=digest(b),
            )
        )
    write(out / "package-map-29.csv", records)
    cases = [
        (data[i], data[j], k, v)
        for i, j in [(0, 16), (15, 16), (15, 7), (23, 2), (23, 8)]
        for k, v in enumerate(SERIES[i], 1)
    ]
    cases.append((data[28], data[6], 1, 61))
    with ProcessPoolExecutor(5) as pool:
        write(out / "startup-migration.csv", list(pool.map(compare, cases)))
