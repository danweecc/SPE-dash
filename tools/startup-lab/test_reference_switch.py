"""Replay paired firmware traces without any firmware or device access."""

import csv
from collections import Counter
from itertools import groupby

from reference_switch import Controller, Target, Timing, residual_power


def rows(name):
    with open(name, newline="") as f:
        yield from csv.DictReader(f)


def events(row):
    for item in row["events"].split():
        t, change = item.split(":")
        k, v = change.split("=")
        yield float(t), k, int(v)


def slot(n):
    return Target(1, 0, n, n + 100)


def replay():
    stock = {(r["file"], int(r["dwell"])): r for r in rows("switch-recall.csv")}
    for (file, dwell), stages in groupby(
        rows("switch-isolated.csv"), lambda r: (r["file"], int(r["dwell"]))
    ):
        s = {r["stage"]: r for r in stages}
        offset = int(s["lock"]["slot"])
        first = slot(offset)
        requests = {}
        for name, start in [("excursion", 0), ("return", dwell)]:
            for t, k, v in events(s[name]):
                if k == "row":
                    assert v in (60, 61, 80, 81)
                    requests[t + start] = slot(v - 20 if v >= 80 else v)
        orig = stock[file, dwell]
        assert offset == 60
        result = []
        for delay in [5, 180]:
            ref = Controller(first, Timing(delay, delay))
            for tick in range(2 * (dwell + 2000) + 1):
                now = tick / 2
                ref.tick(now, requests.get(now))
                if not ref.inhibited:
                    assert ref.ack == ref.generation and ref.done == ref.want
            assert not ref.inhibited and ref.done == slot(int(s["return"]["slot"]))
            result.extend(
                [
                    ref.done.l,
                    ref.done.c,
                    ref.history[-1][0] - max(requests) if requests else "",
                ]
            )
        yield [
            file,
            dwell,
            " ".join(f"{t}:{v.l}" for t, v in requests.items()),
            orig["last_L"],
            orig["last_C_low"],
            orig["stale_after_2000"],
            *result,
        ]


def evidence():
    for file, stages in groupby(rows("switch-times.csv"), lambda r: r["file"]):
        old = {}
        for r in stages:
            changes = []
            kout = []
            for t, k, v in events(r):
                if k not in ("M20A", "M20B", "M21A", "M21B", "M22A"):
                    continue
                diff = old.get(k, v) ^ v
                old[k] = v
                if k == "M21A":
                    if diff & 128:
                        kout.append(f"{t}={v >> 7}")
                    diff &= 127
                if diff:
                    changes.append((t, k))
            if r["stage"] == "key":
                continue
            metrics = []
            for signal in ("MF1", "PF0"):
                edges = [(t, v) for t, k, v in events(r) if k == signal]
                if changes and [v for t, v in edges] == [1, 0]:
                    lead = changes[0][0] - edges[0][0]
                    tail = edges[1][0] - changes[-1][0]
                    metrics.extend(
                        [
                            lead,
                            tail,
                            "spans"
                            if min(lead, tail) > 0
                            else "outside"
                            if min(lead, tail) < 0
                            else "same_tick",
                        ]
                    )
                else:
                    metrics.extend(["", "", "unresolved"])
            yield [
                file,
                r["stage"],
                " ".join(f"{t}:{k}" for t, k in changes),
                " ".join(kout),
                *metrics,
            ]


def tests():
    a, b, c = slot(60), Target(2, 3, 61, 161, 1), Target(4, 5, 62, 162)
    for tau, expected in [(1, 20), (5, 39), (20, 108), (100, 476)]:
        x = Controller(a, Timing(5, 5))
        for t in range(501):
            x.tick(t, slot(61), quiet=residual_power(t, tau) <= 0.01)
            if not x.inhibited:
                break
        assert x.done == slot(61) and t == expected
    x = Controller(a)
    for t in range(501):
        x.tick(t, b, quiet=residual_power(t, 1, 0.02) <= 0.01)
    assert x.state == "fault" and not x.rack.history
    for at in range(45):
        x = Controller(a, Timing(5, 3, 2))
        x.tick(0, b)
        for t in range(100):
            x.tick(t, c if t == at else None)
            if not x.inhibited:
                assert x.done == (c if t >= at else b)
        assert x.ack == 2 and x.done == c
    for mode in ["timeout", "stuck", "loss", "external"]:
        x = Controller(a)
        if mode == "stuck":
            x.rack.stuck.add("F1")
        for t in range(510):
            x.tick(
                t,
                b,
                quiet=mode != "timeout" and not (mode == "loss" and t == 11),
                fault=mode == "external" and t == 12,
            )
            assert x.inhibited
        assert x.state == "fault"


if __name__ == "__main__":
    tests()
    trials = list(replay())
    assert len(trials) == 30 and len({r[0] for r in trials}) == 25
    assert sum(int(r[5]) for r in trials) == 10
    assert sum(int(r[5]) for r in trials if r[1] == 160) == 8
    assert all((r[6], r[7]) == (r[9], r[10]) == (60, 160) for r in trials)
    guards = list(evidence())
    assert len(guards) == 200
    assert sum(r[1] == "adjacent" and r[6] == "spans" for r in guards) == 15
    for path, header, data in [
        (
            "reference-replay.csv",
            "file dwell qualified_ms_slot stock_L stock_C stock_stale ref5_L ref5_C ref5_ms ref180_L ref180_C ref180_ms",
            trials,
        ),
        (
            "switch-guards.csv",
            "file stage changed_ports K_OUT RF1_lead RF1_tail RF1 PF0_lead PF0_tail PF0",
            guards,
        ),
    ]:
        with open(path, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(header.split())
            w.writerows(data)
        print(path, len(data))
    for stage, rs in groupby(sorted(data, key=lambda r: r[1]), lambda r: r[1]):
        print(stage, Counter((r[6], r[9]) for r in rs))
