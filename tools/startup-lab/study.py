from lab import Rig, picture
import sys, json, traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path


def trial(args):
    name, path = args
    r = Rig(path)
    m, p = r.m, r.p
    out = []

    def sample(t):
        start = r.n
        r.advance(t)
        words = [(a, b) for i, tm, a, b, *_ in r.trace if i > start]
        out.append(
            dict(
                time=t,
                led=hex(m.led),
                screen=m.screen(),
                main=sorted({f"{a:08X}" for a, b in words if a}),
                peer=sorted({f"{b:08X}" for a, b in words if b}),
                attrs=list(m.lcd[:320]).count(5),
            )
        )
        if name == "keys":
            Path(f"screen-{t}.ppm").write_bytes(picture(m))

    try:
        sample(1900)
        if name == "keys":
            for k in (17, 16, 12, 1, 11, 13, 9):
                r.press(k)
                sample(r.time + 400)
        if name == "adc":
            for ch, v in [(0, 111), (1, 222), (2, 333), (8, 444), (None, 0)]:
                p.adc = [0] * 16
                if ch is None:
                    p.port[6] = 32768
                else:
                    p.adc[ch] = v
                r.note(f"peer AN{ch}={v}" if ch != None else "ADC zero, RG15 high")
                sample(r.time + 400)
        if name == "cat":
            for idx, bcd in [(0, "0000251400"), (1, "0000100700")]:
                r.send(bytes.fromhex("fefe00a400" + bcd + "fd"), idx, True)
                sample(r.time + 500)
        if name == "ptt":
            for k in (1, 0, 2, 0):
                r.setptt(k)
                sample(r.time + 400)
        if name == "panel":
            r.press(17)
            sample(2250)
            r.command(128)
            sample(2550)
            packet = m.tx[1]
            assert len(packet) == 371 and packet[9:329] == m.lcd[3200:3520]
            assert packet[329:369] == bytes(
                sum((m.lcd[y * 40 + x] == 5) << y for y in range(8)) for x in range(40)
            )
            assert packet[8] == m.led and sum(packet[7:-2]) & 65535 == int.from_bytes(
                packet[-2:], "little"
            )
    except Exception:
        print(name, hex(m.last), hex(p.last), traceback.format_exc(), flush=True)
        raise RuntimeError(name)
    finally:
        r.export(name + ".csv")
        Path(name + ".json").write_text(
            json.dumps(
                dict(samples=out, notes=r.notes, unread=r.lost, events=str(m.events)),
                indent=2,
            )
        )
    return name, r.n, r.lost


if __name__ == "__main__":
    with ProcessPoolExecutor(5) as pool:
        for result in pool.map(
            trial,
            [(name, sys.argv[1]) for name in ("keys", "adc", "cat", "ptt", "panel")],
        ):
            print(result)
