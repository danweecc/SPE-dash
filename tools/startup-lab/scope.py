"""Passive, end-of-slice acquisition. Time is virtual, bus values are sampled words."""

import csv
import tkinter as tk
from collections import deque
from tkinter import filedialog, ttk

NAMES = [
    "ms",
    "PTT",
    "RF1",
    "RF0",
    "K_OUT",
    "M22A",
    "ANT",
    "L",
    "C",
    "FWD_ADC",
    "V_ADC",
    "I_ADC",
    "PA_V",
    "PA_A",
    "SPI_event",
    "M_to_P",
    "P_to_M",
    "Link",
    "C_IN",
    "C_OUT",
    "RA7",
    "RG14",
    "REF_ADC",
    "TEMP_ADC",
    "M_SPI_enabled",
    "P_SPI_enabled",
    "P21A",
    "P21B",
    "M21_index",
]
SCALE = [1, 3, 1, 1, 1, 255, 63, 127, 1023, 1023, 1023, 1023, 80, 50, 1]


class Capture:
    def __init__(self):
        self.rows = deque(maxlen=20000)
        self.arm()
        self.serial = None

    def arm(self, edge=None, post=50):
        self.edge = edge
        self.post = post
        self.trigger = None
        self.hold = False

    def sample(self, r):
        if self.hold:
            return
        m, p = r.m, r.p
        a, b = m.i2c.word(32), m.i2c.word(33)
        event = bool(r.trace and r.n != self.serial and r.trace[-1][1] == r.time)
        self.serial = r.n
        words = r.trace[-1][2:4] if event else ("", "")
        row = (
            r.time,
            r.ptt,
            m.lines.get(5, 0) >> 1 & 1,
            p.lines.get(5, 0) & 1,
            b >> 7 & 1,
            m.i2c.word(34) & 255,
            a >> 10,
            b & 127,
            a & 1023,
            m.adc[0],
            p.adc[1],
            p.adc[2],
            r.board.vout,
            r.board.amps,
            int(event),
            *words,
            int(r.link),
            b >> 8 & 1,
            b >> 9 & 1,
            m.lines.get(0, 0) >> 7 & 1,
            m.lines.get(6, 0) >> 14 & 1,
            m.adc[1],
            m.adc[5],
            *(tuple(map(int, r.trace[-1][8:10])) if event else ("", "")),
            p.i2c.word(33) & 255,
            p.i2c.word(33) >> 8,
            b >> 10 & 7,
        )
        if self.edge and self.trigger is None and self.rows:
            j = NAMES.index(self.edge)
            if self.rows[-1][j] != row[j]:
                self.trigger = r.time
        self.rows.append(row)
        if self.trigger is not None and r.time >= self.trigger + self.post:
            self.hold = True

    def export(self, path):
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(NAMES)
            w.writerows(self.rows)


def show(ui):
    if getattr(ui, "scope_win", None):
        ui.scope_win.lift()
        return
    from flash import catalog

    two_hashes = {s["images"][0]["sha"] for s in catalog() if s["name"].endswith("pk1")}
    win = ui.scope_win = tk.Toplevel(ui.root)
    win.title("Startup Lab  /  Oscilloscope and logic analyser")
    win.geometry("950x650")
    bar = ttk.Frame(win)
    bar.pack(fill="x")

    def pick(items):
        b = ttk.Combobox(bar, state="readonly", width=10, values=items)
        b.current(0)
        b.pack(side="left")
        return b

    span = pick([200, 10, 50, 1000, 5000])
    ttk.Label(bar, text=" ms    Trigger on change ").pack(side="left")
    edge = pick(
        NAMES[1:9] + ["M21_index", "SPI_event", "Link", "C_IN", "C_OUT", "RA7", "RG14"]
    )

    def save():
        path = filedialog.asksaveasfilename(parent=win, defaultextension=".csv")
        if path:
            cap.export(path)

    def arm():
        cap.arm(edge.get(), int(span.get()) / 2)

    for name, fn in [
        ("Arm", arm),
        ("Hold", lambda: setattr(cap, "hold", True)),
        ("Run", lambda: cap.arm()),
        ("Export CSV", save),
    ]:
        ttk.Button(bar, text=name, command=fn).pack(side="left")
    info = ttk.Label(win)
    info.pack(fill="x")
    canvas = tk.Canvas(win, bg="#101820", highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    cursors = []
    left = 0

    def click(e):
        if e.x < 140:
            return
        cap.hold = True
        if len(cursors) == 2:
            cursors.clear()
        cursors.append(
            left + (e.x - 140) * int(span.get()) / max(1, canvas.winfo_width() - 155)
        )

    canvas.bind("<Button-1>", click)

    def attach():
        nonlocal cap
        cap = getattr(ui.r, "scope", None)
        if cap is None:
            cap = ui.r.scope = Capture()
        cursors.clear()

    cap = None

    def draw():
        nonlocal left
        if ui.r and getattr(ui.r, "scope", None) is not cap:
            attach()
        if cap and cap.rows:
            canvas.delete("all")
            rows = list(cap.rows)
            width = max(1, canvas.winfo_width() - 155)
            h = (canvas.winfo_height() - 28) / 14
            left = rows[-1][0] - int(span.get())
            rows = [r for r in rows if r[0] >= left]

            def x(t):
                return 140 + width * (t - left) / int(span.get())

            for j in range(11):
                xx = 140 + width * j / 10
                canvas.create_line(xx, 0, xx, 14 * h, fill="#233743")
                canvas.create_text(
                    xx,
                    14 * h + 12,
                    text=f"{left + j * int(span.get()) / 10:g}",
                    fill="#aac0cd",
                )
            two = getattr(ui.r, "model", None) == "2k" or ui.r.m.spec.get("sha") in two_hashes
            for j in range(1, 15):
                idx = NAMES.index("M21_index") if j == 5 and two else j
                scale = 7 if idx != j else SCALE[j]
                color = "#65e1c4" if j < 9 or j == 14 else "#ffc273"
                canvas.create_text(
                    7,
                    (j - 0.5) * h,
                    text=f"{NAMES[idx]}   {rows[-1][idx]:.4g}",
                    anchor="w",
                    fill=color,
                )
                points = []
                last = None
                for r in rows:
                    if r[idx] == last:
                        continue
                    y = h * (j - 0.15 - 0.70 * min(1, max(0, r[idx] / scale)))
                    if points:
                        points.extend((x(r[0]), points[-1]))
                    points.extend((x(r[0]), y))
                    last = r[idx]
                points.extend((x(rows[-1][0]), points[-1]))
                canvas.create_line(*points, fill=color, width=1.5)
            if not cap.hold:
                cursors.clear()
            for t in cursors + [cap.trigger]:
                if t is not None and t >= left:
                    canvas.create_line(x(t), 0, x(t), 14 * h, fill="#fa8686")
            state = "Held" if cap.hold else "Armed" if cap.edge else "Running"
            delta = (
                f"Δ {abs(cursors[1] - cursors[0]):.3f} ms"
                if len(cursors) == 2
                else "Click twice to measure"
            )
            info.configure(
                text=f"{state}    {len(cap.rows)} samples    Virtual ms    {delta}    CSV includes both SPI words"
            )
        win.timer = win.after(150, draw)

    def close():
        win.after_cancel(win.timer)
        if ui.r:
            ui.r.scope = None
        ui.scope_win = None
        win.destroy()

    win.protocol("WM_DELETE_WINDOW", close)
    win.attach = attach
    attach()
    draw()
    return win
