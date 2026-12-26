"""Run a single loopback-only Startup Lab target without Tk."""

import argparse
import os
import time
from pathlib import Path
from bridge import Bridge
from timeline import Pacer, Recording, fresh
import signal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument(
        "--trace",
        action="store_true",
        help="print incoming bytes and LCD top/bottom rows",
    )
    parser.add_argument(
        "--power", action="store_true", help="enable the schematic wake model"
    )
    parser.add_argument(
        "--cat-none",
        action="store_true",
        help="seed CAT NONE on input 1 for 09_11_21_B_V3",
    )
    parser.add_argument(
        "--start-off",
        action="store_true",
        help="enable schematic wake and wait for a remote power pulse",
    )
    parser.add_argument(
        "--timing",
        action="store_true",
        help="report elapsed host time per simulated second while powered",
    )
    parser.add_argument(
        "--native",
        action="store_true",
        help="use the optional locally compiled block hook and mapped registers",
    )
    parser.add_argument(
        "--realtime",
        action="store_true",
        help="pace the guest at 1x without skipping slices",
    )
    parser.add_argument(
        "--record", type=Path, help="save a new LAB input recording on Ctrl+C"
    )
    parser.add_argument(
        "--until-ms", type=int, help="stop at this absolute simulated time"
    )
    args = parser.parse_args()
    if args.native:
        os.environ["SPE_FAST"] = "native"
    if args.record and args.record.exists():
        parser.error("Choose a new file for --record")
    opts = dict(cat_none=args.cat_none, power=args.power, start_off=args.start_off)
    r = fresh(args.package, opts)
    if args.until_ms is not None and args.until_ms < (1 if args.start_off else 2100):
        parser.error("--until-ms must allow time for the initial boot")
    rec = Recording(r, args.package, opts) if args.record else None
    pace = Pacer(r.time) if args.realtime else None
    origin = time.perf_counter()
    if not args.start_off:
        while r.time < 2100:
            r.step()
            if pace:
                pace.wait(r.time)
    if args.timing and not args.start_off:
        print(
            f"Boot sample {r.time / 1000:.2f} simulated s, {time.perf_counter() - origin:.2f} host s",
            flush=True,
        )
    original = r.send

    def send(data):
        print(
            r.time,
            data.hex(),
            r.m.screen()[0].strip(),
            r.m.screen()[-1].strip(),
            flush=True,
        )
        original(data)

    if args.trace:
        r.send = send
        note = r.note

        def traced_note(message):
            if message.startswith(("DTR ", "RTS ")):
                print(r.time, message, flush=True)
            note(message)

        r.note = traced_note
    bridge = Bridge(17332)
    print("Startup Lab at 127.0.0.1:17332", r.m.screen()[-1], flush=True)
    start = time.perf_counter()
    guest = r.time
    stopping = False

    def request_stop(*_):
        nonlocal stopping
        stopping = True

    old = signal.signal(signal.SIGINT, request_stop)
    try:
        while not stopping and (args.until_ms is None or r.time < args.until_ms):
            bridge.poll(r)
            r.step()
            if pace:
                pace.wait(r.time)
            if not r.board.live:
                if not pace:
                    time.sleep(0.0005)
                if args.timing:
                    start, guest = time.perf_counter(), r.time
            elif args.timing and r.time - guest >= 1000:
                end = time.perf_counter()
                print(
                    f"{r.time / 1000:.3f} simulated s, {(end - start) * 1000 / (r.time - guest):.2f} host s per simulated s",
                    flush=True,
                )
                start, guest = end, r.time
    finally:
        signal.signal(signal.SIGINT, old)
        bridge.close()
    if rec:
        rec.save(args.record)


if __name__ == "__main__":
    main()
