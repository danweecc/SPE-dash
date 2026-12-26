"""Offline, deterministic sharding of startup trials over a shared directory."""

import argparse
import csv
import json
import os
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from core_matrix import jobs, state_hash, trial
from flash import catalog

BASE = Path(__file__).with_name("io-results.csv")


def plan(hosts, names, repeats):
    # Weighted round robin, interleaving hosts so small queues spread too.
    slots = [
        h for _, h in sorted((i / w, h) for h, w in hosts.items() for i in range(w))
    ]
    return [(i, slots[i % len(slots)], n) for i, n in enumerate(names * repeats)]


def run(task):
    i, host, source = task
    (job,) = jobs(source)
    state, wall, ms, spi, writes = trial(job, "serial")
    return {
        "id": i,
        "host": host,
        "build": job[1],
        "seconds": wall,
        "ms": ms,
        "spi": spi,
        "writes": writes,
        "state": state_hash(state),
    }


def check(result, spec, baseline):
    i, h, n = spec
    if (result["id"], result["host"], result["build"]) != (i, h, n) or result[
        "state"
    ] != baseline[n]:
        raise ValueError(f"Incorrect job or state for {i}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    sub = p.add_subparsers(dest="command", required=True)
    create = sub.add_parser("plan")
    create.add_argument("hosts", nargs="+", help="host=worker_count")
    create.add_argument("--build", choices=[j["name"] for j in catalog()])
    create.add_argument("--repeat", type=int, default=1)
    work = sub.add_parser("work")
    work.add_argument("host")
    work.add_argument("library", type=Path)
    work.add_argument("--workers", type=int, choices=range(1, 33))
    sub.add_parser("merge")
    a = p.parse_args()
    root = a.directory
    manifest = root / "plan.json"
    with BASE.open() as f:
        baseline = {r["build"]: r["state"] for r in csv.DictReader(f)}
    if a.command == "plan":
        hosts = {h: int(w) for h, w in (s.split("=") for s in a.hosts)}
        if (
            len(hosts) != len(a.hosts)
            or any(
                not re.fullmatch(r"[a-zA-Z0-9_-]+", h) or not 1 <= w <= 32
                for h, w in hosts.items()
            )
            or not 1 <= a.repeat <= 1000
        ):
            p.error("Use unique host labels, 1-32 workers and 1-1000 repeats")
        root.mkdir(parents=True, exist_ok=False)
        manifest.write_text(
            json.dumps(
                {
                    "hosts": hosts,
                    "names": [a.build] if a.build else list(baseline),
                    "repeats": a.repeat,
                }
            )
        )
        return
    config = json.loads(manifest.read_text())
    if (
        not config["hosts"]
        or not config["names"]
        or not 1 <= config["repeats"] <= 1000
        or not all(1 <= w <= 32 for w in config["hosts"].values())
        or not set(config["names"]) <= baseline.keys()
    ):
        p.error("Invalid plan")
    specs = plan(**config)

    def path(i):
        return root / f"trial-{i:05d}.json"

    if a.command == "work":
        os.environ["SPE_FAST"] = "native"
        if a.host not in config["hosts"]:
            p.error("Unknown host")
        files = (
            {f.name: f for f in a.library.rglob("*.pk?")}
            if a.library.is_dir()
            else {a.library.name: a.library}
        )
        tasks = []
        for i, h, n in specs:
            if h != a.host:
                continue
            if path(i).exists():
                check(json.loads(path(i).read_text()), specs[i], baseline)
                continue
            if n not in files:
                p.error(f"Missing local firmware {n}")
            tasks.append((i, h, files[n]))
        with ProcessPoolExecutor(a.workers or config["hosts"][a.host]) as pool:
            for row in pool.map(run, tasks):
                i = row["id"]
                check(row, specs[i], baseline)
                temp = path(i).with_suffix(".part")
                temp.write_text(json.dumps(row))
                temp.replace(path(i))
                print(i, row["build"], row["state"][:12], flush=True)
        return
    results = []
    for spec in specs:
        f = path(spec[0])
        if not f.is_file():
            p.error(f"Missing {f.name} assigned to {spec[1]}")
        row = json.loads(f.read_text())
        check(row, spec, baseline)
        results.append(row)
    with (root / "verified.csv").open("x", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    print(len(results), "trials verified")


if __name__ == "__main__":
    main()
