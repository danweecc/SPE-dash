"""PTT-only comparison with no RF plant. Supply Menu Lab path and build name."""
import sys, csv
from lab import Rig, PC, BASE



from pathlib import Path
from flash import halves, parse
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
from emulator import firmware, builds
name = Path(sys.argv[2]).name
r = Rig(halves(parse(firmware(next(b for b in builds if b["file"] == name)))))
if len(sys.argv) > 3:
    identity = int(sys.argv[3], 0)
    r.m.ee[156] = identity
    name += f"-id{identity:02x}"
m, p = r.m, r.p
edges = []


class Latches(dict):
    def __setitem__(self, port, value):
        if port == 5 and (value ^ self.get(port, 0)) & 2:
            edges.append((r.time, hex(m.u.reg_read(PC) - BASE), value >> 1 & 1))
        super().__setitem__(port, value)


m.lines = Latches(m.lines)
rows = []
ports = []


def sample(phase, wait):
    r.advance(r.time + wait)
    data = [r.time, phase, r.board.power_index, m.lines.get(5, 0) >> 1 & 1,
            m.lines.get(6, 0) & 3, p.lines.get(5, 0) & 1, p.lines.get(6, 0) & 3,
            *m.pots, m.screen()[-1]]
    print(data, flush=True)
    rows.append(data)
    print(m.screen(), flush=True)
    ports.append([r.time, phase, r.board.power_index] +
                 [hex(cpu.lines.get(port, 0)) for cpu in (m,p) for port in range(7)] +
                 [hex(m.pm), hex(m.led), str(r.board.filters.command)])


sample("standby", 1950)
r.press(13)
sample("operate", 550)
for i in range(3):
    if i:
        r.press(11)
        sample("power", 600)
    r.setptt(1)
    sample("tx", 300)
    r.setptt(0)
    sample("rx", 400)
print(edges[:20])
for path, header, data in [
    ("bias.csv", "tick phase power RF1 ALC_mask peer_RF0 SEL_mask pot0 pot1 LCD", rows),
    ("bias-edges.csv", "tick PC RF1", edges)
]:
    with open(name + "-" + path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header.split())
        w.writerows(data)


with open(name + "-latches.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["tick", "phase", "power"] +
               [c+port for c in "MP" for port in "ABCDEFG"] +
               ["pm", "led", "filter"])
    w.writerows(ports)
