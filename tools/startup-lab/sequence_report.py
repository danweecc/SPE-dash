"""Compare sampled edges to the versioned bench run, in virtual milliseconds."""

import argparse
import csv
import json
from pathlib import Path

from flash import catalog

ROOT = Path(__file__).parent
REFERENCE = ROOT / "switching-28.jsonl"
ROUTE = {"M21_index", "M22A", "ANT", "L", "C", "C_IN", "C_OUT"}


def load_rows(path):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
    if [(r["id"], r["file"]) for r in rows] != [
        (s["id"], s["name"]) for s in catalog()[:28]
    ]:
        raise ValueError("Expected catalogue IDs 0 to 27 with matching filenames")
    return rows


def compare(ref, trial, tolerance=0):
    if tolerance < 0 or not tolerance < float("inf"):
        raise ValueError("Invalid tolerance")
    for old, new in zip(ref, trial, strict=True):
        if (old["id"], old["file"]) != (new["id"], new["file"]):
            raise ValueError("Package mismatch")
        for a, b in zip(old["phases"], new["phases"], strict=True):
            prefix = f"{old['file']} {a['phase']}"
            for key in ["phase", "ms", "khz", "initial", "spi", "lcd"]:
                if a[key] != b[key]:
                    yield f"{prefix} {key} expected {a[key]}, got {b[key]}"
            if len(a["edges"]) != len(b["edges"]):
                yield f"{prefix} edge count {len(a['edges'])} -> {len(b['edges'])}"
            for j, ((t, values), (u, observed)) in enumerate(
                zip(a["edges"], b["edges"])
            ):
                if values != observed or abs(t - u) > tolerance:
                    yield f"{prefix} edge {j} expected {t} {values}, got {u} {observed}"


def transitions(p, key):
    return [(t, d[key]) for t, d in p["edges"] if key in d]


def interval(p, key, first, last):
    # Require an observed rising edge and falling edge in the same phase.
    rises = []
    for t, v in transitions(p, key):
        if v:
            rises.append(t)
        elif rises:
            begin = rises.pop()
            if first is not None:
                return (
                    "spans" if begin < first and t > last else "outside",
                    first - begin,
                    t - last,
                )
    return ("unresolved", None, None)


def summarize(rows):
    for build in rows:
        prev = None
        for p in build["phases"]:
            state = p["initial"].copy()
            if prev is not None and state != prev:
                raise ValueError("Discontinuous trace")
            time = 0
            route = []
            for t, values in p["edges"]:
                if (
                    not time < t <= p["ms"]
                    or not values
                    or any(state[k] == v for k, v in values.items())
                ):
                    raise ValueError("Invalid edge")
                time = t
                state.update(values)
                if ROUTE.intersection(values):
                    route.append(t)
            prev = state
            first, last = (route[0], route[-1]) if route else (None, None)
            row = {
                "id": build["id"],
                "file": build["file"],
                "phase": p["phase"],
                "khz": p["khz"],
                "first": first,
                "last": last,
            }
            for k in ["RF1", "RF0"]:
                row[k], row[k + "_lead"], row[k + "_tail"] = interval(p, k, first, last)
            for k in [
                "RF1",
                "RF0",
                "K_OUT",
                "M22A",
                "M21_index",
                "L",
                "C",
                "ANT",
                "P21A",
                "P21B",
                "RA7",
                "RG14",
            ]:
                row[k + "_edges"] = " ".join(f"{t:g}={v}" for t, v in transitions(p, k))
            row.update(end_ANT=state["ANT"], spi=p["spi"], lcd=p["lcd"])
            yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--antenna", action="store_true")
    parser.add_argument("--tolerance", type=float, default=0)
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    ref = REFERENCE.with_name("antenna-28.jsonl") if args.antenna else REFERENCE
    rows = load_rows(args.trial)
    report = list(summarize(rows))
    if args.csv:
        if args.csv.resolve() in {
            REFERENCE.resolve(),
            REFERENCE.with_name("antenna-28.jsonl").resolve(),
            args.trial.resolve(),
        }:
            parser.error("CSV must be separate from input")
        with args.csv.open("w", newline="") as out:
            writer = csv.DictWriter(out, report[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(report)
    errors = list(compare(load_rows(ref), rows, args.tolerance))
    print(len(report), "phases,", len(errors), "differences")
    for error in errors[:30]:
        print(error)
    raise SystemExit(bool(errors))
