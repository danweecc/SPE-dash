"""Independent uncached four-boot controls on initialized virtual boards."""

from hardware_cycles import FAMILIES, NEW, start, seed, changed, write, all_jobs
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import sys


def exercise(task):
    group, series, old, new, code = task
    ee = bytearray(seed(group, code))
    # Same synthetic single-antenna assignment as the RX lab, and valid trims.
    base = 0x8100
    ee[base : base + 40] = bytes([1, 0]) * 20
    ee[0x80DF:0x80E1] = bytes(2)
    ee[0x80D9] = 3
    ee[0x80DD:0x80DF] = (1017).to_bytes(2, "little")
    if group != "2K":
        ee[0x80A3:0x80A6] = bytes([85, 160, 220])
    ee = bytes(ee)
    initial = ee
    row = dict(model=group, series=series, older=old[1], newer=new[1])
    for stage, job in zip(
        ("initial", "upgrade", "downgrade", "reupgrade"), (old, new, old, new)
    ):
        before = ee
        ee, result = start((job, ee, False))
        row[stage] = result["status"]
        row[stage + "_offsets"] = " ".join(map(hex, changed(before, ee)))
        for lo, hi in [(base, base + 40), (0x80D9, 0x80DA), (0x80DD, 0x80E1)] + (
            [] if group == "2K" else [(0x80A3, 0x80A6)]
        ):
            assert initial[lo:hi] == ee[lo:hi], (job[1], stage, hex(lo))
        if stage == "upgrade":
            first = ee
    assert ee == first
    return row


if __name__ == "__main__":
    jobs = all_jobs()
    tasks = []
    for a, b in [
        (9, 16),
        (15, 16),
        (16, 7),
        (20, 2),
        (23, 2),
        (2, 8),
        (28, 6),
        (4, 5),
        (25, 25),
    ]:
        group = next(g for g, (ids, _) in FAMILIES.items() if a in ids)
        for k, code in enumerate(FAMILIES[group][1][int(a in NEW)], 1):
            tasks.append(
                (group, k if group != "1K Taurus" else "single", jobs[a], jobs[b], code)
            )
    with ProcessPoolExecutor(7) as pool:
        write(
            Path(sys.argv[6]) / "hardware-confirm.csv", list(pool.map(exercise, tasks))
        )
