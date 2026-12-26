"""Offline startup, catalogue and panel smoke checks for IDs 25-30."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from flash import catalog, load, profile
from panel import Panel, tk


def check(paths):
    assert [x["id"] for x in catalog()] == list(range(31))
    assert sorted(profile(p.read_bytes())["id"] for p in paths) in ([25, 26, 27], [28], [25, 26, 27, 28], [29,30],list(range(25,31)))
    for path in paths:
        spec = profile(path.read_bytes())
        i = spec["id"]
        assert i in range(25,31)
        root = tk.Tk()
        root.withdraw()
        try:
            ui = Panel(root, path)
            ui.setrun(False)
            r = ui.r
            assert r.images == load(path)
            import scope
            from observer import Observer, Heat
            from calibration import inspect
            win = scope.show(ui)
            win.withdraw()
            r.heat = Heat(r)
            r.observer = Observer(r)
            r.advance(1950)
            assert r.observer.last and r.m.adc[5] > 0
            assert inspect(r.m.spec['sha'], r.m.ee)['rows']
            assert r.scope.rows and any(x[14] for x in r.scope.rows)
            root.update()
            win.tk.call(win.protocol('WM_DELETE_WINDOW'))
            assert r.scope is None
            ui.draw()
            assert "Standby" in r.m.screen()[4]
            assert ui.log_controls()[0] == (i in (25, 28))
            assert r.n and r.m.irqs[0] and r.p.irqs[0]
            from bench import Bench

            ui.bench = Bench(ui)
            ui.bench.draw()
            assert ui.bench.pa and ui.bench.observer
            assert ui.bench.pa.labels['MID'].cget('text') == ('FULL' if i == 25 else 'MID')
            at = 0x200 if i == 27 else 0x1F8
            initial = r.m.c.get(at)
            r.advance(2950)
            if i in (26, 27):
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
            for token in root.tk.call("after", "info"):
                root.after_cancel(token)
            root.destroy()


if __name__ == "__main__":
    with (
        TemporaryDirectory() as tmp,
        patch.object(Path, "home", return_value=Path(tmp)),
    ):
        check([Path(s) for s in sys.argv[1:]])
