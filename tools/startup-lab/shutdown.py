from lab import *
import sys


def run(path):
    r = Rig(path)
    m = r.m
    rows = []
    r.advance(1900)
    for t in range(1900, 8200, 50):
        if t == 3550:
            r.p.port[6] = 32768
        r.advance(t + 50)
        state = [
            m.c.get(0x3B9) & 255,
            m.c.get(0x448) & 255,
            m.c.get(0x4C9) & 255,
            len(m.changes),
            [hex(c.lines.get(j, 0)) for c in [m, r.p] for j in range(7)],
            m.screen()[2],
            m.events.get(("0x10a", 0), 0),
        ]
        state[4][3] = hex(int(state[4][3], 16) & ~0x3C01)
        if not rows or rows[-1][1:] != state:
            print(t + 50, state, flush=True)
            rows.append([t + 50, *state])
    import json

    Path("shutdown.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    run(sys.argv[1])
