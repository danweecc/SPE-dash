"""Re-execute signed trim arithmetic and extract gate/clock evidence from both applications."""

from fw import images, group, sys, dis, struct, csv
from cal_timer import measure
from meter import profile
import json, re


def analyze(i, n, p, trace):
    a, b = group(p, 0), group(p, 1)
    d, q = dis(a), dis(b)
    info = profile(a, d)
    t = measure(a, trace)
    assert t["file"] == n and t["counts"] == list(range(17980, 18021))
    peer = next(k for k, v in q.items() if v == "addiu $a0, $zero, 0x4650")
    call = next(k for k in range(peer, peer + 160, 4) if q[k].startswith("jal "))
    dest = int(q[call].split()[-1], 0) & 0x7FFFF
    assert q[dest] == "mfc0 $v0, $t3, 0" and q[dest + 12] == "mtc0 $a0, $t3, 0"

    def osc_refs(z):
        # Literal OSCCON/CLR/SET/INV via LUI bf81 and signed immediate.
        hits = []
        for k, v in z.items():
            if re.search(r"-0x(1000|ffc|ff8|ff4)\(", v):
                reg = v.split("(")[1].split(")")[0]
                if any(z.get(x) == f"lui {reg}, 0xbf81" for x in range(k - 160, k, 4)):
                    hits.append(hex(k))
        return " ".join(hits)

    brg = a.index(struct.pack("<4H", 1874, 936, 467, 233))
    (t4,) = [k for k, v in d.items() if v.startswith("sw ") and " 0xc00(" in v]
    assert any(
        d.get(k) == "ori " + d[t4].split()[1] + " $zero, 0x800a"
        for k in range(t4 - 152, t4, 4)
    )

    def page(side):
        ids = sorted(k for k in p if (k >= 64) == side)
        assert ids == list(range(ids[0], ids[-1] + 1))
        return f"{ids[0]}..{ids[-1]}"

    return dict(
        file=n,
        cpu1_pages=page(False),
        cpu2_pages=page(True),
        cpu1_OSCCON=osc_refs(d),
        cpu2_OSCCON=osc_refs(q),
        uart_brg=hex(brg),
        cpu1_trim=t["load"],
        cpu1_compare=t["compare"],
        cpu2_interval=hex(peer),
        cpu2_compare=hex(dest),
        T4CON_store=hex(t4),
        RD0_write=hex(info["gate"]),
        pattern=hex(info["table"]),
        low=info["low"],
        high=info["high"],
        TMR4_read=hex(info["read"]),
        mult=info["mult"],
        nominal_ms=info["low"] / 2,
        required_divisor=info["low"] * info["mult"] / 2,
    )


if __name__ == "__main__":
    traces = list(map(json.loads, open("cal-trace.jsonl")))
    with open("rf-clocks.csv", "w", newline="") as f:
        for i, n, p in images(sys.argv[1]):
            x = analyze(i, n, p, traces[i])
            if not i:
                w = csv.DictWriter(f, x)
                w.writeheader()
            w.writerow(x)
    print(i + 1, "paired images")
