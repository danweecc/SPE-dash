"""June V3 output latch comparison across power settings, matched dummy load."""
import sys, csv
from lab import Rig, PC, BASE
from plant import Plant, Drive


class Matched:
    def impedance(self, k):
        return 50 + 0j


r = Rig(sys.argv[1])
q = r.plant = Plant()
q.drive = Drive(1, 7148, 5, 0, True)
q.loads.follow = True
q.loads.profiles[1] = Matched()
m, p = r.m, r.p
edges = []


class Latches(dict):
    def __setitem__(self, port, value):
        if port == 5 and (value ^ self.get(port, 0)) & 2:
            edges.append((r.time, hex(m.u.reg_read(PC) - BASE), value >> 1 & 1))
        super().__setitem__(port, value)


m.lines = Latches(m.lines)
rows = []


def sample(phase, wait):
    r.advance(r.time + wait)
    data = [r.time, phase, r.board.power_index, m.lines.get(5, 0) >> 1 & 1,
            m.lines.get(6, 0) & 3, p.lines.get(5, 0) & 1, p.lines.get(6, 0) & 3,
            *m.pots, m.screen()[-1]]
    print(data, flush=True)
    rows.append(data)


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
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header.split())
        w.writerows(data)
