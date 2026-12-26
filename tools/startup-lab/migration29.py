"""Offline, synthetic EEPROM migration. No port or image writer."""

from hardware_cycles import (
    FAMILIES,
    NEW,
    seed,
    write,
    Rig,
    all_jobs,
    ProcessPoolExecutor,
    Path,
    csv,
    sys,
    hashlib,
    combinations,
)
import calibration
from functools import lru_cache

ROOT = Path(__file__).resolve().parent


@lru_cache(None)
def slots():
    with (ROOT.parent / "menu-lab" / "atu-bands.csv").open() as f:
        sels = sorted(
            {int(x["selector"]) for x in csv.DictReader(f) if x["status"] == "regular"}
        )
    assert len(sels) == 154
    return [
        0x10000
        + g * 32768
        + (a * 1024 + 3 * s if s < 256 else 8192 + a * 2048 + 3 * (s - 256))
        for g in range(2)
        for a in range(1, 7)
        for s in sels
    ]


def populate(group, job, code):
    i, n, a, b = job
    e = bytearray(seed(group, code))
    e[1] = 6
    e[44] = 0
    base = 0x8001 if i == 24 else 0x8100
    count = 20 if i == 24 else 22 if group == "2K" else 24
    e[base : base + count * 2] = bytes(
        [0x21, 3 if group == "2K" else 0, 0x31, 2 if group == "2K" else 0]
    ) * (count // 2)
    if group == "2K":
        e[0x80DA], e[0x80DC] = 251, 2
    else:
        e[0x80E2:0x80E4] = bytes([251, 251])
    with (ROOT / "cat-cable-29.csv").open() as f:
        for inp in (1, 2):
            x = next(
                x
                for x in csv.DictReader(f)
                if int(x["id"]) == i and int(x["input"]) == inp
            )
            f.seek(0)
            k = (inp - 1) * 27
            e[0x8029 + k : 0x8044 + k] = bytes.fromhex(x["saved"])[k : k + 27]
    p = calibration.profiles()[hashlib.sha256(a).hexdigest()]
    for x in p["t"]["rows"]:
        k = x["ee"]
        field = x["field"]
        if group == "2K" and field.endswith(" 10"):
            continue
        v = {
            "I offset": 253,
            "I gain": 103,
            "Timer trim": 3,
            "V gain": 1017,
            "P1 LOW": 85,
            "P1 MID": 160,
            "P1 MAX": 220,
        }.get(field, 60 + k % 121)
        w = 2 if field == "V gain" else 1
        e[k : k + w] = v.to_bytes(w, "little")
    for k, _, _ in p["t"]["margin"]:
        e[k] = 2 + k % 7
    e[0x80DF:0x80E1] = bytes(2)
    if p["marker"] is not None:
        e[p["marker"]] = 1
    for j, k in enumerate(slots(), 1):
        e[k : k + 3] = bytes([1 + j % 127, j % 256, ((j >> 8) & 3) | ((j & 1) << 6)])
    assert len(e) == 262144
    return bytes(e)


class Reads(bytearray):
    def __getitem__(self, k):
        if isinstance(k, int) and k >= 65536:
            self.log.append(k)
        return super().__getitem__(k)


def boot(task):
    job, e = task
    r = Rig(job[2:], e)
    m = r.m
    m.ee = Reads(m.ee)
    m.ee.log = []
    r.advance(2100)

    def status():
        return next(
            (s for s in ("Standby", "Wrong Firmware") if s in " ".join(m.screen())),
            "Other",
        )

    if status() == "Other":
        r.advance(9500)
    assert r.n and r.p.irqs and m.irqs
    z = bytes(m.ee)
    row = dict(
        status=status(),
        writes=len(m.changes),
        events=" ".join(f"{k}:{a:02x}>{b:02x}" for _, k, a, b in m.changes),
        sha=hashlib.sha256(z).hexdigest(),
        live="",
        different="",
        mask="",
        cat1="",
        cat2="",
        panel="",
        route="",
        atu_reads="",
        second="",
    )
    if row["status"] == "Standby":
        fields = [
            x
            for x in calibration.snapshot(r)["rows"]
            if x["live"] is not None and x["expected"] is not None
        ]
        row["live"] = len(fields)
        row["different"] = "|".join(
            f"{x['field']}={x['stored']}>{x['live']}"
            for x in fields
            if x["stored"] != x["live"]
        )
        row["mask"] = m.i2c.decode()["ant_mask"]
        row["panel"] = m.screen()[-1].strip()
        for inp, f in enumerate([14050, 7100]):
            if inp:
                r.press(1)
                r.advance(r.time + 500)
                row["second"] = m.screen()[-1].strip()
            r.send(f"FA{f * 1000:011d};".encode(), 1 - inp, True)
            r.advance(r.time + 550)
            row["cat" + str(inp + 1)] = m.c.get(m.rf["freq"][inp])
            if not inp:
                from rf_layout import route

                row["route"] = str(route(m, m.rf))
                row["atu_reads"] = " ".join(hex(k) for k in dict.fromkeys(m.ee.log))
    return z, row


def run(jobs, out, pool):
    paths = []
    for g, (ids, formats) in FAMILIES.items():
        for a, b in list(combinations(ids, 2)) + [(i, i) for i in ids]:
            for s, c in enumerate(formats[int(a in NEW)], 1):
                paths.append(
                    (
                        dict(model=g, series=s, older=jobs[a][1], newer=jobs[b][1]),
                        (a, b),
                        [populate(g, jobs[a], c)],
                    )
                )
    cache = {}
    rows = []
    for num, leg in enumerate(["initial", "upgrade", "downgrade", "reupgrade"]):
        keys = [(pair[num % 2], states[-1]) for _, pair, states in paths]
        todo = list(dict.fromkeys(k for k in keys if k not in cache))
        print(leg, len(todo), flush=True)
        cache.update(
            zip(todo, pool.map(boot, ((jobs[i], e) for i, e in todo)), strict=True)
        )
        for (meta, pair, states), key in zip(paths, keys):
            z, row = cache[key]
            before = states[-1]
            diff = (
                " ".join(
                    f"{k:05x}:{x:02x}>{y:02x}"
                    for k, (x, y) in enumerate(zip(before, z))
                    if x != y
                )
                if z != before
                else ""
            )
            rows.append(
                dict(
                    **meta,
                    leg=leg,
                    build=key[0],
                    changes=diff,
                    atu_lost=sum(z[k : k + 3] != states[0][k : k + 3] for k in slots()),
                    **row,
                )
            )
            states.append(z)
        write(out / "migration-29.csv", rows)


if __name__ == "__main__":
    with ProcessPoolExecutor(8) as pool:
        run(all_jobs(), Path(sys.argv[6]), pool)
