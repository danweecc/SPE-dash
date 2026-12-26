from flash import *
import sys, csv


def audit(x):
    rec = parse(x)
    pair = Pair()
    for c in pair.chips:
        c.pf[:] = b"\xa5" * len(c.pf)
        c.mark()
    images = pair.install(x)
    row = dict(sha256=digest(x), recognized=bool(profile(x)), records=len(rec))
    for side, c, b in zip(("main", "peer"), pair.chips, images):
        row.update(
            {
                side + "_end": hex(PF + len(b) - 1),
                side + "_readback": digest(b),
                side + "_marker": hex(int.from_bytes(b[MARK : MARK + 4], "little")),
                side + "_first_page_data": sum(v != 255 for v in b[:PAGE]),
                side + "_sentinel": digest(c.boot) == c.seal,
            }
        )
    return row


def expect_failure(fn):
    try:
        fn()
    except ValueError as e:
        return str(e)
    raise AssertionError("unexpected acceptance")


def suite(lab):
    sys.path.insert(0, str(Path(lab).resolve()))
    from emulator import builds, firmware

    files = [firmware(v) for v in builds[:25]]
    with open("placement.csv", "w", newline="") as fp:
        for i, x in enumerate(files):
            d = dict(file=builds[i]["file"], **audit(x))
            require(d["recognized"], "unexpected hash")
            if i == 0:
                w = csv.DictWriter(fp, d.keys())
                w.writeheader()
            w.writerow(d)
    x = files[7]
    old = halves(parse(files[1]))
    target = halves(parse(x))
    pair = Pair(old)
    for c in pair.chips:
        c.mark()
    cuts = []

    def snapshot(n, j, op, p, t):
        d = dict(record=n, page=j, phase=op)
        for who, c, b in zip(("main", "peer"), p.chips, t):
            d[who + "_correct"] = c.pf[: len(b)] == b
            d[who + "_marker_ff"] = c.pf[MARK : MARK + 4] == b"\xff" * 4
            d[who + "_boot_intact"] = digest(c.boot) == c.seal
        cuts.append(d)

    pair.install(x, observer=snapshot)
    with open("interruptions.csv", "w", newline="") as f:
        w = csv.DictWriter(f, cuts[0].keys())
        w.writeheader()
        w.writerows(cuts)
    faults = {}
    for k in [0, 5, 8, 4102, -5, -1]:
        y = bytearray(x)
        y[k] ^= 1
        faults[f"flip byte {k}"] = expect_failure(lambda: pair.install(y))
    faults["truncated"] = expect_failure(lambda: pair.install(x[:-1]))
    for i in (0, 1):
        for addr in [PF, PF + 0x1000, PF + 0x17F4, PF + len(target[i]) - 4]:
            faults[f"reserved {i} {addr:x}"] = expect_failure(
                lambda: pair.install(x, [(i, addr, addr + 4)])
            )
        c = pair.chips[i]
        for addr in (BF, BF + 0x2FF0, PF + len(c.pf), PF - 4):
            faults[f"address {i} {addr:x}"] = expect_failure(
                lambda: c.write(addr, bytes(4))
            )
        c.pf[0x200] ^= 1
        faults[f"PFM corruption {i}"] = expect_failure(lambda: pair.verify(target))
        c.pf[0x200] ^= 1
        c.boot[0] ^= 1
        faults[f"BFM corruption {i}"] = expect_failure(lambda: pair.verify(target))
        c.boot[0] ^= 1
        c.mark()
        faults[f"unerased marker {i}"] = expect_failure(
            lambda: c.write(PF + MARK, b"\xff" * 4)
        )
        c.erase(PF + PAGE)
        c.write(PF + PAGE, target[i][PAGE : 2 * PAGE])
    pair.verify(target)
    faults["undersized main"] = expect_failure(
        lambda: Pair(capacity=0x20000).install(x)
    )
    Path("faults.json").write_text(json.dumps(faults, indent=2))
    print("25 images", len(cuts), "cut points", len(faults), "negative checks")


if __name__ == "__main__":
    if sys.argv[1] == "--suite":
        suite(sys.argv[2])
    else:
        print(json.dumps(audit(Path(sys.argv[1]).read_bytes()), indent=2))
