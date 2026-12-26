"""Synthetic expander, faults, load routing and optional paired UI regression."""

import sys
from types import SimpleNamespace

from expander import Bus
from plant import Plant, counts, network
from relay_bank import Contacts, Timing


def check():
    bus = Bus()

    def port(dev, reg, x):
        for data in ([dev * 2], [dev * 2, reg], [dev * 2, reg, x]):
            bus.write(0, data)

    for addr in (32, 33, 34):
        for j in (0, 1):
            port(addr, j, 0)
    rack = Contacts(Timing(5, 3, 2))
    rack.overrides["L0"] = Timing(8, 4)

    def update(t):
        rack.update(t, bus, SimpleNamespace(coil=0))

    port(33, 18, 131)
    port(33, 19, 2)
    port(32, 18, 22)
    port(32, 19, 12)
    port(34, 18, 128)
    update(0)
    update(4)
    assert rack.network == (0, 0, None) and rack.antenna == 1
    update(5)
    assert rack.network == (2, 22, 0) and rack.antenna == 2
    update(6)
    assert rack.network == (0, 0, None)
    update(8)
    assert rack.network == (3, 22, 0) and rack.bits("F", 8) == 128 and rack.k_out
    rack.stuck.add("L0")
    port(33, 18, 128)
    update(9)
    update(15)
    assert rack.network == (1, 22, 0)
    rack.stuck.clear()
    update(16)
    update(20)
    assert rack.network == (0, 22, 0)
    port(33, 18, 129)
    update(21)
    port(33, 18, 128)
    update(22)
    update(36)
    assert rack.network == (0, 22, 0) and not rack.pending
    port(32, 19, 15)
    update(40)
    update(50)
    assert rack.network == (0, 790, 0)
    rack.power_off(51)
    rack.advance(70)
    assert not any(rack.actual.values())
    assert rack.routes[33] == 6
    test_adc()
    print(
        "PASS 10-bit C, filter, antenna, delayed contact, bounce, stuck, short pulse, power loss"
    )


def test_adc():
    rack = Contacts()
    rack.actual.update(C_OUT=True, L2=True, C1=True)

    class Memory:
        def get(self, k):
            return 1 if k == 0x3B8 else 0

    c = Memory()
    c.u = SimpleNamespace(mem_read=lambda a, n: bytes(n))
    m = SimpleNamespace(c=c, adc=[0] * 16)
    board = SimpleNamespace(
        contacts=rack,
        stuck=None,
        power=lambda p, *_: p,
        trip=set(),
        alc=False,
        inject=lambda q: None,
    )
    rig = SimpleNamespace(
        m=m, p=SimpleNamespace(c=c), board=board, delta=18000, note=lambda s: None
    )
    board.eff = 0.5
    board.analog = False
    q = Plant(khz=7140)
    q.loads.follow = True
    q.loads.freq[0] = 7140
    q.loads.profiles = {
        i: SimpleNamespace(impedance=lambda f, i=i: complex(50 * i))
        for i in range(1, 7)
    }
    for bits, ant in rack.routes.items():
        for j in range(6):
            rack.actual[f"ANT{j}"] = bool(bits >> j & 1)
        q.update(rig)
        assert q.loads.route[-1] == ant and q.load == complex(50 * ant)
        assert tuple(m.adc[:2]) == counts(network(7140, q.load, 4, 2, False), 25)
    rack.actual["ANT1"] = True
    q.update(rig)
    assert rack.antenna is None and not q.forward
    rack.actual.update(ANT1=False, C_IN=True)
    q.update(rig)
    assert rack.network[-1] is None and not q.forward


def panel_check(path):
    from panel import Panel, tk

    root = tk.Tk()
    root.withdraw()
    ui = Panel(root, path)
    ui.setrun(False)
    ui.open_bench()
    b = ui.bench.board
    r = ui.r
    b.draw()
    assert r.board.contacts is None
    b.change("contacts", True)
    b.jam.set("L0")
    b.jam_contact()
    assert r.board.contacts.stuck == {"L0"}
    r.advance(1900)
    b.draw()
    assert "pending" in b.contact_line["text"]
    b.change("contacts", False)
    assert r.board.contacts is None
    ui.close()
    print("PASS panel enable, jam, run, disable")


if __name__ == "__main__":
    check()
    if len(sys.argv) > 1:
        panel_check(sys.argv[1])
