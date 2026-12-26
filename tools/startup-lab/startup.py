"""Run only virtual readbacks. Selected mismatches deliberately skip an unknown loader's admission decision."""

from lab import Rig
from flash import *
import sys, csv, traceback
from concurrent.futures import ProcessPoolExecutor


def test(args):
    label, old, x, ee, split, label_name = args
    pair = Pair(old)
    for c in pair.chips:
        c.mark()
    readback = pair.install(x)
    if split is not None:
        readback = readback[0], split
    return run_readback(pair, readback, ee, label, label_name, split)


def run_readback(pair, readback, ee, label, label_name, split=None, link=True, retain=None):
    """Start from the existing flash state without re-installing the package."""
    r = Rig(readback, ee)
    r.link = link
    for cpu, c, b in zip((r.m, r.p), pair.chips, readback):
        cpu.u.mem_map(PF + 0x40000, 0x40000)
        cpu.u.mem_write(
            PF + len(b),
            (
                bytes(c.pf[len(b) :])
                if not (split and cpu.peer)
                else bytes([255]) * (0x80000 - len(b))
            ),
        )
        cpu.u.mem_protect(PF, 0x80000, 5)
    m, p = r.m, r.p
    before = m.ee[156]
    states = []
    try:
        for t in (1550, 1800, 2100):
            r.advance(t)
            states.append(m.screen())
        r.command(128)
        r.advance(2360)
        packet = bytes(m.tx[1])
        r.command(17)
        r.advance(2670)
        states.append(m.screen())
        fault = ""
    except Exception as e:
        packet = b""
        fault = f"{e} main={hex(m.last)} peer={hex(p.last)}"
        states.append(m.screen())
    good = (
        len(packet) == 371
        and packet[:4] == bytes.fromhex("aaaaaa6a")
        and sum(packet[7:-2]) & 65535 == int.from_bytes(packet[-2:], "little")
    )
    screens = " ".join(" ".join(w) for w in states)
    d = dict(
        case=label,
        profile=label_name,
        split_peer=split is not None,
        initial_id=before,
        final_id=m.ee[156],
        clock=r.time,
        main_irq=m.irqs[0],
        peer_irq=p.irqs[0],
        spi=r.n,
        main_active=sum(bool(b) and on for _, _, a, b, _, _, _, _, on, _ in r.trace),
        peer_active=sum(bool(a) and on for _, _, a, b, _, _, _, _, _, on in r.trace),
        LCD=good,
        SET="SETUP OPTIONS" in screens,
        wrong="WRONG FIRMWARE" in screens.upper(),
        writes=len(m.changes),
        fault=fault,
    )
    if retain is not None:
        retain.ee = bytes(m.ee)
    return d, states


def suite(lab):
    sys.path.insert(0, str(Path(lab).resolve()))
    from emulator import firmware, builds

    files = [firmware(v) for v in builds[:25]]
    old = halves(parse(files[7]))
    r = Rig(old)
    r.advance(1900)
    ee = bytes(r.m.ee)
    require(ee[156] == 41, "fixture identity")
    cases = [(f"June-to-{j}", old, x, ee, None) for j, x in enumerate(files)]
    april = halves(parse(files[1]))
    q = Rig(april)
    q.advance(1900)
    cases += [("April-to-June", april, files[7], bytes(q.m.ee), None)]
    for k in (0, 5, 6, 24):
        cases.append(
            (f"June-with-peer-{k}", old, files[7], ee, halves(parse(files[k]))[1])
        )
    for v in (42, 43, 45, 0):
        e = bytearray(ee)
        e[156] = v
        cases.append((f"identity-{v}", old, files[7], bytes(e), None))
    cases = [
        (
            *args,
            (
                catalog()[int(args[0].split("-")[-1])]["name"]
                if args[0].startswith("June-to-")
                else catalog()[7]["name"]
            ),
        )
        for args in cases
    ]
    with ProcessPoolExecutor(5) as pool, open("startup.csv", "w", newline="") as fp:
        for i, (d, s) in enumerate(pool.map(test, cases)):
            if not i:
                w = csv.DictWriter(fp, d.keys())
                w.writeheader()
            w.writerow(d)
            fp.flush()
            Path("run-" + d["case"] + ".json").write_text(json.dumps(s, indent=1))
            print(d["case"], d["LCD"], d["SET"], d["wrong"], d["fault"], flush=True)


if __name__ == "__main__":
    suite(sys.argv[1])
