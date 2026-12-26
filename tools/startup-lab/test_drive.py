"""Isolate the input power comparator from SWR using a matched load."""
from lab import Rig
from plant import Plant, Drive
import json
import sys
from pathlib import Path


class Matched:
    def impedance(self, k):
        return 50 + 0j


r = Rig(sys.argv[1])
r.advance(1900)
q = r.plant = Plant()
q.drive = Drive(1, 7148, 5, 0, True)
q.loads.follow = True
q.loads.profiles[1] = Matched()
r.board.analog = True
r.press(13)
r.advance(2350)
r.setptt(1)
r.advance(2500)
assert q.forward > 0 and not r.board.trip
q.drive = Drive(1, 7148, 86, 0, True)
r.advance(2510)
pins = r.m.pins(0) & 0xc000
print(r.board.trip, hex(pins), q.forward)
assert r.board.trip == {"Drive trip"} and pins == 0x8000 and not q.forward
r.advance(3210)
print(r.m.screen())
assert "INPUT OVERDRIVING" in "".join(r.m.screen())
Path("drive-trip.json").write_text(json.dumps(dict(events=r.board.events,
    display=r.m.screen(), port_masked=hex(pins)), indent=1))
