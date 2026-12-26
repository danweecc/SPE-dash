from lab import Rig
import sys, json

r = Rig(sys.argv[1])
r.advance(1900)
results = []
for uart, bcd in [(2, "0000251400"), (1, "0000100700"), (2, "0000102100")]:
    r.send(bytes.fromhex("fefe00a400" + bcd + "fd"), uart - 1, True)
    r.advance(r.time + 500)
    results.append([r.time, uart, r.m.screen()[-1], r.m.c.get(0x4E4), r.m.c.get(0x4B4)])
print(results)
r.export("frequency.csv")
open("frequency.json", "w").write(json.dumps(results, indent=2))
