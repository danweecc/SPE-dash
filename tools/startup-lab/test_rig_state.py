"""Disk snapshots with active RF, independent engines, GUI and error cases."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys

from feedback import Dummy
from panel import Panel, tk
from rf_regression import observe
import rig_state


def check_panel(path, mode="Ideal"):
    root = tk.Tk()
    root.withdraw()
    u = Panel(root, path)
    u.setrun(False)
    try:
        with TemporaryDirectory() as tmp, patch.object(tk.Toplevel, "deiconify"):
            f = Path(tmp) / "test.sperig"
            u.r.advance(2100)
            u.open_bench()
            b = u.bench
            b.win.withdraw()
            b.assign(1, Dummy())
            assert b.detector.get() == "Ideal"
            b.detector.set(mode)
            b.network.current(int(mode!='Ideal'))
            b.apply()
            u.r.advance(2650)
            b.key(True)
            b.rf(True)
            u.r.advance(2900)
            assert u.r.plant.forward > 0
            with patch("panel.filedialog.asksaveasfilename", return_value=str(f)):
                u.save_state()
            with patch("panel.filedialog.askopenfilename", return_value=str(f)), patch(
                "panel.messagebox.askyesno", return_value=True
            ):
                u.r.advance(3200)
                expected = observe(u.r)
                u.r.m.ee[-1] ^= 1
                u.load_state()
                assert not u.running and u.r.time == 2900 and u.ptt.current() == 1
                u.open_bench()
                u.bench.win.withdraw()
                u.r.advance(3200)
                assert u.bench.detector.get() == mode
                assert u.bench.network.current() == int(mode!='Ideal')
                assert observe(u.r) == expected
                assert u.r.plant.loads.profiles is u.profiles
            with_swap = tuple(reversed(u.images))
            try:
                rig_state.load(with_swap, f)
            except ValueError:
                pass
            else:
                raise AssertionError("Wrong firmware accepted")
            try:
                rig_state.save(u.r, f)
            except FileExistsError:
                pass
            else:
                raise AssertionError("Overwrote an existing checkpoint")
            data = bytearray(f.read_bytes())
            data[len(rig_state.MAGIC)] ^= 1
            f.write_bytes(data)
            try:
                rig_state.load(u.images, f)
            except ValueError:
                pass
            else:
                raise AssertionError("Corrupt checkpoint accepted")
    finally:
        u.close()
    print("PASS active RF panel restore, wrong firmware, overwrite and corruption checks")


if __name__ == "__main__":
    check_panel(sys.argv[1])
    check_panel(sys.argv[1], "nominal")
