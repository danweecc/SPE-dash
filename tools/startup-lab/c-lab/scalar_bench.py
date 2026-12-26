"""Compare virtual PIC32 pairs. The new guest never receives the load impedance."""

import csv
import sys
from concurrent.futures import ProcessPoolExecutor
from ctypes import c_int32
from types import SimpleNamespace

from run import SIM, Bench, build

# isort: split
from plant import counts, gamma, network, swr
from reference_tune import Sweep, configure, inputs


def replay(task):
    f, z, profile = task
    b = Bench()
    b.scope = None
    b.freq(f)
    b.m.c.put(SIM + 28, 1)
    b.setptt(True)
    q = SimpleNamespace(network=network)
    configure(q, profile)
    direct, reflected = counts(z, 10)
    b.m.adc[2], b.m.adc[3] = direct, round(reflected / 1.11)
    steps = []
    start = None
    for tick in range(8000):
        state = b.m.c.get(SIM + 32)
        if state == 2 or b.m.report()["fault"]:
            break
        if state:
            if start is None:
                start = tick
            d = b.m.i2c.decode()
            assert d["C_IN"] + d["C_OUT"] == 1
            p = (d["L"], d["C"], d["C_IN"])
            if not steps or p != steps[-1]:
                steps.append(p)
                seen = q.network(f, z, *p)
            b.m.adc[0], b.m.adc[1] = q.detector.sample(10, gamma(seen), 0.5)
        b.advance(18000, True)
        assert not (b.m.c.get(0x118) or b.p.c.get(0x118))
    assert start is not None and tick < 7999
    ok = state == 2
    if ok:
        l, c, s = steps[-1]
        assert list(b.m.ee[0x300:0x303]) == [l, c & 255, (c >> 8) | (s << 6)]
        assert not b.p.report()["fault"]
    else:
        assert not b.m.changes
    return {
        "kHz": f,
        "profile": profile,
        "fault": b.m.report()["fault"],
        "guest_ms": (tick - start) * 0.5,
        "est_R": b.m.c.get(SIM + 48) / 20,
        "est_X": c_int32(b.m.c.get(SIM + 64)).value / 20,
        "reads": b.m.c.get(SIM + 80),
        "guest_changes": len(steps) - 1,
        "guest_writes": len(b.m.changes),
        "guest_swr": round(swr(seen), 4) if ok else "",
        "L": steps[-1][0],
        "C": steps[-1][1],
        "side": steps[-1][2],
    }


if __name__ == "__main__":
    build()
    with open(sys.argv[2]) as stream:
        originals = {
            (int(row["kHz"]), row["profile"]): row for row in csv.DictReader(stream)
        }
    tasks = list(inputs(Sweep(sys.argv[1])))
    with ProcessPoolExecutor(5) as pool, open(sys.argv[3], "x", newline="") as out:
        writer = None
        for (f, z, profile), row in zip(tasks, pool.map(replay, tasks), strict=True):
            original = originals[f, profile]
            assert (float(original["R"]), float(original["X"])) == (
                round(z.real, 4),
                round(z.imag, 4),
            )
            row.update(
                spe_swr=original["final_SWR"],
                spe_ms=original["stop_ms"],
                spe_active_ms=float(original["stop_ms"]) - float(original["first_ms"]),
                spe_changes=original["transitions"],
                spe_state=original["exit_state"],
            )
            if writer is None:
                writer = csv.DictWriter(out, fieldnames=row, lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
            out.flush()
            print(f, profile, row["guest_swr"], row["fault"], flush=True)
