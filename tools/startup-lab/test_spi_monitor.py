"""Offline monitor regression with a private 08_06_26_A_V3.pk2."""

import sys

from panel import Panel, tk


def check(path):
    root = tk.Tk()
    root.withdraw()
    try:
        ui = Panel(root, path)
        ui.setrun(False)
        r = ui.r
        assert r.remote_status()[1] is None
        r.board.schematic = True
        r.io.set(4, True)
        r.advance(1950)
        ui.draw()
        assert r.remote_status()[0:2] == (1, 1) and r.remote_status()[-1] == 1
        ui.cut()
        r.io.set(4, False)
        r.advance(2400)
        before = r.time, len(r.m.changes), r.n, bytes(r.m.u.mem_read(0, 65536))
        ui.draw()
        assert before == (
            r.time,
            len(r.m.changes),
            r.n,
            bytes(r.m.u.mem_read(0, 65536)),
        )
        pin, bit, age, ram = r.remote_status()
        print(ui.remote_line["text"], ui.log.get("1.0", "end"), flush=True)
        assert (pin, bit, ram) == (0, 1, 1) and age >= 450
        assert "DROPPED" in ui.log.get("1.0", "end")
        ui.cut()
        r.advance(2750)
        ui.draw()
        pin, bit, age, ram = r.remote_status()
        assert (pin, bit, ram) == (0, 0, 0) and age < 150
        print(ui.remote_line["text"])
        r.reset_cpu(0)
        assert r.remote_status()[1] is None
        print("PASS read-only SPI monitor, cut, reconnect, reset")
    finally:
        root.destroy()


if __name__ == "__main__":
    check(sys.argv[1])
