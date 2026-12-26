from lab import Rig
from pathlib import Path
import sys, json


def trial(path):
    r = Rig(path)
    b = r.board
    b.mode(True)
    b.off()
    r.io.kterm()
    r.advance(3300)
    assert b.live and b.hold and not b.remote
    assert "Standby" in "".join(r.m.screen())
    r.io.set(4, True)
    r.advance(5400)
    r.io.set(5, True)
    r.io.set(4, False)
    r.advance(5750)
    assert b.remote and r.m.c.get(0x3B9) & 255 == 1
    r.io.set(5, False)
    r.advance(9600)
    print(b.events, len(r.m.changes), hex(r.m.last), flush=True)
    assert not b.live and len(r.m.changes) > 9
    old = r.m
    ee = bytes(old.ee)
    b.rs232 = True
    r.io.set(2, True)
    r.advance(9640)
    assert b.live and old != r.m and r.m.ee[156] == ee[156]
    b.mains = False
    r.step()
    assert not b.live
    b.mains = True
    r.io.set(2, False)
    r.step()
    assert not b.live
    for d, s in [(0, 0), (1, 0), (1, 1), (0, 1)]:
        r.io.set(2, d)
        r.io.set(3, s)
        r.step()
        assert b.opto == bool(s and not d)
    Path("power-events.json").write_text(json.dumps(b.events, indent=1))
    print("PASS", flush=True)


if __name__ == "__main__":
    trial(sys.argv[1])
