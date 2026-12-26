"""Run a single loopback-only Startup Lab target without Tk."""

import argparse
import os
import time
from pathlib import Path
from bridge import Bridge
from lab import Rig
from flash import profile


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
    args = parser.parse_args()
    if args.native:
        os.environ["SPE_FAST"] = "native"
    r = Rig(args.package)
    spec = profile(args.package.read_bytes())
    if spec is None:
        parser.error("Use a catalogued package")
    if "fixture_identity" in spec:
        r.m.ee[156] = spec["fixture_identity"]
    if args.power or args.start_off:
        r.board.mode(True)
    if args.cat_none:
        if spec["id"] != 0:
            parser.error("--cat-none is only verified for build 0")
        r.m.ee[0x8029] = 7
    origin = time.perf_counter()
    if args.start_off:
        r.board.off()
    else:
        r.advance(2100)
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
    try:
        while True:
            bridge.poll(r)
            r.step()
            if not r.board.live:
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
    except KeyboardInterrupt:
        pass
    finally:
        bridge.close()


if __name__ == "__main__":
    main()
