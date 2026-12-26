"""Panel smoke test with a private June 2026 V3 PK2 and a blank virtual board."""

from panel import Panel, tk
import sys


def test_log(path):
    root = tk.Tk()
    root.withdraw()
    ui = Panel(root, path)
    ui.setrun(False)
    r = ui.r

    def wait(t):
        r.advance(r.time + t)
        ui.draw()

    try:
        wait(1950)
        assert ui.log_controls()[:2] == (True, False), r.m.screen()
        assert r.key_duration(12) == 125
        ui.arm_log.invoke()
        wait(425)
        for k in [17] + [16] * 8 + [17]:
            r.press(k)
            wait(365)
        assert ui.log_controls()[:2] == (False, True), r.m.screen()
        r.m.changes.clear()
        ui.show_slots.invoke()
        wait(1400)
        assert r.key_duration(12) == 650
        for k in range(2):
            r.press(12)
            wait(1100)
            print(r.m.screen(), flush=True)
            assert ("OP Time:" in r.m.screen()[0]) == (k == 0)
        assert not r.m.changes
        r.press(17)
        wait(500)
        assert r.key_duration(12) == 125
        print(
            "PASS panel arm, show slots, toggle twice, no writes, normal DISPLAY timing after exit"
        )
    finally:
        ui.close()


if __name__ == "__main__":
    test_log(sys.argv[1])
