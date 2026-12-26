from panel import Panel, tk, sys
from bench import Dummy
from pathlib import Path
import json

root = tk.Tk()
root.withdraw()
u = Panel(root, sys.argv[1])
u.setrun(False)
u.open_bench()
r = u.r
b = u.bench
v = b.board
v.draw()


def toggle(k, on):
    v.toggles[k].set(on)
    v.change(k, on)


r.advance(1900)
v.model.current(1)
v.preset(None)
v.apply()
toggle("schematic", 1)
b.assign(1, Dummy())
b.cat.set(0)
b.apply()
b.gain.delete(0, "end")
b.gain.insert(0, "10")
b.apply()
toggle("supply", 1)
toggle("counter", 1)
r.press(13)
r.advance(3600)
v.fan.current(2)
v.fans(None)
u.auto.set(1)
u.sync()
b.key(True)
b.rf(True)
r.advance(3990)
u.draw()


def data():
    return dict(
        t=r.time,
        va=[r.board.vout, r.board.amps],
        adc=r.p.adc,
        measured=r.m.c.get(0x3D0),
        ic1=r.m.irqs[5],
        freq=r.m.c.get(0x4E4),
        screen=r.m.screen(),
        pwm=[r.p.c.get(a) for a in [0x1F803020, 0x1F803220]],
        rpm=r.plant.fans.rpm,
    )


print(ascii(data()), flush=True)

assert set(r.m.i2c.chips) == {32, 33, 34} and not r.board.filters.valid
assert r.board.vout == 48 and r.m.irqs[5] > 0 and r.m.c.get(0x3D0) == 7148
Path("board-rf.json").write_text(json.dumps(data(), indent=1))
toggle("track", 1)
r.advance(3990.5)
assert r.board.demand
toggle("active_high", 1)
r.advance(3991)
assert not r.board.demand
toggle("track", 0)
toggle("stuck", 1)
assert r.board.stuck == r.plant.lc
toggle("PSU fan", 1)
r.advance(3992)
assert not r.plant.forward and not r.board.vout
toggle("PSU fan", 0)
toggle("bad_temp", 1)
r.advance(3993)
assert r.m.adc[5] == 1023
toggle("bad_temp", 0)
b.stop()
b.release()
old = r.m
r.reset_cpu(1)
assert old is r.m
r.advance(4000)
r.reset_cpu(0)
assert old is not r.m
r.advance(4001)
u.close()
print("PASS")
