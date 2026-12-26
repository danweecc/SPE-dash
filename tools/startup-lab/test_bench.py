from panel import Panel, tk, sys, Sweep
from bench import Dummy

root = tk.Tk()
root.withdraw()
u = Panel(root, sys.argv[1])
u.setrun(False)
u.open_bench()
b = u.bench
r = u.r


def step(n):
    r.advance(r.time + n)
    u.draw()
    print(ascii(b.monitor.cget("text")), flush=True)


def setval(field, x):
    field.delete(0, "end")
    field.insert(0, str(x))


step(1900)
b.assign(1, Sweep(sys.argv[2]))
b.assign(2, Dummy())
b.apply()
step(550)
assert r.m.c.get(0x4E4) == 7148
b.key(True)
b.rf(True)
step(250)
assert r.m.adc[0] == 112 and abs(r.plant.load.real - 73.07) < 0.02

b.rf(False)
step(3)
assert r.ptt == 1 and not any(r.m.adc[:4])
b.cat.set(0)
setval(b.freq, 7090)
setval(b.power, 25)
b.apply()
b.rf(True)
step(5)
assert (
    r.m.adc[0] == 250
    and abs(r.plant.load.real - 81.05) < 0.02
    and r.m.c.get(0x4E4) == 7148
)
b.assign(1, Dummy())
step(1)
assert r.m.adc[3] == 0
b.assign(1, None)
step(1)
assert not any(r.m.adc[:4])
b.stop()
step(260)
b.port.current(1)
b.cat.set(1)
b.assign(1, Dummy())
b.apply()
step(500)
b.key(True)
b.rf(True)
step(300)
assert r.m.c.get(0x4B4) == 7090 and r.m.adc[0] == 250
b.stop()
step(300)
r.press(13)
step(500)
setval(b.gain, 10)
setval(b.power, 5)
b.apply()
step(300)
b.key(True)
b.rf(True)
step(220)
assert r.plant.forward == 50 and r.m.adc[0] == 354
b.stop()
b.release()
assert r.plant is None and not r.ptt
u.close()
