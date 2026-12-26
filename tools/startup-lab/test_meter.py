from lab import Rig
from plant import Plant, Drive
from pathlib import Path
import json, sys


class Load:
    def impedance(self, k):
        return 50 + 0j


r = Rig(sys.argv[1])
r.advance(1900)
b = r.board
q = r.plant = Plant()
q.drive = Drive(1, 7148, 5, 0, True)
q.loads.follow = True
q.loads.profiles[1] = Load()
b.counter = b.gated = True
r.press(13)
r.advance(2350)
r.setptt(1)
out = []
for d in [4, 8]:
    b.divider.divide = d
    r.advance(r.time + 220)
    x = dict(
        divide=d,
        source=q.khz,
        gate=b.divider.windows[-4:],
        measured=r.m.c.get(0x3D0),
        ic1=r.m.irqs[5],
        screen=r.m.screen()[-1],
    )
    print(x, flush=True)
    out.append(x)
q.drive.enabled = False
r.advance(r.time + 50)
print("Muted", r.m.c.get(0x3D0), flush=True)
print(r.buzzer.history, flush=True)
r.buzzer.export("buzzer.wav", r.time)
Path("meter.json").write_text(json.dumps([out, r.buzzer.history], indent=1))
assert r.buzzer.history and not r.m.c.get(0x3D0)


assert all(abs(x["measured"]-target)<=2 for x,target in zip(out,[14296,7148]))
assert r.buzzer.pb == 36_000_000
print("SPI1", list(r.m.spi1)[-10:])


class HighSWR:
    def impedance(self, k):
        return 175 + 0j


q.loads.profiles[1] = HighSWR()
q.loads.last = None
q.drive.enabled = True
b.analog = True
r.advance(r.time + 10)
print(b.trip, hex(r.m.pins(0)))
assert "SWR trip" in b.trip and not r.m.pins(0) & 32768
r.advance(r.time + 700)
print(r.m.screen())
assert "SWR EXCEEDING" in "".join(r.m.screen())
Path("comparator.json").write_text(
    json.dumps(
        dict(events=b.events, display=r.m.screen(), spi1=list(r.m.spi1)), indent=1
    )
)
