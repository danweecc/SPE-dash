from lab import *
import sys, json

r = Rig(sys.argv[1])
p = r.p
r.advance(1900)
rows = []
for j in (5, 9, 13, 17, None):
    start = r.n
    r.note(f"capture vector {j}")
    for i in range(22):
        if j:
            p.flag(0x81030, 1 << j)
        r.advance(r.time + 10)
    row = [
        j,
        p.c.get(0x254) & 65535,
        p.c.get(0x25A) & 65535,
        [hex(b) for n, t, a, b, *_ in r.trace if n > start and b >> 26 == 7],
    ]
    rows.append(row)
    print(row)
print(p.irqs)
r.export("capture.csv")
Path("capture.json").write_text(json.dumps(rows))
