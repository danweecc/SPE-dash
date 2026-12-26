"""Exercise the paired firmware routing, serial CAT and disk state on the original 28 builds and optional May Taurus."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import tempfile

from lab import Rig
from rf_layout import route
from rx28 import jobs, fixture
from rf_regression import observe
from rig_state import save, load


def check(job):
    i, n = job[:2]
    empty = Rig(job[2:])
    empty.m.ee[156] = 61 if i in (6, 28) else 100 if i == 25 else 255
    empty.advance(2000)
    assert empty.m.c.get(empty.m.rf["bypass"]) & 255 == 1, n
    assert "1b" in empty.m.screen()[-1], n
    seeded = fixture(job, tuner=True)
    assert seeded.m.c.get(seeded.m.rf["bypass"]) & 255 == 0, n
    assert route(seeded.m, seeded.m.rf) == (0,0,1), n
    r = fixture(job, cat=True)
    m = r.m
    cfg = m.rf
    read = m.c.get

    def press(key):
        r.press(key)
        r.advance(r.time + 400)

    def cat(inp, khz, band):
        packet = bytes.fromhex("fefe00a400") + bytes.fromhex(f"{khz*1000:010}")[::-1] + b"\xfd"
        r.send(packet, 1-inp, True)
        r.advance(r.time + 450)
        assert read(cfg["freq"][inp]) == khz, (i, khz)
        assert read(cfg["band"]+inp*cfg["stride"]) & 255 == band, (i, band)
        selected, group, ant = route(m, cfg)
        assert selected == inp and ant in (1,2,3), (i,selected,group,ant)
        if cfg["bank"] is None:
            assert group == inp

    cat(0,14250,4)
    cat(0,7111,2)
    old = r.board.power_index
    press(11)
    new = r.board.power_index
    press(1)
    cat(1,18125,5)
    cat(1,10125,3)
    press(13)
    op = read(cfg["op"]) & 255
    r.setptt(2)
    r.advance(r.time+150)
    tx = read(cfg["tx"]) & 255
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)/"input2.sperig"
        save(r,path)
        copy,_ = load(r.images,path)
        for x in (r,copy):
            x.setptt(0)
            x.advance(x.time+300)
        assert observe(r) == observe(copy), (n, "snapshot resume")
    assert old != new and op == tx == 1 and read(cfg["tx"]) & 255 == 0, n
    print(i,n,old,new,op,tx,read(cfg["tx"]) & 255,flush=True)
    return i


if __name__ == "__main__":
    import sys
    from paired_atu import job_for
    cases = list(jobs())
    if len(sys.argv) == 6:
        cases.append(job_for(Path(sys.argv[5])))
    with ProcessPoolExecutor(5) as p:
        rows = list(p.map(check, cases))
    assert rows == list(range(29 if len(sys.argv) == 6 else 28))
