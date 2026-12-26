"""Compare changes in simulated commands. This is not a hardware timing specification."""

import csv

import sys
from pathlib import Path
sys.path.insert(1,str(Path(__file__).resolve().parent.parent))

from scope import NAMES
from sequence_report import REFERENCE, load_rows, summarize

from run import ROOT, Bench, build


def measure(b, ms):
    start = b.time
    prev = dict(zip(NAMES, b.scope.rows[-1], strict=True))
    edges = []
    b.run(ms)
    for sample in b.scope.rows:
        if sample[0] <= start:
            continue
        now = dict(zip(NAMES, sample, strict=True))
        for k in ("M22A", "M21_index", "ANT", "L", "C", "C_IN", "C_OUT"):
            if now[k] != prev[k]:
                if now["RF1"] != 1 or now["RF0"] != int(b.model != "2k"):
                    raise RuntimeError(f"{b.model} changed {k} outside inhibit")
                edges.append((now["ms"] - start, k, now[k]))
        prev = now
    if not edges:
        raise RuntimeError("No route change")
    return edges


def capture(model):
    b = Bench(model)
    b.run(80)
    b.enable(True)
    b.setptt(1)
    b.run(10)
    trial = {}
    for name, f in [
        ("adjacent", 7160),
        ("reverse", 7140),
        ("up", 14200),
        ("down", 7140),
    ]:
        b.freq(f)
        trial[name] = measure(b, 80)
        if b.m.state != "TX":
            raise RuntimeError(b.m.report())
    b = Bench(model)
    b.run(80)
    for tag in ("ant2", "ant1"):
        b.key(4)
        trial[tag] = measure(b, 80)
        b.key(0)
        b.run(2)
    return trial


def report():
    trials = {k: capture(k) for k in ("small", "2k", "1k-taurus")}
    for suite in (REFERENCE, REFERENCE.with_name("antenna-28.jsonl")):
        for row in summarize(load_rows(suite)):
            model = (
                "2k"
                if row["file"].endswith("pk1")
                else "1k-taurus"
                if row["id"] == 25
                else "small"
            )
            phase = row["phase"]
            if phase not in trials[model] or (
                suite == REFERENCE and phase.startswith("ant")
            ):
                continue
            edges = trials[model][phase]
            yield {
                "id": row["id"],
                "file": row["file"],
                "profile": model,
                "phase": phase,
                "spe_first": row["first"],
                "spe_last": row["last"],
                "guest_first": edges[0][0],
                "guest_last": edges[-1][0],
                "guest_minus_spe_last": edges[-1][0] - row["last"],
                "guest_edges": " ".join(f"{t:g}:{k}={v}" for t, k, v in edges),
                "spe_edges": " ".join(
                    k + "=" + row[k + "_edges"]
                    for k in ("M22A", "M21_index", "ANT", "L", "C")
                    if row[k + "_edges"]
                ),
            }


if __name__ == "__main__":
    build()
    rows = list(report())
    if len(rows) != 168:
        raise RuntimeError("Incomplete reference set")
    with (ROOT / "comparison.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(len(rows), "profile comparisons against saved SPE phases")
