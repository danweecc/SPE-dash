"""End-of-slice switching traces from disposable paired applications."""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from lab import Rig
from rx28 import jobs
from scope import NAMES, Capture
from sequence_report import REFERENCE, compare, load_rows, summarize

CHANNELS = [
    "PTT",
    "K_OUT",
    "RF1",
    "RF0",
    "M22A",
    "P21A",
    "P21B",
    "ANT",
    "L",
    "C",
    "C_IN",
    "C_OUT",
    "RA7",
    "RG14",
]


def run(job, ant_only=False):
    i, n, a, b = job
    r = Rig((a, b))
    m = r.m
    m.ee[156] = (
        61
        if i == 6
        else 100
        if i == 25
        else 46
        if i in (2, 8)
        else 25
        if i in (3, 20, 21, 22, 23)
        else 255
    )
    base = 0x8001 if i == 24 else 0x8100
    m.ee[base : base + 40] = bytes([0x21, 0]) * 20
    for slot in range(55, 120 if ant_only else 83):
        for offset in (0, 1024):
            at = 0x10400 + slot * 3 + offset
            m.ee[at : at + 3] = bytes(
                [
                    slot + 10 * int(ant_only and bool(offset)),
                    slot + 100 + 10 * int(ant_only and bool(offset)),
                    0,
                ]
            )
    m.ee[0x80DF] = m.ee[0x80D9] = 0
    r.advance(1950)
    if not ant_only:
        r.press(13)
    r.advance(r.time + 500)
    q = r.plant = SimpleNamespace(khz=0, forward=False, drive=False)
    q.update = lambda rig: rig.board.inject(q)
    r.board.counter = True
    r.scope = Capture()
    r.scope.sample(r)
    rows = []
    channels = CHANNELS if ant_only else [*CHANNELS, "M21_index"]
    indices = {c: NAMES.index(c) for c in channels}
    phases = [
        ("key", 0, 160, 1),
        ("lock", 7140, 420, 1),
        ("adjacent", 7160, 520, 1),
        ("reverse", 7140, 520, 1),
        ("up", 14200, 620, 1),
        ("down", 7140, 620, 1),
        ("release", 0, 500, 0),
        ("ant2", 0, 650, 0),
        ("ant1", 0, 650, 0),
    ]
    for tag, f, duration, ptt in phases[-2:] if ant_only else phases:
        if tag.startswith("ant"):
            r.press(4)
        if ptt != r.ptt:
            r.setptt(ptt)
        q.khz = f
        q.forward = q.drive = bool(f)
        m.adc[0] = m.adc[2] = 250 if f else 0
        start = r.time
        last = r.scope.rows[-1]
        initial = {c: last[NAMES.index(c)] for c in channels}
        r.advance(start + duration)
        events = []
        spi = 0
        for row in r.scope.rows:
            if row[0] <= start:
                continue
            spi += row[14]
            changes = {c: row[j] for c, j in indices.items() if row[j] != last[j]}
            if changes:
                events.append([row[0] - start, changes])
            last = row
        rows.append(
            {
                "phase": tag,
                "ms": duration,
                "khz": f,
                "initial": initial,
                "edges": events,
                "spi": spi,
                "lcd": m.screen()[-1].strip(),
            }
        )
    print(i, [(x["phase"], len(x["edges"])) for x in rows], rows[-1]["lcd"], flush=True)
    return {"id": i, "file": n, "phases": rows}


def antennas(job):
    return run(job, True)


if __name__ == "__main__":
    import sys

    if "--antenna-only" in sys.argv and "--rf-only" in sys.argv:
        raise SystemExit("Choose one suite or omit both flags")
    failed = False
    for label, func in [("switching", run), ("antenna", antennas)]:
        if "--antenna-only" in sys.argv and func == run:
            continue
        if "--rf-only" in sys.argv and func == antennas:
            continue
        with ProcessPoolExecutor(5) as pool:
            results = list(pool.map(func, jobs()))
        list(summarize(results))
        path = Path(f"{label}-trial.jsonl")
        path.write_text("".join(json.dumps(x) + "\n" for x in results))
        errors = list(
            compare(load_rows(REFERENCE.with_name(f"{label}-28.jsonl")), results)
        )
        print("Compared", label, len(results), "builds,", len(errors), "differences")
        for error in errors[:30]:
            print(error)
        failed |= bool(errors)
    raise SystemExit(int(failed))
