"""Offline monitor regression with a private 08_06_26_A_V3.pk2."""

import csv
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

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
        # With both values low a peer restart used to look like a healthy link.
        ui.cut()
        r.reset_cpu(1)
        r.advance(3900)
        ui.draw()
        assert "cached" in ui.remote_line["text"]
        assert r.spi_restart.clock is not None and r.spi_restart.read is None
        assert r.spi_restart.report is None and r.spi_restart.match is None
        ui.cut()
        r.advance(4200)
        ui.draw()
        assert "cached" not in ui.remote_line["text"]
        assert r.spi_restart.match == r.spi_restart.report < r.spi_restart.read
        print(ui.restart_line["text"])
        r.io.set(4, True)
        r.advance(4450)
        r.reset_cpu(0)
        assert r.remote_status()[1] is None
        assert r.spi_restart.report is None
        while r.time < 5050 and r.spi_restart.report is None:
            r.step()
        ui.draw()
        assert "unread" in ui.remote_line["text"]
        r.advance(5050)
        ui.draw()
        print(ui.restart_line["text"])
        assert r.spi_restart.match > r.spi_restart.report
        assert "waiting" not in ui.restart_line["text"]
        with TemporaryDirectory() as tmp:
            r.export(Path(tmp) / "bus.csv")
            with (Path(tmp) / "bus.csv.events.csv").open(encoding="utf8") as f:
                events = list(csv.DictReader(f))
            for cpu in "MP":
                for field in ("clock", "report", "read", "match"):
                    prefix = f"Reset {cpu} SPI2 {field} +"
                    assert sum(e["input"].startswith(prefix) for e in events) == 1
        print("PASS read-only SPI monitor, cut, reconnect, reset")
    finally:
        root.destroy()


if __name__ == "__main__":
    check(sys.argv[1])
