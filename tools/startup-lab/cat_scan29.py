"""Enumerate CAT with real key contacts on disposable paired rigs."""

from rx28 import fixture
from detector_fixtures import all_jobs
from checkpoint import Checkpoint
from hardware_cycles import write, Path, sys, ProcessPoolExecutor


def scan(job, side=1):
    i, n = job[:2]
    r = fixture(job, True, True)
    m = r.m

    def key(k, d=190 if i == 6 and side == 1 else 170):
        r.press(k, hold=75)
        r.advance(r.time + d)

    def title():
        return m.screen()[0].strip(" ~")

    def focus():
        return "".join(
            chr(v + 32) for v, j in zip(m.lcd[3200:3440], m.lcd) if j == 5
        ).strip()

    def walk():
        seen = set()
        for _ in range(40):
            x = focus()
            if x in seen:
                return
            assert x, (n, m.screen())
            seen.add(x)
            cp = Checkpoint(r)
            yield x
            cp.restore()
            key(16)
        raise ValueError(seen)

    if side == 2:
        key(1, 500)
    key(17)
    for _ in range(6):
        if focus() == "CAT":
            break
        key(16)
    key(17)
    assert "INTERFACE" in title(), m.screen()
    out = []

    def capture(mode="", rate="", address=""):
        r.advance(r.time + 450)
        start = 0x8029 + 27 * (side - 1)
        out.append(
            dict(
                id=i,
                file=n,
                input=side,
                radio=radio,
                model=model,
                option=mode,
                rate=rate,
                civ=address,
                block=bytes(m.ee[start : start + 27]).hex(),
                extra=" ".join(
                    f"{a}={b:02x}"
                    for _, a, _, b in m.changes
                    if 0x80E4 <= int(a, 16) < 0x8100
                ),
            )
        )

    def rates(mode="", address="", allrates=False):
        assert "BAUD" in title(), (radio, model, m.screen())
        for ix, rate in enumerate(walk()):
            assert rate.isdigit(), (rate, m.screen())
            if allrates or rate == "19200" or ix == 0:
                key(17)
                capture(mode, rate, address)
            if not allrates and (ix >= 1 or (model != "ALL" and side == 1 and i != 6)):
                break

    def branch():
        if "CIV ADDRESS" in title():

            def val():
                return m.screen()[3].split(":")[-1].strip(" ~")

            key(1)
            first = val()
            assert first == "DISABLED", m.screen()
            seq = [first]
            for _ in range(256):
                key(16)
                if val() == first:
                    break
                assert val() == f"{len(seq):02X}h", (seq[-1], m.screen())
                seq.append(val())
            assert val() == first
            for k in (None, 15, 16):
                cp = Checkpoint(r)
                if k:
                    key(k)
                addr = val()
                assert addr == seq[{None: 0, 15: -1, 16: 1}[k]]
                key(17)
                rates(address=addr, allrates=k is None)
                cp.restore()
        elif "CAT MODE" in title() or "CAT CABLE" in title():
            for toggle in (False, True):
                cp = Checkpoint(r)
                if toggle:
                    for k in (16, 17, 16):
                        key(k)
                mode = m.screen()[2].strip(" ~")
                assert focus() == "SAVE", (focus(), m.screen())
                key(17)
                rates(mode)
                cp.restore()
        elif "BAUD" in title():
            rates(allrates=radio == "ICOM")
        else:
            if "IS SELECTED" in title():
                for k in (16, 17, 16, 17):
                    key(k)
            capture()

    for radio in walk():
        if radio == "EXIT":
            continue
        m.changes.clear()
        key(17)
        if "MODEL" in title():
            for model in walk():
                key(17)
                branch()
        else:
            model = "ALL"
            branch()
    return out


def task(t):
    j, d, side = t
    try:
        rows = scan(j, side)
        write(Path(d) / f"{j[0]}.csv", rows)
        return j[0], len(rows)
    except Exception:
        raise RuntimeError(j[1])


if __name__ == "__main__":
    d = Path(sys.argv[6])
    d.mkdir(exist_ok=True)
    from concurrent.futures import as_completed

    with ProcessPoolExecutor(8) as pool:
        work = [
            pool.submit(task, (j, d, int(sys.argv[7])))
            for j in all_jobs()
            if not (d / f"{j[0]}.csv").exists()
        ]
        for f in as_completed(work):
            print(f.result(), flush=True)
