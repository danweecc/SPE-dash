from lab import *
import sys, json

r = Rig(sys.argv[1])
r.advance(1900)
samples = []
for v in [100, 180, 100]:
    r.m.adc[5] = v
    r.note(f"Main AN5={v}")
    start = r.n
    for i in range(55):
        for j in (5, 9, 13, 17):
            r.p.flag(0x81030, 1 << j)
        r.advance(r.time + 10)
    row = [
        v,
        r.m.screen()[-1],
        sorted({hex(a) for n, t, a, b, *_ in r.trace if n > start and a >> 26 == 35}),
        sorted({hex(b) for n, t, a, b, *_ in r.trace if n > start and b >> 26 == 7}),
        r.p.c.get(0x254) & 65535,
        r.p.c.get(0x25A) & 65535,
    ]
    print(row)
    samples.append(row)
r.export("thermal.csv")
Path("thermal.json").write_text(json.dumps(samples, indent=2))
