"""Functional checks after mixing applications on a disposable virtual bench."""

from startup import *


def probe(args):
    id, main, peer, ee = args
    r = Rig((main, peer), ee)
    m, p = r.m, r.p
    r.advance(1900)
    r.send(bytes.fromhex("FE FE 00 A4 00 00 00 25 14 00 FD"), 1, True)
    r.advance(2400)
    result = dict(
        peer=id,
        cat_message=any(v == 0x140037AA for _, _, _, v, *_ in r.trace),
        band20="20m" in m.screen()[-1],
        start_id=m.ee[156],
    )
    for i, k in enumerate([1, 0, 2, 0]):
        n = r.n
        r.setptt(k)
        r.advance(r.time + 200)
        result["edge" + str(i)] = any(
            v == (0x40000000 | k) for j, t, a, v, *_ in r.trace if j > n
        )
        result["tx" + str(i)] = m.c.get(0x3B8) & 255
    m.adc[5] = 180
    r.advance(3900)
    result["temp58"] = any(
        (v >> 26) == 35 and (v >> 16) & 255 == 58 for _, _, v, *_ in r.trace
    )
    result["peer_temp_offset_25d"] = p.c.get(0x25D) & 255
    result["last_line"] = m.screen()[-1]
    return result


if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    from emulator import firmware, builds

    def get(i):
        return Pair().install(firmware(builds[i]))

    r = Rig(get(7))
    r.advance(1900)
    with ProcessPoolExecutor(3) as pool, open("peer-probes.csv", "w", newline="") as f:
        for j, res in enumerate(
            pool.map(
                probe,
                [(i, get(7)[0], get(i)[1], bytes(r.m.ee)) for i in (7, 0, 5, 6, 24)],
            )
        ):
            if not j:
                w = csv.DictWriter(f, res.keys())
                w.writeheader()
            w.writerow(res)
            f.flush()
