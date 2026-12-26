"""Repeatable two-chip benchmark. No network or hardware. Private package stays local."""

import argparse
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
from time import perf_counter
from lab import Rig
from flash import profile
from continuous import PC
from unicorn.mips_const import UC_MIPS_REG_0, UC_MIPS_REG_HI, UC_MIPS_REG_LO


def digest(*values):
    h = hashlib.sha256()
    for v in values:
        data = v if isinstance(v, (bytes, bytearray)) else repr(v).encode()
        h.update(len(data).to_bytes(8, "little"))
        h.update(data)
    return h.hexdigest()


def snapshot(r):
    result = dict(spi=digest(list(r.trace), r.n, r.lost, r.stats), time=r.time)
    for name, c in zip(("main", "peer"), (r.m, r.p)):
        regs = [
            c.u.reg_read(i)
            for i in [
                PC,
                UC_MIPS_REG_HI,
                UC_MIPS_REG_LO,
                *range(UC_MIPS_REG_0, UC_MIPS_REG_0 + 32),
            ]
        ]
        result[name] = dict(
            cpu=digest(
                regs, c.cp, c.irqs, c.last, c.budget, sorted(c.seen), c.visits, c.events
            ),
            ram=digest(c.u.mem_read(0, 65536)),
            io=digest(
                c.u.mem_read(0x1F800000, 0x100000),
                c.lines,
                c.port,
                c.samples,
                c.watchdog,
                c.recent,
            ),
            display=digest(c.lcd, c.led),
            eeprom=digest(c.ee, c.changes, c.eeops),
            uart=digest(c.rx, c.tx),
        )
    return result


def run(path, profile_standby=False, cores=None):
    r = Rig(path)
    spec = profile(path.read_bytes())
    if spec and spec["id"] == 0:
        r.m.ee[0x8029] = 7
    if spec and "fixture_identity" in spec:
        r.m.ee[156] = spec["fixture_identity"]
    print("backend", getattr(r.m, "backend", "python"), flush=True)
    with r.cores(cores == "parallel") if cores else nullcontext():
        return measure(r, profile_standby)


def measure(r, profile_standby):
    report = {}
    elapsed = 0.0
    for phase, ms, cmd in [
        ("boot", 2100, None),
        ("standby", 1000, None),
        ("status", 100, 0x90),
        ("lcd", 250, 0x80),
        ("band+", 400, 3),
        ("band-", 400, 2),
        ("antenna", 400, 4),
        ("spi loss", 75, None),
        ("recovery", 275, None),
    ]:
        if phase == "spi loss":
            r.link = False
        if phase == "recovery":
            r.link = True
        if cmd:
            r.send(bytes((85, 85, 85, 1, cmd, cmd)))
        end = r.time + ms
        if profile_standby and phase == "standby":
            import cProfile, pstats

            profiler = cProfile.Profile()
            profiler.runcall(r.advance, r.time + 450)
            pstats.Stats(profiler).strip_dirs().sort_stats("time").print_stats(25)
            return
        start = perf_counter()
        r.advance(end)
        wall = perf_counter() - start
        elapsed += wall
        print(
            f"{phase:10} {ms:4} guest ms {wall:7.3f} host s {ms / 1000 / wall:5.2f}x real time",
            r.n,
            r.m.screen()[-1],
            flush=True,
        )
        report[phase] = snapshot(r)
    print(
        f"Total {r.time} simulated ms in {elapsed:.3f} host seconds ({r.time / 1000 / elapsed:.3f}x)"
    )
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path)
    p.add_argument("--save", type=Path)
    p.add_argument("--compare", type=Path)
    p.add_argument(
        "--profile",
        action="store_true",
        help="profile the first 450 ms after the boot phase",
    )
    p.add_argument("--cores", choices=("serial", "parallel"), help="native C processor loop")
    a = p.parse_args()
    if a.cores:
        import os
        os.environ["SPE_FAST"] = "native"
    if a.profile and (a.save or a.compare):
        p.error("Profile and compare in separate runs")
    actual = run(a.package, a.profile, a.cores)
    if a.compare:
        expected = json.loads(a.compare.read_text())
        if actual != expected:
            for phase, state in actual.items():
                for k, v in state.items():
                    if expected.get(phase, {}).get(k) != v:
                        print(
                            "Difference",
                            phase,
                            k,
                            [
                                f
                                for f in v
                                if expected.get(phase, {}).get(k, {}).get(f) != v[f]
                            ]
                            if isinstance(v, dict)
                            else "",
                        )
            raise SystemExit("MISMATCH")
        print("All checkpoints match")
    if a.save:
        a.save.write_text(json.dumps(actual, indent=2))
