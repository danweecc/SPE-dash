"""Local controls for the original C application pair."""

import tkinter as tk
from tkinter import ttk

import sys
from pathlib import Path
sys.path.insert(1,str(Path(__file__).resolve().parent.parent))

import scope

from run import MODELS, Bench, picture


class Panel:
    def __init__(self, root, model):
        self.root = root
        root.title("Startup Lab   /   C firmware   /   Simulation only")
        root.configure(bg="#101820")
        frame = tk.Frame(root, bg="#101820", padx=20, pady=18)
        frame.pack(fill="both", expand=True)
        self.running = True
        self.model = tk.StringVar(value=model)
        self.khz = tk.IntVar(value=7140)

        def line():
            w = tk.Frame(frame, bg="#101820")
            w.pack(fill="x", pady=4)
            return w

        def button(w, text, call):
            b = ttk.Button(w, text=text, command=call)
            b.pack(side="left", padx=2)
            return b

        top = line()
        ttk.Label(
            top,
            text="C FIRMWARE    /    OFFLINE",
            background="#101820",
            foreground="#63dfbe",
        ).pack(side="left", padx=5)
        choice = ttk.Combobox(
            top,
            textvariable=self.model,
            values=list(MODELS),
            state="readonly",
            width=12,
        )
        choice.pack(side="left")
        choice.bind("<<ComboboxSelected>>", lambda e: self.reset())
        button(top, "Reset pair", self.reset)
        self.pause = button(top, "Pause", self.toggle)
        button(top, "Step 1 ms", self.step)
        button(top, "Scope", lambda: scope.show(self))
        self.lcd = tk.Label(line(), bg="#101820")
        self.lcd.pack()
        self.info = tk.Label(
            line(),
            font=("Consolas", 11),
            fg="#f2f7fc",
            bg="#101820",
            justify="left",
            anchor="w",
        )
        self.info.pack(fill="x")
        w = line()
        for freq in (7140, 7160, 14200):
            ttk.Radiobutton(w, text=f"{freq} kHz", value=freq, variable=self.khz).pack(
                side="left", padx=3
            )
        button(w, "ANT", self.antenna)
        self.options = {}
        for names in [
            ("Enable", "PTT", "Cut SPI"),
            ("Supply loss", "Hot PA", "Protection input"),
        ]:
            w = line()
            for name in names:
                value = self.options[name] = tk.BooleanVar()
                ttk.Checkbutton(w, text=name, variable=value).pack(side="left", padx=4)
        self.reset()
        self.loop()

    def reset(self):
        self.r = Bench(self.model.get())
        self.khz.set(7140)
        for v in self.options.values():
            v.set(False)
        if getattr(self, "scope_win", None):
            self.scope_win.attach()
        self.draw()

    def toggle(self):
        self.running = not self.running
        self.pause.config(text="Pause" if self.running else "Run")

    def antenna(self):
        self.r.key(4)
        self.advance(1)
        self.r.key(0)
        self.advance(1)

    def step(self):
        if self.running:
            self.toggle()
        self.advance(1)

    def advance(self, ms):
        r = self.r
        opt = {k: v.get() for k, v in self.options.items()}
        r.freq(self.khz.get())
        r.link = not opt["Cut SPI"]
        r.power(not opt["Supply loss"])
        r.setptt(opt["PTT"])
        r.enable(opt["Enable"])
        r.p.adc[0] = 260 if opt["Hot PA"] else 75
        r.m.port[0] = 0x4000 if opt["Protection input"] else 0xC000
        r.run(ms)
        self.draw()

    def draw(self):
        r = self.r
        self.img = tk.PhotoImage(data=picture(r.m), format="PPM").zoom(3)
        self.lcd.config(image=self.img)
        s = r.m.report()
        self.info.config(
            text=f"{r.time:7.0f} ms   CPU1 {r.m.state:12} CPU2 {r.p.state:12} faults {s['fault']:02X} / {r.p.report()['fault']:02X}\nBand {s['band']:2} m     ANT {s['antenna']}    L {s['l']:3}    C {s['c']:3}     TX permit {s['permit']}    EEPROM writes {r.m.eeops['w']}"
        )

    def loop(self):
        if self.running:
            self.advance(5)
        self.root.after(15, self.loop)


def launch(model):
    root = tk.Tk()
    Panel(root, model)
    root.mainloop()
