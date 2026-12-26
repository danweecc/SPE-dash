"""Offline startup, catalogue and panel smoke checks for IDs 25-27."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from flash import catalog, load, profile
from panel import Panel, tk


def check(paths):
    assert [x["id"] for x in catalog()] == list(range(28))
    assert sorted(profile(p.read_bytes())["id"] for p in paths) == [25, 26, 27]
    for path in paths:
        spec = profile(path.read_bytes())
        i = spec["id"]
        assert i in (25, 26, 27)
        root = tk.Tk()
        root.withdraw()
        try:
            ui = Panel(root, path)
            ui.setrun(False)
            r = ui.r
            assert r.images == load(path)
            r.advance(1950)
            ui.draw()
            assert "Standby" in r.m.screen()[4]
            assert ui.log_controls()[0] == (i == 25)
            assert r.n and r.m.irqs[0] and r.p.irqs[0]
            from bench import Bench

            ui.bench = Bench(ui)
            ui.bench.draw()
            at = 0x200 if i == 27 else 0x1F8
            initial = r.m.c.get(at)
            r.advance(2950)
            if i != 25:
                assert r.m.c.get(at) - initial == 1000
            r.press(17)
            r.advance(3350)
            ui.draw()
            assert "SETUP OPTIONS" in r.m.screen()[0]
            if i == 25:
                ui.reset(None)
                assert ui.r.m.ee[156] == 255
                ui.r.m.ee[156] = 41
                ui.install(path, True)
                assert ui.r.m.ee[156] == 41
            print("PASS", path.name, flush=True)
        finally:
            root.destroy()


if __name__ == "__main__":
    with (
        TemporaryDirectory() as tmp,
        patch.object(Path, "home", return_value=Path(tmp)),
    ):
        check([Path(s) for s in sys.argv[1:]])
