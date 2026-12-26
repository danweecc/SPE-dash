"""No RF. Active-low keying, simultaneous requests and handover."""
import sys, csv
from lab import Rig

r = Rig(sys.argv[1])
r.advance(1950)
r.press(13)
r.advance(2500)
with open("ptt-bias.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["tick", "mask", "RF12", "RD14", "type16", "RF1", "ALC_mask", "LCD"])
    for mask in [3, 2, 0, 1, 3, 0, 2, 0]:
        t = r.time
        r.setptt(mask)
        r.advance(t + 230)
        frames = [(time, hex(b)) for _, time, a, b, *_ in r.trace
                  if time >= t and b >> 26 == 16]
        row = [t, mask, r.p.pins(5) >> 12 & 1, r.p.pins(3) >> 14 & 1,
               frames, r.m.lines[5] >> 1 & 1, r.m.lines[6] & 3, r.m.screen()[-1]]
        print(row[:7], flush=True)
        w.writerow(row)
        assert row[2:4] == [int(not mask & 1), int(not mask & 2)]
