"""Simulated board inputs and deterministic offline replay. No host device access."""

import argparse
import json
import time
from pathlib import Path
from flash import digest, profile
from lab import Rig
from speed_check import snapshot, digest as fingerprint


class Pacer:
    """Deadlines are relative to one monotonic epoch, without accumulating sleep drift."""

    def __init__(self, ms, clock=time.perf_counter):
        self.clock = clock
        self.origin = clock() - ms / 1000

    def lead(self, ms):
        return self.origin + ms / 1000 - self.clock()

    def wait(self, ms):
        delay = self.lead(ms)
        if delay > 0:
            time.sleep(delay)


def fresh(path, options):
    spec = profile(path.read_bytes())
    if not spec:
        raise ValueError("Use a catalogued package")
    r = Rig(path)
    if "fixture_identity" in spec:
        r.m.ee[156] = spec["fixture_identity"]
    if options.get("tuner"):
        # Same synthetic starting memory as tune_windows.py, restricted to the April/June V3 pair.
        if spec["id"] not in (1, 7):
            raise ValueError("Tuner fixture requires April or June 2026 V3 PK2")
        m = r.m
        m.ee[0x8100:0x8128] = bytes([1, 0]) * 20
        m.ee[0x80DF] = m.ee[0x80D9] = 0
        m.ee[0x104B4:0x104BA] = bytes([4, 22, 0, 12, 90, 0])
    if options.get("cat_none"):
        if spec["id"] != 0:
            raise ValueError("CAT NONE fixture is for build 0")
        r.m.ee[0x8029] = 7
    if options.get("power") or options.get("start_off"):
        r.board.mode(True)
    if options.get("start_off"):
        r.board.off()
    return r


def result(r):
    s = snapshot(r)
    s["inputs"] = fingerprint(
        r.ptt, r.link, r.io.level, sorted(r.board.faults), r.board.live
    )
    if r.plant:
        q = r.plant
        s["plant"] = fingerprint(
            q.temp,
            q.forward,
            q.lc,
            q.khz,
            q.load,
            q.fans.edges if q.fans else None,
            r.board.divider.windows,
        )
    return s


def apply(r, op, *args):
    if op == "uart":
        channel, peer, data = args
        r.send(bytes.fromhex(data), channel, peer)
    elif op == "line":
        r.io.set(*args)
    elif op == "key":
        r.press_contacts(args[0], args[1])
    elif op == "ptt":
        r.setptt(*args)
    elif op == "link":
        r.link = bool(args[0])
    elif op == "fault":
        name, on = args
        (r.board.faults.add if on else r.board.faults.discard)(name)
    elif op == "load":
        from plant import Plant, Drive
        from feedback import Fans
        from sweep import Sweep

        samples, khz, power = args
        q = r.plant = Plant()
        q.fans = Fans()
        q.drive = Drive(1, khz, power, 0, True)
        q.loads.follow = True
        # Inline reflection samples keep replays independent of external files.
        s = Sweep.__new__(Sweep)
        s.freq = [x[0] for x in samples]
        s.values = [complex(x[1], x[2]) for x in samples]
        if not s.freq or s.freq != sorted(set(s.freq)):
            raise ValueError("Expected increasing kHz")
        q.loads.profiles[1] = s
        r.board.counter = r.board.gated = True
    elif op == "rf":
        r.plant.drive.khz, r.plant.drive.power, r.plant.drive.enabled = args
        r.plant.drive.__post_init__()
    else:
        raise ValueError(f"Unknown board stimulus {op}")


class Recording:
    def __init__(self, r, path, options):
        self.r = r
        self.events = []
        self.meta = dict(
            format=1,
            package=digest(path.read_bytes()),
            options=options,
            events=self.events,
        )
        send, line = r.send, r.io.set

        def uart(packet, ch=1, peer=False):
            self.events.append([r.time, "uart", ch, bool(peer), bytes(packet).hex()])
            send(packet, ch, peer)

        def control(i, value, ticks=0):
            self.events.append([r.time, "line", i, bool(value), ticks])
            line(i, value, ticks)

        r.send = uart
        r.io.set = control

    def input(self, op, *args):
        if op not in ("uart", "line"):
            self.events.append([self.r.time, op, *args])
        apply(self.r, op, *args)

    def save(self, out):
        self.meta.update(end=self.r.time, expected=result(self.r))
        with Path(out).open("x", encoding="utf8") as f:
            json.dump(self.meta, f, indent=1)


def replay(path, record, other=False):
    data = json.loads(Path(record).read_text(encoding="utf8"))
    if data["format"] != 1:
        raise ValueError("Unknown recording format")
    same = data["package"] == digest(path.read_bytes())
    if not same and not other:
        raise ValueError("Different firmware. Use --other to compare intentionally.")
    options = dict(data["options"])
    if not same:
        options.pop("cat_none", None)
        print(
            "Comparing another firmware. Using its fixture identity and CAT defaults."
        )
    r = fresh(path, options)

    def advance(ms):
        if (
            not isinstance(ms, (float, int))
            or not r.time <= ms <= data["end"]
            or ms % 0.5 != 0
        ):
            raise ValueError("Use ordered half-millisecond timestamps")
        r.advance(ms)

    for ms, op, *args in data["events"]:
        advance(ms)
        apply(r, op, *args)
    advance(data["end"])
    end = result(r)
    differences = []
    for key, v in end.items():
        if isinstance(v, dict):
            differences.extend(
                key + "." + k for k, x in v.items() if x != data["expected"][key][k]
            )
        elif data["expected"].get(key) != v:
            differences.append(key)
    print(len(data["events"]), "events", r.time, "ms", differences or "match")
    if same and differences:
        raise ValueError("Replay diverged")
    return r


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path)
    p.add_argument("recording", type=Path)
    p.add_argument(
        "--other",
        action="store_true",
        help="allow a different supported image and report differences",
    )
    a = p.parse_args()
    replay(a.package, a.recording, a.other)
