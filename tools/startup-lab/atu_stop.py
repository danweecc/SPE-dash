"""Shadow policy. Never changes a firmware search, relay or EEPROM."""

import argparse
import csv
from pathlib import Path

from plant import network, swr


class Plateau:
    """Finish one placement after two equal full paths with stable endpoints."""

    def __init__(self, epsilon=0.01, settle=40):
        self.epsilon = epsilon
        self.settle = settle
        self.last = None
        self.best = float("inf")

    def end(self, path, ratio, stable_ms):
        if not path or stable_ms < self.settle or not 1 <= ratio < float("inf"):
            self.last = None
            return False
        current = tuple(path)
        stop = (
            self.last is not None
            and current == self.last[0]
            and abs(ratio - self.last[1]) <= self.epsilon
            and self.best - self.epsilon <= ratio <= self.best + self.epsilon
        )
        self.last = (current, ratio)
        self.best = min(self.best, ratio)
        return stop


def estimate(info, trace, epsilon=0.01, settle=40):
    # State 7 holds the accepted endpoint. Count dwell up to its falling edge.
    # Each placement is analysed independently. Keep all placement handoffs.
    since = 0
    old = None
    previous = None
    path = []
    passes = {}
    moves = 0
    for t, state, relay in trace:
        relay = tuple(relay)
        if t < info["first_ms"]:
            continue
        if old == 7 and state != 7:
            l, c, inside, outside = previous
            if inside + outside != 1:
                return None
            side = inside
            ratio = swr(network(info["kHz"], complex(info["R"], info["X"]), l, c, side))
            passes.setdefault(side, []).append(
                (t, moves, tuple(path), ratio, t - since)
            )
            path = []
        if previous != relay:
            since = t
            if previous is not None:
                moves += 1
                path.append(relay)
            previous = relay
        old = state
    if not passes:
        return None
    saved = skipped = 0
    stops = []
    for rounds in passes.values():
        detector = Plateau(epsilon, settle)
        for i, (t, n, path, ratio, dwell) in enumerate(rounds):
            if detector.end(path, ratio, dwell):
                # Validation only. Reject estimates if the skipped suffix changes.
                if any(
                    r[2] != path or abs(r[3] - ratio) > epsilon or r[4] < settle
                    for r in rounds[i + 1 :]
                ):
                    return None
                saved += rounds[-1][0] - t
                skipped += rounds[-1][1] - n
                stops.append(i + 1)
                break
    return (
        " ".join(map(str, stops)),
        info["stop_ms"] - saved,
        info["transitions"] - skipped,
    )


def report(build, case, info, trace):
    row = {
        "build": build,
        "case": case,
        "exit": info["exit_state"],
        "stock_ms": info["stop_ms"],
        "stock_moves": info["transitions"],
        "stock_swr": info["final_SWR"],
    }
    for dwell in (20, 40, 50):
        result = None
        if (
            case in ("normal", "control")
            and info["exit_state"] == 9
            and info["first_ms"] is not None
        ):
            result = estimate(info, trace, settle=dwell)
        row[f"rounds_{dwell}"], row[f"ms_{dwell}"], row[f"moves_{dwell}"] = result or (
            "",
            "",
            "",
        )
    return row


if __name__ == "__main__":
    import json

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("traces", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    with a.output.open("x", newline="") as f:
        for i, file in enumerate(sorted(a.traces.glob("*.pk?-*.json"))):
            build, case = file.stem.split("-", 1)
            info, trace = json.loads(file.read_text())
            row = report(build, case, info, trace)
            if i == 0:
                w = csv.DictWriter(f, fieldnames=list(row))
                w.writeheader()
            w.writerow(row)
