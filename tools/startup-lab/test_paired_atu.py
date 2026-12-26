"""Full paired test, with separate positive and negative 2011 TUNE controls."""
from concurrent.futures import ProcessPoolExecutor
import csv
from pathlib import Path

from paired_atu import ready, run
from rx28 import jobs


def trial(job):
    saved = ready(job)
    rows = []
    for order in (["tune-first", "ptt-first"] if job[0] == 24 else ["auto"]):
        row = dict(id=job[0], package=job[1], **run(saved, 7140, 100-30j, order=order))
        if job[0] == 24 and order == "tune-first":
            assert row["outcome"] == "no-search" and not row["ee_writes"], row
        else:
            assert row["peak_W"] == 10 and row["exit_state"] == 9, row
            assert row["ee_writes"] == 3 and row["final_SWR"] < 1.1, row
            # Read back the three simulated EEPROM bytes after releasing PTT.
            m = saved.rig.m
            offset = int(row["changed_offsets"].split()[0], 16)
            assert list(m.ee[offset:offset+3]) == [
                row["L"], row["C"] & 255, (row["C"] >> 8) | (row["side"] << 6)
            ], row
        print(job[0], row["order"], row["outcome"], row["final_SWR"], flush=True)
        rows.append(row)
    return rows


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        rows = [row for group in pool.map(trial, jobs()) for row in group]
    with Path(__file__).with_name("closed-loop.csv").open(newline="") as f:
        expected = list(csv.DictReader(f))
    assert len(expected) == len(rows) == 29
    for a, b in zip(expected, rows):
        assert a == {k: "" if v is None else str(v) for k,v in b.items()}, (a,b)
    print("PASS 28 closed-loop tuning completions and one negative control")
