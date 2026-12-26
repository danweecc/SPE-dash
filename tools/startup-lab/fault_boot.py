"""Paired application fault probes on disposable boards."""

import json
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed

from unicorn import UC_HOOK_CODE, UcError
from unicorn.mips_const import UC_MIPS_REG_A0, UC_MIPS_REG_V0

from calibration import profiles
from fw import Path, group, images
from lab import PC, Rig, picture


def run(job):
    i, n, a, b, start, out, mode = job
    r = Rig((a, b))
    m = r.m
    if i == 6:
        m.ee[156] = 61
    if i in (8, 2):
        m.ee[156] = 46
    if i in (3, 20, 21, 22, 23):
        m.ee[156] = 25
    if mode == "id":
        m.ee[156] = 254
    if mode == "cross":
        m.ee[156] = 41 if i == 6 else 61
    if mode == "cal":
        for x in profiles()[m.spec["sha"]]["t"]["rows"]:
            k = x["ee"]
            key = x["field"]
            if key.startswith("P0"):
                m.ee[k] = 251
            elif key.startswith("RF"):
                m.ee[k] = 201
            elif key == "I offset":
                m.ee[k] = 100
            elif key == "I gain":
                m.ee[k] = 49
            elif key == "V gain":
                m.ee[k : k + 2] = (1201).to_bytes(2, "little")
            elif key == "Timer trim":
                m.ee[k] = 21
        m.ee[0x80DF:0x80E1] = bytes(2)
    if mode == "spi":
        r.link = False
    if mode == "absent":
        m.ee_absent = True
    name = f"{i:02}-{mode}"
    rec = {
        "i": i,
        "file": n,
        "mode": mode,
        "identity": m.ee[156],
        "first": None,
        "queue": [],
        "delivered": [],
        "states": [],
    }

    def save(tag):
        (out / f"{name}-{tag}.ram").write_bytes(m.u.mem_read(0, 65536))
        (out / f"{name}-{tag}.ee").write_bytes(m.ee)

    def hook(u, pc, size, tag):
        if tag == "delivered" and rec["first"] is None:
            rec["first"] = r.time
        v = u.reg_read(UC_MIPS_REG_V0 if tag == "delivered" else UC_MIPS_REG_A0)
        if v & 256 and len(rec[tag]) < 12:
            if tag == "delivered" and not rec[tag]:
                save("key")
            rec[tag].append([r.time, hex(v)])

    for tag, k in [("queue", 0x1818), ("delivered", start)]:
        m.u.hook_add(UC_HOOK_CODE, hook, tag, 0x9D000000 + k, 0x9D000000 + k)
    r.press(17, hold=180)

    def sample(t):
        r.advance(t)
        rec["states"].append(
            {
                "t": t,
                "pc": hex(m.u.reg_read(PC)),
                "peer": hex(r.p.u.reg_read(PC)),
                "link": sum(1 for row in r.trace if row[-1] and row[-2]),
                "ops": dict(m.eeops),
                "writes": len(m.changes),
                "screen": m.screen(),
            }
        )

    try:
        sample(1200)
        sample(1950)
        (out / f"{name}.ppm").write_bytes(picture(m))
        tx = len(m.tx[1])
        r.command(128)
        sample(2250)
        packet = bytes(m.tx[1])[tx:]
        rec["lcd"] = (
            len(packet) == 371
            and packet[:4] == bytes.fromhex("aaaaaa6a")
            and sum(packet[7:-2]) & 65535 == int.from_bytes(packet[-2:], "little")
        )
        if mode in ("spi", "absent"):
            r.link = True
            m.ee_absent = False
            m.c.put(0x1F805210, m.c.get(0x1F805210) & ~0x8000)
            sample(2850)
    except UcError as ex:
        rec["error"] = str(ex)
    rec.update(writes=m.changes, peerwrites=r.p.changes)
    (out / f"{name}.json").write_text(json.dumps(rec))
    print(
        name,
        rec["first"],
        rec["delivered"][:1],
        len(m.changes),
        rec.get("lcd"),
        rec.get("error", ""),
        flush=True,
    )


if __name__ == "__main__":
    ims = list(images(sys.argv[1]))
    from emulator import builds

    out = Path(sys.argv[2])
    out.mkdir(exist_ok=True, parents=True)
    with ProcessPoolExecutor(11) as pool:
        jobs = [
            (i, n, group(p, 0), group(p, 1), builds[i]["start"], out, mode)
            for i, n, p in sorted(ims, key=lambda x: x[0] != 7)
            for mode in sys.argv[3:]
        ]
        for future in as_completed([pool.submit(run, j) for j in jobs]):
            future.result()
