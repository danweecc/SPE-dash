from lab import Rig
from feedback import Fans
from plant import Plant
from sweep import Sweep
from pathlib import Path
import sys, json

r = Rig(sys.argv[1])
q = r.plant = Plant(ambient=45, speed=10)
q.loads.profiles[1] = Sweep(sys.argv[2])
q.loads.follow = True
q.fans = Fans()
records = []


def capture():
    a = dict(
        clock=r.time,
        profile=q.loads.status,
        impedance=str(q.load),
        rpm=q.fans.rpm.copy(),
        edges=q.fans.edges.copy(),
        sensor=q.fans.sensor,
        temp=q.temp,
        screen=r.m.screen()[-1],
        controls=[r.p.c.get(a) & 65535 for a in (0x254, 0x25A)],
    )
    print(ascii(a), flush=True)
    records.append(a)


r.advance(1900)
for j in [1, 0]:
    r.send(
        bytes.fromhex(
            "FE FE 00 A4 00 " + ("00 80 14 07 00" if j else "00 00 09 07 00") + " FD"
        ),
        j,
        True,
    )
    r.advance(r.time + 450)
capture()
r.press(1)
r.advance(3300)
capture()
q.fans.failed.add(0)
r.advance(4650)
capture()
Path("feedback.json").write_text(json.dumps(records, indent=2))
assert "7148" in records[0]["profile"] and "7090" in records[1]["profile"]
assert (
    records[-1]["rpm"][0] < records[1]["rpm"][0] * 0.1
    and records[-1]["edges"][1] > records[1]["edges"][1]
)
