"""Exercise detector feedback on the June 2026 V3 fixture."""

from panel import Panel, tk, sys
from bench import Dummy

root = tk.Tk()
root.withdraw()
u = Panel(root, sys.argv[1])
u.setrun(False)
u.open_bench()
b = u.bench
b.win.withdraw()
r = u.r
r.advance(1900)
b.assign(1, Dummy())
b.power.delete(0, "end")
b.power.insert(0, "60")
b.apply()
r.advance(2450)
r.press(13)
r.advance(3000)
before = r.m.adc[4]
for idx in [1, 2, 3]:
    b.alc.current(idx)
    b.cat.set(0)
    b.apply()
    b.key(True)
    b.rf(True)
    q = r.plant
    while not q.radio.elapsed and r.time < 6000:
        r.step()
    assert q.radio.elapsed
    r.advance(r.time + 8)
    early = q.radio.actual
    r.advance(r.time + 150)
    b.draw()
    print(
        q.radio.mode,
        early,
        q.radio.actual,
        r.m.pots,
        r.m.lines[6] & 3,
        b.monitor.cget("text"),
        flush=True,
    )
    assert early == 60 if idx != 1 else early < 60
    assert q.radio.actual == 60 if idx == 2 else q.radio.actual < 60
    b.stop()
    r.advance(r.time + 260)
b.release()
assert r.m.adc[4] == before
u.close()
