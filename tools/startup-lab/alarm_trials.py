"""Dual PIC32 alarm log regression. Only disposable virtual boards."""

from lab import Rig, picture
from fw import images, group, Path
from concurrent.futures import ProcessPoolExecutor, as_completed
import json


def run(job):
    i, n, a, b, out, fault = job
    r = Rig((a, b))
    m = r.m
    if i == 6:
        m.ee[156] = 61
    if i in (8, 2):
        m.ee[156] = 46
    if i in (3, 20, 21, 22, 23):
        m.ee[156] = 25
    m.ee[0x48:0x4C] = bytes(4)
    record = dict(i=i, file=n, steps=[])

    def press(k, t, hold=None):
        if isinstance(k, list):
            r.press_contacts(k, hold)
        else:
            r.press(k, hold=hold)
        r.advance(r.time + t)

    def capture(tag):
        (out / f"{i:02}-{tag}.ppm").write_bytes(picture(m))
        record["steps"].append([tag, r.time, m.screen(), len(m.changes)])

    if fault:
        m.adc[5] = 75
        r.p.adc[1] = 500
    r.advance(1950)
    if fault:
        press(13, 550)
        r.setptt(1)
        r.advance(2650)
        r.board.faults.add("Drive trip")
        r.advance(4450)
        capture("warning")
        r.board.faults.clear()
        r.setptt(0)
        r.advance(5350)
        if "WARNING" in "".join(m.screen()):
            press(12, 1200)
        if not any("Standby" in line for line in m.screen()):
            press(13, 750)
    capture("boot")
    if i in (0, 1, 2, 6, 7, 8, 15, 16, 17, 18, 19, 22, 23):
        press([11, 7], 425, 255)
    for k in [17] + [16] * (7 if i in (9, 11, 24) else 8) + [17]:
        press(k, 365)
    capture("log")
    m.changes.clear()
    if not fault and i not in (11, 24):
        press([12, 6], 1400, 1230)
    capture("rows")
    record["hold"] = r.key_duration(12)
    press(12, 850, 125)
    capture("short")
    press(12, 1550)
    capture("long")
    if i not in (11, 24):
        press(12, 1550)
    capture("again")
    return record


def verify(records, fault=False):
    assert sorted(r["i"] for r in records) == ([5, 7, 12] if fault else list(range(25)))
    for r in records:
        i = r["i"]
        assert r["hold"] == (1150 if i in (4, 5, 9, 10) else 650)
        frames = {tag: screen for tag, t, screen, writes in r["steps"]}
        assert "ALARMS LOG" in frames["log"][0]
        assert frames["rows"] == frames["short"]
        assert r["steps"][-1][3] == 0
        assert ("OP Time:" in frames["long"][0]) == (i not in (11, 24))
        if i not in (11, 24):
            assert frames["again"] == frames["rows"], r["file"]
        if fault:
            assert "INPUT OVERDRIVING" in frames["log"][1]
            assert "1)P" in frames["long"][1]
            assert "BUFFER EMPTY" not in "".join(frames["log"])


if __name__ == "__main__":
    import argparse
    import sys

    if sys.argv[1:] == ["--verify"]:
        for name, fault in [("alarm-auto", False), ("alarm-faultlog", True)]:
            verify(
                list(map(json.loads, Path(name + ".jsonl").read_text().splitlines())),
                fault,
            )
        print("PASS 25 paired log trials and 3 firmware-recorded virtual alarms")
        sys.exit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("menu_lab")
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--fault",
        action="store_true",
        help="Inject one virtual drive fault on three builds instead of forcing ten empty slots",
    )
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    out = args.output
    out.mkdir(exist_ok=True, parents=True)
    jobs = [
        (i, n, group(p, 0), group(p, 1), out, args.fault)
        for i, n, p in images(args.menu_lab)
        if not args.fault or i in (5, 7, 12)
    ]
    with ProcessPoolExecutor(args.workers) as pool:
        records = [
            task.result() for task in as_completed(pool.submit(run, j) for j in jobs)
        ]
    records.sort(key=lambda r: r["i"])
    (out / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    verify(records, args.fault)
    print("PASS", len(records), "alarm log trials")
