from panel import Panel, tk, sys

root = tk.Tk()
root.withdraw()
u = Panel(root, sys.argv[1])
u.setrun(False)
u.open_bench()
b = u.bench
r = u.r
c = r.io
r.advance(1900)
c.set(0, False)
r.command(128)
r.advance(2150)
assert not r.m.tx[1]
c.set(0, True)
c.set(1, False)
r.command(128)
r.advance(2400)
assert not r.m.tx[1]
c.set(1, True)
r.command(128)
r.advance(2700)
assert len(r.m.tx[1]) == 371
c.route(4, "P RG15", False)
c.set(4, True, 500)
assert r.p.pins(6) == 32768
r.advance(3100)


def check(high):
    words = [a for _, t, _, a, *_ in r.trace if t > r.time - 350 and a >> 26 == 7]
    print([hex(x) for x in words])
    assert words and bool(words[-1] & 16) != high


check(True)
r.advance(3600)
check(False)
assert not r.p.pins(6)
c.route(2, "M RA14", True)
c.kterm()
assert c.effective(3) and not c.effective(2)
r.advance(4601)
assert c.effective(2) and not c.effective(3) and r.m.pins(0) == 0x8000
r.advance(6601)
assert not c.effective(2) and not c.effective(3) and r.m.pins(0) == 0xC000
u.close()
print("USB, GPIO pulse, SPI report and KTerm timing passed")
