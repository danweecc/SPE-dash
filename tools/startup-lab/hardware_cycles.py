"""Cold application cycles on synthetic virtual EEPROM. No updater or device I/O."""

import csv, sys, hashlib
from pathlib import Path
from itertools import combinations
from concurrent.futures import ProcessPoolExecutor
from detector_fixtures import all_jobs
from lab import Rig
from flash import catalog

FAMILIES = {
    "1.3K": (
        [11, 9, 12, 13, 14, 0, 15, 16, 17, 18, 19, 1, 7],
        [(13, 23, 33), (41, 43, 45)],
    ),
    "1.5K": ([20, 29, 30, 3, 21, 22, 23, 2, 8], [(15, 25, 35), (42, 44, 46)]),
    "2K": ([24, 26, 27, 10, 4, 5], [(21, 22, 23)]),
    "1.5K Taurus": ([28, 6], [(61, 62)]),
    "1K Taurus": ([25], [(100,)]),
}
NEW = {16, 17, 18, 19, 1, 7, 2, 8}
SERIES = {
    0: 932,
    1: 957,
    2: 953,
    5: 834,
    6: 972,
    7: 957,
    8: 957,
    15: 936,
    16: 941,
    17: 953,
    18: 953,
    19: 953,
    23: 928,
    25: 972,
    28: 954,
}


def start(task):
    job, ee, info = task
    i, n = job[:2]
    r = Rig(job[2:], ee)
    m = r.m
    r.advance(2100)

    def status():
        lcd = " ".join(m.screen())
        return next((s for s in ("Wrong Firmware", "Standby") if s in lcd), "Other")

    if status() == "Other":
        r.advance(9500)
    assert r.n and m.irqs and r.p.irqs, n
    out = bytes(m.ee)
    result = dict(
        status=status(),
        ram_series=m.c.get(SERIES[i]) & 255 if i in SERIES else "",
        writes=len(m.changes),
        net=sum(u != v for u, v in zip(ee, out)),
        spi=r.n,
        lcd=" / ".join(t.strip(" ~") for t in m.screen()[:6] if t.strip(" ~")),
    )
    if info and result["status"] == "Standby":
        for _ in range(2):
            r.press(14)
            r.advance(r.time + 500)
        result["info"] = " / ".join(
            t.strip(" ~") for t in m.screen()[:6] if t.strip(" ~")
        )
    return out, result


def write(path, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def seed(group, code):
    state = bytearray([255]) * 262144
    state[179 if group == "2K" else 156] = code
    return bytes(state)


def changed(x, y):
    return [i for i, (u, v) in enumerate(zip(x, y)) if u != v] if x != y else []


def run(jobs, out, pool):
    cache = {}

    def batch(keys, info=False):
        todo = list(dict.fromkeys(k for k in keys if k not in cache))
        print("Distinct cold starts", len(todo), flush=True)
        for k, res in zip(
            todo, pool.map(start, ((jobs[i], ee, info) for i, ee in todo)), strict=True
        ):
            cache[k] = res

    matrix = []
    cases = []
    for group, (ids, formats) in FAMILIES.items():
        for fmt, codes in enumerate(formats):
            for series, code in enumerate(codes, 1):
                for i in ids:
                    matrix.append(
                        dict(
                            model=group,
                            series=series if group != "1K Taurus" else "single",
                            format=("later" if fmt else "early")
                            if len(formats) > 1
                            else "single",
                            id=i,
                            file=jobs[i][1],
                            code=code,
                        )
                    )
        for a, b in list(combinations(ids, 2)) + [(k, k) for k in ids]:
            for series, code in enumerate(formats[int(a in NEW)], 1):
                cases.append((group, series, a, b, seed(group, code)))
    batch([(r["id"], seed(r["model"], r["code"])) for r in matrix], True)
    for r in matrix:
        state, res = cache[r["id"], seed(r["model"], r["code"])]
        r.update(dict(info=""), **res)
        r["identity_changed"] = state[179 if r["model"] == "2K" else 156] != r["code"]
    write(out / "hardware-matrix.csv", matrix)
    paths = [[] for c in cases]
    for leg in range(4):
        keys = [
            ((a, b)[leg % 2], path[-1][0] if path else ee)
            for (_, _, a, b, ee), path in zip(cases, paths)
        ]
        batch(keys)
        for key, path in zip(keys, paths):
            path.append(cache[key])
    rows = []
    for (group, series, a, b, ee), path in zip(cases, paths):
        row = dict(
            model=group,
            series=series if group != "1K Taurus" else "single",
            older=jobs[a][1],
            newer=jobs[b][1],
            kind="control" if a == b else "pair",
        )
        for label, (state, res) in zip(
            ("initial", "upgrade", "downgrade", "reupgrade"), path
        ):
            row[label] = res["status"]
            row[label + "_series"] = res["ram_series"]
            row[label + "_writes"] = res["writes"]
            row[label + "_net"] = res["net"]
            row[label + "_identity"] = (
                state[179 if group == "2K" else 156]
                != ee[179 if group == "2K" else 156]
            )
            row[label + "_sha256"] = hashlib.sha256(state).hexdigest()
            ee = state
        diff = changed(path[1][0], path[3][0])
        row["newer_net_difference"] = len(diff)
        row["newer_changed_offsets"] = " ".join(map(hex, diff))
        row["newer_lcd_equal"] = path[1][1]["lcd"] == path[3][1]["lcd"]
        rows.append(row)
    write(out / "hardware-cycles.csv", rows)
    print(len(matrix), len(rows), len(cache))


if __name__ == "__main__":
    with ProcessPoolExecutor(8) as pool:
        run(all_jobs(), Path(sys.argv[6]), pool)
