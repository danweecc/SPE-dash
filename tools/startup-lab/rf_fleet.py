"""Distribute closed-loop stock RF tests. Results include sampled impedances. Packages and sweep files stay local."""

import argparse
import csv
import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from core_matrix import jobs
from detector import PROFILES, Detector
from flash import catalog
from fleet import plan
from paired_atu import ready, run
from sweep import Sweep


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stock(task):
    i, host, path, frequency, load, profile, seed = task
    (job,) = jobs(path)
    r = ready(job).restore()
    r.plant.detector = Detector(seed, *PROFILES[profile])
    with r.cores():
        info = run(SimpleNamespace(restore=lambda: r), frequency, load, limit=60000)
    return {
        "id": i,
        "host": host,
        "build": job[1],
        "profile": profile,
        "seed": seed,
        **info,
    }


def verify(row, spec):
    i, h, (name, f, profile, seed) = spec
    if (
        row["id"],
        row["host"],
        row["build"],
        row["kHz"],
        row["profile"],
        row["seed"],
    ) != (i, h, name, f, profile, seed):
        raise ValueError(f"mismatched job {i}")


def main():
    os.environ["SPE_FAST"] = "native"
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    s = p.add_subparsers(dest="cmd", required=True)
    c = s.add_parser("plan")
    c.add_argument("sweep", type=Path)
    c.add_argument("hosts", nargs="+")
    c.add_argument("--khz", type=int, nargs="+", default=[14050])
    c.add_argument("--seeds", type=int, nargs="+", default=[701])
    c.add_argument("--profiles", choices=PROFILES, nargs="+", default=list(PROFILES))
    c.add_argument("--only", nargs="+", choices=[j["name"] for j in catalog()])
    w = s.add_parser("work")
    w.add_argument("host")
    w.add_argument("library", type=Path)
    w.add_argument("sweep", type=Path)
    w.add_argument("--workers", type=int, choices=range(1, 33))
    s.add_parser("merge")
    a = p.parse_args()
    root = a.directory
    manifest = root / "rf-plan.json"
    names = [j["name"] for j in catalog()]
    if a.cmd == "plan":
        hosts = {h: int(n) for h, n in (v.split("=") for v in a.hosts)}
        if len(hosts) != len(a.hosts) or any(not 1 <= n <= 32 for n in hosts.values()):
            p.error("invalid host")
        tasks = [
            (name, f, profile, seed)
            for seed in a.seeds
            for profile in a.profiles
            for f in a.khz
            for name in (a.only or names)
        ]
        root.mkdir(parents=True)
        manifest.write_text(
            json.dumps({"sweep": fingerprint(a.sweep), "hosts": hosts, "jobs": tasks})
        )
        return
    data = json.loads(manifest.read_text())
    hosts = data["hosts"]
    if not hosts or not all(1 <= n <= 32 for n in hosts.values()):
        p.error("invalid worker count")
    specs = plan(hosts, data["jobs"], 1)

    def target(i):
        return root / f"rf-{i:06}.json"

    if a.cmd == "work":
        if fingerprint(a.sweep) != data["sweep"] or a.host not in hosts:
            p.error("unexpected sweep or host")
        sweep = Sweep(a.sweep)
        files = (
            {f.name: f for f in a.library.rglob("*.pk?")}
            if a.library.is_dir()
            else {a.library.name: a.library}
        )
        tasks = []
        for i, h, (n, f, profile, seed) in specs:
            if h != a.host:
                continue
            if n not in names or profile not in PROFILES:
                p.error("invalid trial")
            if target(i).exists():
                verify(json.loads(target(i).read_text()), specs[i])
                continue
            tasks.append((i, h, files[n], f, sweep.impedance(f), profile, seed))
        with ProcessPoolExecutor(a.workers or hosts[a.host]) as pool:
            for row in pool.map(stock, tasks):
                i = row["id"]
                verify(row, specs[i])
                path = target(i)
                tmp = path.with_suffix(".part")
                tmp.write_text(json.dumps(row))
                tmp.replace(path)
                print(i, row["build"], row["profile"], row["stop_ms"], flush=True)
        return
    rows = []
    for spec in specs:
        row = json.loads(target(spec[0]).read_text())
        verify(row, spec)
        rows.append(row)
    with (root / "rf.csv").open("x", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
