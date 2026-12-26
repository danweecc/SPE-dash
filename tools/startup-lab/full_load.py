"""Full-load offline trial for the June 2026 1.3K-FA V3 fixture."""

from pathlib import Path
import argparse, time
from timeline import fresh, Recording
from scope import Capture
from flash import profile


def run(path, save=None, bridge=None, stats=None):
    if profile(path.read_bytes())["id"] != 7:
        raise ValueError("Use 08_06_26_A_V3.pk2")
    r = fresh(path, {"tuner": True})
    rec = Recording(r, path, {"tuner": True})
    r.advance(2100)
    if bridge:
        print("Waiting for local SPE-dash LAB2 on 17332", flush=True)
        while bridge.mode != "clock":
            bridge.poll(r)
            time.sleep(0.001)
        for _ in range(3000):
            bridge.poll(r)
            r.step()
        if bridge.mode != "clock":
            raise RuntimeError("Lost dashboard")
    r.scope = Capture()
    rec.input("load", [[7000, 0.22, 0.14], [7200, 0.39, 0.04]], 7140, 10)
    rec.input("key", [9], 125)
    for _ in range(1000):
        if bridge:
            bridge.poll(r)
        r.step()
    print(r.m.screen())
    rec.input("ptt", 1)
    states = set()
    tuning = set()
    peak = 0
    start = r.time
    n = r.n
    length = len(r.m.tx[1])
    if stats:
        import cProfile
        profiler = cProfile.Profile()
        profiler.enable()
    t = time.perf_counter()
    while r.time < start + 4000:
        ms = r.time - start
        if ms == 3000:
            rec.input("rf", 7150, 10, True)
        if bridge:
            bridge.poll(r)
            if bridge.mode != "clock":
                raise RuntimeError("Lost dashboard")
        elif ms % 100 == 0:
            rec.input("uart", 1, False, "555555019090")
        if not bridge and ms % 300 == 50:
            rec.input("uart", 1, False, "555555018080")
        r.step()
        peak = max(peak, r.plant.forward)
        states.add(r.plant.lc)
        if ms < 3000:
            tuning.add(r.plant.lc)
    wall = time.perf_counter() - t
    if stats:
        profiler.disable()
        profiler.dump_stats(str(stats))
        print("Profiled run, ignore throughput")
    print(r.m.screen())
    print(
        "host",
        round(wall, 3),
        "rate",
        round(4 / wall, 3),
        "SPI",
        r.n - n,
        "UART bytes",
        len(r.m.tx[1]) - length,
        "peak W",
        peak,
        "L/C states",
        len(states),
        "scope",
        len(r.scope.rows),
        "temperature",
        r.plant.temp,
        "counter",
        r.board.divider.windows[-1:],
    )
    if bridge:
        bridge.drop()
    rec.input("ptt", 0)
    rec.input("fault", "RD9 low", True)
    rec.input("link", False)
    r.advance(r.time + 30)
    rec.input("fault", "RD9 low", False)
    rec.input("link", True)
    r.advance(r.time + 250)
    if save:
        rec.save(save)
    print("L/C states before frequency change", len(tuning))
    if (
        peak == 0
        or len(tuning) < 2
        or not r.board.divider.windows
        or len(r.m.tx[1]) == length
    ):
        raise AssertionError("RF, counter, UART or tuner inactive")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path)
    p.add_argument("--save", type=Path)
    p.add_argument(
        "--dashboard",
        action="store_true",
        help="wait for a real LAB2 client instead of scripted serial polls",
    )
    p.add_argument("--profile", type=Path, help="write cProfile data for the four-second RF interval")
    a = p.parse_args()
    if a.profile and a.profile.exists():
        p.error("Choose a new profile filename")
    if a.dashboard:
        from bridge import Bridge

        bridge = Bridge(17332)
        try:
            run(a.package, a.save, bridge, a.profile)
        finally:
            bridge.close()
    else:
        run(a.package, a.save, stats=a.profile)
