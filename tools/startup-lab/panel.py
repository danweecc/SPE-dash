"""SPE Startup Lab. Run with a supported local package or choose it at launch."""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import sys, time, gc
from lab import *
from bridge import Bridge
from sweep import Sweep
from flash import Pair, profile, parse, halves, require, PF
from feedback import Fans
from plant import Plant, swr

BG = "#101820"
CARD = "#1a2731"
INK = "#eff4f5"
SUB = "#9eb2bc"
TEAL = "#65e1c4"
GOLD = "#ffc273"
KEY = "#314351"


def row(parent, color=CARD):
    w = tk.Frame(parent, bg=color)
    w.pack(fill="x", pady=3)
    return w


def label(w, text="", color=INK, size=10, mono=False):
    l = tk.Label(
        w,
        text=text,
        bg=w["bg"],
        fg=color,
        font=("Consolas" if mono else "Segoe UI", size, "normal" if mono else "bold"),
        anchor="w",
    )
    l.pack(side="left", padx=5)
    return l


def btn(w, text, cmd, col=KEY):
    b = tk.Button(
        w,
        text=text,
        command=cmd,
        font=("Segoe UI", 10, "bold"),
        bg=col,
        fg=INK,
        activebackground="#496377",
        activeforeground="white",
        relief="flat",
        bd=0,
        padx=10,
        pady=5,
        cursor="hand2",
    )
    b.pack(side="left", padx=3, fill="x", expand=True)
    return b


def field(w, value, width):
    e = tk.Entry(
        w,
        width=width,
        bg=BG,
        fg=TEAL,
        insertbackground=TEAL,
        relief="flat",
        font=("Consolas", 11),
    )
    e.insert(0, value)
    e.pack(side="left", padx=4, ipady=4)
    return e


def pick(w, items, width=10):
    e = ttk.Combobox(w, values=items, state="readonly", width=width)
    e.current(0)
    e.pack(side="left", padx=4)
    return e


class Panel:
    def __init__(self, root, path):
        self.root = root
        self.path = path
        self.bridge = None
        self.r = None
        root.title("SPE  /  Startup Lab 0.16.0+dev     •     Dual PIC32")
        root.configure(bg=BG)
        root.report_callback_exception = lambda typ, v, tb: messagebox.showerror(
            "Startup Lab", str(v)
        )
        root.protocol("WM_DELETE_WINDOW", self.close)
        outer = tk.Frame(root, bg=BG, padx=16, pady=10)
        outer.pack(fill="both", expand=True)
        h = row(outer, BG)
        label(h, "SPE", TEAL, 18)
        label(h, "Dual PIC32 Lab", INK, 14)
        self.build_label = label(h, "", SUB, 10, True)
        self.clock = label(h, "", TEAL, 11, True)
        btn(h, "Save state", self.save_state)
        btn(h, "Load state", self.load_state)
        b = row(outer, BG)
        self.play = btn(b, "Pause", self.toggle, "#156558")
        btn(b, "Step  ½ tick", self.step)
        btn(b, "+ 10 ticks", lambda: self.step(20))
        self.speed = pick(b, ["Fast", "0.1×", "0.05×", "0.01×", "1×"], 7)
        btn(b, "Restart", lambda: self.reset(self.r.m.ee))
        btn(b, "Export LCD", self.snapshot)
        btn(b, "RF & I/O", self.open_bench, "#156558")
        self.bench = None
        self.profiles = {}
        card = tk.Frame(outer, bg=CARD, padx=12, pady=8)
        card.pack(fill="x", pady=5)
        self.display = tk.Label(card, bg="#081111", bd=0, padx=8, pady=8)
        self.display.pack(pady=4)
        leds = row(card)
        self.leds = []
        for v, s in [
            (8, "TX"),
            (16, "OPERATE"),
            (32, "MENU"),
            (64, "TUNE"),
            (128, "ALARM"),
        ]:
            self.leds.append((v, label(leds, "● " + s, SUB)))
        label(leds, "   PTT", GOLD)
        self.ptt = pick(leds, ["Released", "Input 1", "Input 2", "Both"], 10)
        self.ptt.bind(
            "<<ComboboxSelected>>", lambda e: self.r.setptt(self.ptt.current())
        )
        for group in [[1, 2, 3, 4, 11, 13, 10], [5, 6, 7, 8, 9, 14, 12, 15, 16, 17]]:
            bar = row(card)
            for k in group:
                btn(
                    bar,
                    KEYS[k - 1],
                    lambda k=k: self.r.press(k),
                    "#8c4140" if k == 10 else "#156558" if k in (13, 17) else KEY,
                )
        tabs = ttk.Notebook(outer)
        tabs.pack(fill="both", expand=True, pady=5)

        def tab(s):
            f = tk.Frame(tabs, bg=CARD, padx=9, pady=5)
            tabs.add(f, text="  " + s + "  ")
            return f

        f = tab("SPI2 monitor")
        w = row(f)
        self.stat = label(w, "", TEAL, 10, True)
        self.filter = pick(w, ["Changes", "Nonzero", "All"], 9)
        self.link = btn(w, "Cut link", self.cut)
        import scope
        btn(w, "Scope", lambda: scope.show(self))
        self.remote_line = label(row(f), "", SUB, 9, True)
        self.restart_line = label(row(f), "", SUB, 9, True)
        btn(w, "Export CSV", self.export)
        label(
            row(f),
            " TICKS     LINK      WORD       TYPE    DECODED FIELDS",
            SUB,
            9,
            True,
        )
        self.log = tk.Text(
            f,
            width=93,
            height=6,
            font=("Consolas", 10),
            bg=BG,
            fg=INK,
            relief="flat",
            state="disabled",
        )
        self.log.pack(fill="both", expand=True)
        f = tab("Virtual serial")
        w = row(f)
        self.route = pick(
            w, ["Main UART2", "Peer UART2", "Peer UART1", "Main UART1"], 13
        )
        self.hex = field(w, "55 55 55 55 55 01 80 80", 33)
        btn(w, "Send hex", self.send)
        self.sock = btn(w, "Enable TCP 17332", self.tcp)
        self.output = tk.Text(
            f,
            height=4,
            width=90,
            bg=BG,
            fg=SUB,
            font=("Consolas", 10),
            wrap="char",
            state="disabled",
        )
        self.output.pack(fill="both", expand=True)
        f = tab("Memory")
        w = row(f)
        self.which = pick(w, ["Main RAM", "Peer RAM", "EEPROM"], 11)
        label(w, "Hex offset")
        self.addr = field(w, "04B0", 5)
        self.val = field(w, "", 16)
        btn(w, "Write paused", self.write)
        btn(w, "Load EEPROM", self.load)
        btn(w, "Save copy", self.save)
        self.mem = label(row(f), "", TEAL, 10, True)
        self.backup_label = label(row(f), "Pre-install copies in ~/SPE-Startup-Lab/checkpoints", GOLD, 10, True)
        from ee_edit import PREFS
        w = row(f)
        self.pref = pick(w, list(PREFS), 20)
        btn(w, "Preview toggle", self.toggle_pref)
        label(w, "Virtual EEPROM byte 00001   •   Restart to reload", SUB, 9)
        from calibration import window as calibration_window
        btn(row(f), "Calibration inspector (read only)", lambda: calibration_window(self), "#156558")
        f = tab("Inputs")
        w = row(f)
        label(w, "ADC")
        self.who = pick(w, ["Peer", "Main"], 7)
        self.ch = pick(w, list(range(16)), 4)
        self.ad = field(w, "0", 5)
        btn(w, "Apply 0–1023", self.adc)
        btn(w, "Toggle peer RG15", self.rg)
        w = row(f)
        label(w, "Simulated ICOM")
        self.radio = pick(w, ["Input 1", "Input 2"], 9)
        self.freq = field(w, "14250", 8)
        label(w, "kHz")
        btn(w, "Send CI-V", self.civ)
        w = row(f)
        label(w, "Peer capture pulses every 10 ticks")
        self.caps = []
        for j in range(4):
            c = tk.IntVar()
            self.caps.append(c)
            tk.Checkbutton(
                w,
                text=f"IC{j+1}",
                variable=c,
                fg=INK,
                bg=CARD,
                selectcolor=BG,
                activebackground=CARD,
                activeforeground=TEAL,
                command=lambda: self.r.note(
                    "Capture " + str([i.get() for i in self.caps])
                ),
            ).pack(side="left")
        self.inputs = label(row(f), "", TEAL, 10, True)
        w = row(f)
        label(w, "Alarm log", GOLD)
        self.arm_log = btn(w, "Arm in standby", lambda: self.log_contacts(True))
        self.show_slots = btn(w, "Show 10 slots", lambda: self.log_contacts(False))
        self.log_hint = label(row(f), "", SUB, 9)
        f = tab("Load & heat")
        w = row(f)
        self.params = []
        for title, v in [
            ("kHz", 7100),
            ("R Ω", 100),
            ("X Ω", 0),
            ("Fwd W", 25),
            ("Air °C", 23),
            ("Heat ×", 1),
        ]:
            label(w, title)
            self.params.append(field(w, str(v), 6))
        w = row(f)
        label(w, "Side 0 shunt")
        self.side = pick(w, ["Load", "Source"], 9)
        btn(w, "Apply ADC model", self.enable_model, "#156558")
        btn(w, "Disable", self.disable_model)
        self.sweep = None
        btn(w, "Open sweep", self.open_sweep)
        btn(w, "Use R + jX", self.fixed)
        self.modelinfo = label(row(f), "", TEAL, 10, True)
        f = tab("Flash")
        w = row(f)
        btn(w, "Install virtual package", self.choose_flash)
        btn(w, "Restart with blank EEPROM", lambda: self.reset(None))
        self.flashinfo = label(row(f), "", TEAL, 10, True)
        label(
            row(f),
            "Simulation only. Assumes application placement. No bootloader admission or recovery model.",
            SUB,
            9,
        )
        f = tab("Feedback")
        w = row(f)
        self.ant = pick(w, [f"ANT{i}" for i in range(1, 7)], 7)
        btn(w, "Attach S11", self.attach)
        self.follow = tk.IntVar()
        self.auto = tk.IntVar()
        self.stalls = [tk.IntVar() for i in range(4)]
        for title, var in [("Follow CAT", self.follow), ("Fan feedback", self.auto)]:
            tk.Checkbutton(
                w,
                text=title,
                variable=var,
                bg=CARD,
                fg=INK,
                selectcolor=BG,
                command=self.sync,
            ).pack(side="left")
        w = row(f)
        for i, v in enumerate(self.stalls):
            tk.Checkbutton(
                w,
                text=f"Stall fan {i+1}",
                variable=v,
                bg=CARD,
                fg=INK,
                selectcolor=BG,
                command=self.sync,
            ).pack(side="left")
        self.fantext = label(row(f), "", TEAL, 10, True)
        self.msg = label(row(outer, BG), "", SUB, 10, True)
        self.pair = Pair()
        self.install(path, False)
        self.loop()

    def log_controls(self):
        r = self.r
        lines = r.m.screen()
        build = self.spec["id"]
        if build in (11, 24, 26):
            return False, False, "This firmware has no technical log view."
        if not r.board.live or r.ptt or r.m.key:
            return False, False, "Wait for the virtual key to release and keep PTT off."
        armed_build = build in (0, 1, 2, 6, 7, 8, 15, 16, 17, 18, 19, 22, 23, 25, 28)
        if "ALARMS LOG" in lines[0] and "CLEAR HISTORY" in lines[-1]:
            return False, True, "Empty slots may show false alarms. Press DISPLAY for technical details."
        if "OP Time:" in lines[0]:
            return False, False, "Technical view. Press DISPLAY to return to the normal log."
        standby = any("Standby" in line for line in lines)
        if armed_build and standby:
            return True, False, "Arm once with this button (POWER + C−), then SET → ALARMS LOG → SET → DISPLAY."
        return False, False, ("Arm in standby first. " if armed_build else "") + "Open SET → ALARMS LOG → SET."

    def log_contacts(self, arm):
        can_arm, can_show, hint = self.log_controls()
        if not (can_arm if arm else can_show):
            self.log_hint.config(text=hint)
            return
        if arm:
            self.r.press_contacts((11, 7), 255)
        else:
            self.r.press_contacts((12, 6), 1230)
        self.draw()

    def open_bench(self):
        if not self.bench:
            from bench import Bench

            self.bench = Bench(self)
            q = self.r.plant
            if q and q.drive:
                b = self.bench
                b.port.current(q.drive.port-1)
                b.network.current(int(hasattr(q, 'network')))
                b.detector.set(getattr(getattr(q, "detector", None), "mode", "Ideal"))
                b.alc.set(q.radio.mode if q.radio else "Legacy")
                for field, value in ((b.freq,q.drive.khz), (b.gain,q.drive.gain), (b.power,q.drive.power)):
                    field.delete(0, "end")
                    field.insert(0, str(value))
        self.bench.win.deiconify()
        self.bench.win.lift()
        self.bench.draw()

    def attach(self):
        path = filedialog.askopenfilename(
            title="Assign a measured load", filetypes=[("S11", "*.s1p *.csv")]
        )
        if path:
            self.profiles[self.ant.current() + 1] = Sweep(path)
            self.sync()

    def sync(self):
        if not self.r.plant:
            self.enable_model()
        q = self.r.plant
        q.loads.profiles = self.profiles
        q.loads.follow = bool(q.drive or self.follow.get())
        q.loads.last = None
        if not q.loads.follow:
            q.khz = float(self.params[0].get())
            q.load = complex(q.resistance, q.reactance)
            q.loads.status = "manual"
        if self.auto.get():
            if not q.fans:
                q.fans = Fans()
            q.fans.failed = {i for i, v in enumerate(self.stalls) if v.get()}
            for v in self.caps:
                v.set(0)
        else:
            q.fans = None

    def choose_flash(self):
        self.setrun(False)
        path = filedialog.askopenfilename(
            title="Virtual flash only", filetypes=[("SPE", "*.pk1 *.pk2 *.pk3 *.pk4 *.pk5")]
        )
        if path:
            self.install(path, True)

    def install(self, path, retain):
        import copy

        data = Path(path).read_bytes()
        spec = profile(data)
        require(
            spec is not None,
            "Unknown profile. Use flash_test.py to audit placement separately.",
        )
        pair = copy.deepcopy(self.pair)
        if retain:
            for c in pair.chips:
                c.mark()
        images = pair.install(data)
        if retain:
            from ee_audit import checkpoint
            self.last_backup = checkpoint(bytes(self.r.m.ee), Path.home() / "SPE-Startup-Lab" / "checkpoints", self.path)
        if self.bench and self.spec["id"] != spec["id"]:
            self.bench.win.destroy()
            self.bench = None
        self.images = images
        self.pair = pair
        self.spec = spec
        self.path = path
        self.build_label.config(text=Path(path).name + "   •   OFFLINE")
        self.reset(bytes(self.r.m.ee) if retain else None, fixture=not retain)
        if retain:
            self.backup_label.config(text=f"Pre-install copy   {self.last_backup.name}")

    def open_sweep(self):
        path = filedialog.askopenfilename(
            title="NanoVNA-F S11", filetypes=[("S11", "*.s1p *.csv")]
        )
        if path:
            s = Sweep(path)
            s.impedance(float(self.params[0].get()))
            self.sweep = s
            self.enable_model()

    def fixed(self):
        self.sweep = None
        self.enable_model()

    def enable_model(self):
        r = self.r
        vals = [float(x.get()) for x in self.params]
        if self.sweep:
            z = self.sweep.impedance(vals[0])
            vals[1:3] = [z.real, z.imag]
            for x, v in zip(self.params[1:3], vals[1:3]):
                x.delete(0, "end")
                x.insert(0, f"{v:.3f}")
        q = Plant(*vals, flip=self.side.current() == 0)
        q.source = self.sweep.name if self.sweep else "Fixed Z"
        if r.plant:
            if r.plant.drive:
                raise ValueError("Release RF bench control first")
            q.temp = r.plant.temp
        else:
            self.saved = [r.m.adc[i] for i in (0, 1, 2, 3, 5, 4)]
        r.plant = q
        self.sync()
        r.note(str(q))

    def disable_model(self):
        if self.r.plant:
            if self.r.plant.drive:
                self.r.setptt(0)
                self.ptt.current(0)
            self.r.plant = None
            for j, k in enumerate((0, 1, 2, 3, 5, 4)):
                self.r.m.adc[k] = self.saved[j]
            self.r.note("ADC model disabled")

    def close(self):
        if self.r:
            self.r.buzzer.stop()
        if self.bridge:
            self.bridge.close()
        self.root.destroy()

    def save_state(self):
        from rig_state import save

        self.setrun(False)
        require(not self.bridge and not self.failed, "Disable TCP and use a healthy paused rig.")
        path = filedialog.asksaveasfilename(
            title="New named simulator state (includes EEPROM)",
            defaultextension=".sperig", filetypes=[("Simulator state", "*.sperig")],
            initialfile=f"{Path(self.path).stem}-{int(self.r.time)}.sperig")
        if not path:
            return
        controls = dict(caps=[x.get() for x in self.caps], params=[x.get() for x in self.params],
                        side=self.side.current(), saved=getattr(self, "saved", None),
                        sweep=self.sweep, profiles=self.profiles)
        save(self.r, path, controls)
        self.backup_label.config(text=f"Saved simulator state   {Path(path).name}")

    def load_state(self):
        from rig_state import load

        self.setrun(False)
        require(not self.bridge, "Disable TCP before restoring a state.")
        path = filedialog.askopenfilename(
            title="Restore simulator state", filetypes=[("Simulator state", "*.sperig")])
        if not path:
            return
        candidate, controls = load(self.images, path)
        require(controls is not None, "Select a state saved by the graphical panel.")
        if not messagebox.askyesno("Load simulator state",
                f"Replace the current simulation and virtual EEPROM with {Path(path).name}? "
                f"Restores {candidate.time:g} ms and PTT mask {candidate.ptt}. Execution stays paused."):
            return
        self.attach_flash(candidate)
        self.r.buzzer.stop()
        if self.bench:
            self.bench.win.destroy()
            self.bench = None
        self.r = candidate
        self.saved = controls["saved"]
        self.profiles = controls["profiles"]
        self.sweep = controls["sweep"]
        for var, value in zip(self.caps, controls["caps"]):
            var.set(value)
        for entry, value in zip(self.params, controls["params"]):
            entry.delete(0, "end")
            entry.insert(0, value)
        self.side.current(controls["side"])
        q = candidate.plant
        self.follow.set(int(bool(q and q.loads.follow)))
        self.auto.set(int(bool(q and q.fans)))
        for i, var in enumerate(self.stalls):
            var.set(int(bool(q and q.fans and i in q.fans.failed)))
        self.ptt.current(candidate.ptt)
        self.link.config(text="Cut link" if candidate.link else "Reconnect")
        self.previous, self.lines = {}, deque(maxlen=6)
        self.last = candidate.n
        self.failed = False
        self.setrun(False)
        self.origin = time.monotonic()
        self.backup_label.config(text=f"Loaded simulator state   {Path(path).name}")
        self.draw()

    def attach_flash(self, rig):
        rig.flash = self.pair
        for chip, flash, b in zip((rig.m, rig.p), self.pair.chips, self.images):
            chip.u.mem_map(PF + 0x40000, 0x40000)
            chip.u.mem_write(PF + len(b), bytes(flash.pf[len(b) :]))
            chip.u.mem_protect(PF, 0x80000, 5)

    def reset(self, ee, fixture=False):
        if self.r:
            self.r.buzzer.stop()
        if self.bridge:
            self.tcp()
        for c in self.caps:
            c.set(0)
        self.r = None
        gc.collect()
        self.sweep = None
        for v in [self.follow, self.auto, *self.stalls]:
            v.set(0)
        self.r = Rig(self.images, ee)
        if getattr(self, 'scope_win', None):
            self.scope_win.attach()
        if fixture and ee is None and "fixture_identity" in self.spec:
            self.r.m.ee[156] = self.spec["fixture_identity"]
        self.attach_flash(self.r)
        self.ptt.current(0)
        self.running = True
        self.failed = False
        self.play.config(text="Pause")
        self.link.config(text="Cut link")
        self.last = 0
        self.previous = {}
        self.lines = deque(maxlen=6)
        self.nextdraw = 0
        self.pacer = None
        self.origin = time.monotonic()
        self.draw()

    def setrun(self, v):
        self.pacer = None
        self.running = v and not self.failed
        self.play.config(text="Pause" if self.running else "Run")

    def toggle(self):
        self.setrun(not self.running)

    def advance(self, n):
        if self.failed:
            return
        try:
            for i in range(n):
                if self.bridge:
                    self.bridge.poll(self.r)
                if self.r.time % 10 == 0:
                    for i, c in enumerate(self.caps):
                        if c.get():
                            self.r.p.flag(0x81030, 1 << (5 + 4 * i))
                self.r.step()
        except Exception as e:
            self.failed = True
            self.setrun(False)
            messagebox.showerror(
                "Execution stopped",
                f"{e}\nMain {self.r.m.last:08X}   Peer {self.r.p.last:08X}\nExport the trace or restart.",
            )

    def step(self, n=1):
        self.setrun(False)
        self.advance(n)
        self.draw()

    def cut(self):
        self.r.link = not self.r.link
        self.r.note("SPI linked " + str(self.r.link))
        self.link.config(text="Cut link" if self.r.link else "Reconnect")

    def loop(self):
        start = time.monotonic()
        t = self.r.time
        mode = self.speed.current()
        if mode != 4:
            self.pacer = None
        elif self.running and self.pacer is None:
            from timeline import Pacer
            self.pacer = Pacer(t)
        if self.running:
            while (
                time.monotonic() - start < 0.018
                and self.running
                and (self.pacer.lead(self.r.time + 0.5) <= 0 if self.pacer else (not mode or self.r.time - t < 1))
            ):
                self.advance(1)
        if start >= self.nextdraw:
            self.draw()
            self.nextdraw = start + 0.12
        rate = [0, 0.1, 0.05, 0.01, 0][mode]
        wait = (
            int((self.r.time - t) / rate - 1000 * (time.monotonic() - start))
            if rate
            else 1
        )
        self.root.after(max(1, min(100, wait)) if self.running else 60, self.loop)

    def draw(self):
        r = self.r
        m = r.m
        p = r.p
        if self.bench and self.bench.win.state() != "withdrawn":
            self.bench.draw()
        arm, slots, hint = self.log_controls()
        self.arm_log.config(state="normal" if arm else "disabled")
        self.show_slots.config(state="normal" if slots else "disabled")
        self.log_hint.config(text=hint)
        self.clock.config(
            text=f"{r.time:8.1f} ticks   "
            + ("RUN" if self.running else "HALT" if self.failed else "PAUSE")
        )
        self.img = tk.PhotoImage(data=picture(m), format="PPM").zoom(3)
        if not r.board.live:
            self.img.blank()
        self.display.config(image=self.img)
        for mask, l in self.leds:
            l.config(
                fg=SUB if not r.board.live or m.led & mask or not m.writes else GOLD
            )
        self.stat.config(text=f"{r.n:7d} words   unread {r.lost:4d}   LED {m.led:02X}")
        pin, report, age, ram = r.remote_status()
        received = "none" if report is None else f"{report} ({age:.1f} ticks ago)"
        restart = r.spi_restart
        waiting = restart is not None and restart.report is None
        if waiting and report is not None:
            received += " cached"
        unread = report is not None and m.read_remote != m.last_remote
        if unread and not waiting:
            received += " unread"
        self.restart_line.config(
            text=restart.summary() if restart else "Reset M or Reset P on the board to time SPI2 recovery",
            fg=GOLD if restart and (restart.match is None or restart.read is None) else SUB,
        )
        self.remote_line.config(
            text=(f"Remote hold   /RG15 {pin}   last RX 07 {received}   CPU1 RAM {ram if ram is not None else '?'}"
                  if r.board.live else "Remote hold   board off"),
            fg=GOLD if not r.link or waiting or unread or not (pin == report == ram) else TEAL,
        )
        for i, t, a, b, _, _, _, _, main_rx, peer_rx in reversed(list(self.tail())):
            for d, v in [("M → P", a), ("P → M", b)]:
                accepted = peer_rx if d == "M → P" else main_rx
                key = (d, v >> 26)
                changed = self.previous.get(key) != (v, accepted)
                self.previous[key] = (v, accepted)
                if (
                    self.filter.current() == 2
                    or v
                    and (changed or self.filter.current())
                ):
                    self.lines.append(
                        f"{t:8.1f}   {d}    {v:08X}    {v>>26:02X}    {decode(v) if accepted else 'DROPPED'}"
                    )
        self.last = r.n
        for box, data in [(self.log, "\n".join(self.lines)), (self.output, self.tx())]:
            box.config(state="normal")
            box.delete("1.0", "end")
            box.insert("end", data)
            box.config(state="disabled")
        try:
            a = int(self.addr.get(), 16)
            data = self.read(a, min(48, (len(self.r.m.ee) if self.which.current() == 2 else 65536) - a))
            self.mem.config(
                text="\n".join(
                    f"{a+j:04X}    " + data[j : j + 16].hex(" ").upper()
                    for j in range(0, len(data), 16)
                )
            )
        except Exception:
            self.mem.config(text="Invalid offset. RAM ends at FFFF, EEPROM at 3FFFF.")
        c = (p, m)[self.who.current()]
        self.inputs.config(
            text=f"RG15={p.pins(6)>>15}     ADC   " + " ".join(map(str, c.adc))
        )
        q = r.plant
        self.modelinfo.config(
            text=(
                "RF bench: no usable load. Detector inputs suppressed."
                if q and q.drive and not getattr(q.loads, "valid", False)
                else (
                    f"{q.source[:16]}   Load SWR {swr(q.load):.2f}    ATU SWR {swr(q.z):.2f}    L/C/side {q.lc}    Sink {q.temp:.1f} °C\nAN0 {m.adc[0]}    AN1 {m.adc[1]}    AN5 {m.adc[5]}    Cooling {q.cooling:.0%}"
                    if q
                    else "Off   •   Synthetic AN0–3 and AN5. Set the model frequency separately from CAT."
                )
            )
        )
        self.flashinfo.config(
            text=f"Program readback matched  {len(self.images[0])//1024} + {len(self.images[1])//1024} KiB     EEPROM 009C = {m.ee[156]:02X}\nBoot/config sentinels intact at install     Entry +1000     SPI exchanges {r.n}"
        )
        self.fantext.config(
            text=(
                " ".join(f"{i}:{s.name}" for i, s in self.profiles.items())[:75]
                + "\n"
                + (q.loads.status if q and q.loads.follow else "Manual frequency")
                + "   RPM "
                + (
                    " ".join(str(round(v)) for v in q.fans.rpm)
                    if q and q.fans
                    else "off"
                )
            )
        )
        note = r.notes[-1][1] if r.notes else "No host input"
        self.msg.config(
            text=f"M {m.u.reg_read(PC):08X}    P {p.u.reg_read(PC):08X}    EEPROM writes {len(m.changes)}    {note[:31]}"
        )

    def tail(self):
        for rec in reversed(self.r.trace):
            if rec[0] <= self.last:
                break
            yield rec

    def target(self):
        return [(self.r.m, 1), (self.r.p, 1), (self.r.p, 0), (self.r.m, 0)][
            self.route.current()
        ]

    def tx(self):
        c, j = self.target()
        q = c.tx[j]
        return f"TX  {len(q)} bytes   •   last 371\n" + q[-371:].hex(" ").upper()

    def send(self):
        b = bytes.fromhex(self.hex.get())
        if not 1 <= len(b) <= 32:
            raise ValueError("Use 1–32 bytes per input")
        c, j = self.target()
        self.r.send(b, j, c.peer)

    def tcp(self):
        if self.bridge:
            self.bridge.close()
            self.bridge = None
        else:
            self.bridge = Bridge(17332)
        self.sock.config(
            text="Disable TCP 17332" if self.bridge else "Enable TCP 17332"
        )

    def read(self, a, n):
        if not 0 <= a < (len(self.r.m.ee) if self.which.current() == 2 else 65536):
            raise ValueError("Invalid address")
        i = self.which.current()
        return (
            self.r.m.ee[a : a + n]
            if i == 2
            else (self.r.m, self.r.p)[i].u.mem_read(a, n)
        )

    def write(self):
        if self.running:
            raise ValueError("Pause before editing virtual memory")
        a = int(self.addr.get(), 16)
        b = bytes.fromhex(self.val.get())
        if not b or a < 0 or a + len(b) > (len(self.r.m.ee) if self.which.current() == 2 else 65536):
            raise ValueError("Invalid range")
        i = self.which.current()
        if i == 2:
            from ee_edit import Edit
            return self.apply_edit(Edit(bytes(self.r.m.ee), a, b), "Raw bytes (may include identity or calibration)")
        else:
            (self.r.m, self.r.p)[i].u.mem_write(a, b)
        self.r.note(f"{self.which.get()} {a:04X} ← {b.hex()}")

    def toggle_pref(self):
        from ee_edit import preference
        try:
            self.apply_edit(preference(self.r.m.ee, self.pref.get()), self.pref.get())
        except ValueError as e:
            messagebox.showinfo("Preference", str(e))

    def apply_edit(self, edit, title):
        if self.running:
            raise ValueError("Pause the emulator before editing")
        rig = self.r
        if not messagebox.askokcancel("Virtual EEPROM only", title + "\n" +
                edit.preview() + "\nSave checkpoint, apply and verify?"):
            return
        if self.running or rig is not self.r:
            raise ValueError("Simulation changed during preview")
        self.last_backup = edit.commit(rig.m.ee, Path.home() / "SPE-Startup-Lab" / "checkpoints", self.path)
        self.backup_label.config(text=f"Verified. Restart to reload. Backup {self.last_backup.name}")
        rig.note(f"EEPROM edit {edit.offset:05X} verified")
        self.draw()

    def save(self):
        path = filedialog.asksaveasfilename(defaultextension=".eep")
        if path:
            Path(path).write_bytes(self.r.m.ee)

    def load(self):
        path = filedialog.askopenfilename(title="Restart with a 256 KiB or legacy 64 KiB virtual EEPROM")
        if path:
            b = Path(path).read_bytes()
            if len(b) not in (65536, 262144):
                raise ValueError("Expected 64 or 256 KiB")
            self.reset(b)

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv")
        if path:
            self.r.export(path)

    def snapshot(self):
        path = filedialog.asksaveasfilename(defaultextension=".png")
        if path:
            self.img.write(path, format="png")

    def adc(self):
        v = int(self.ad.get())
        if not 0 <= v <= 1023:
            raise ValueError("ADC range 0–1023")
        c = (self.r.p, self.r.m)[self.who.current()]
        c.adc[self.ch.current()] = v
        self.r.note(f"{self.who.get()} AN{self.ch.get()}={v}")

    def rg(self):
        if self.r.board.schematic:
            raise ValueError("Wake circuit owns RG15")
        p = self.r.p
        p.port[6] = p.port.get(6, 0) ^ 32768
        self.r.note(f"RG15={p.port[6]>>15}")

    def civ(self):
        v = int(self.freq.get())
        if not 0 < v < 10000000:
            raise ValueError("Invalid frequency")
        self.r.send(
            bytes.fromhex("fefe00a400")
            + bytes.fromhex(f"{v*1000:010d}")[::-1]
            + b"\xfd",
            1 - self.radio.current(),
            True,
        )


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    path = (
        sys.argv[1]
        if len(sys.argv) > 1
        else filedialog.askopenfilename(
            title="Choose a catalogued package",
            filetypes=[("SPE", "*.pk1 *.pk2 *.pk3 *.pk4 *.pk5")],
        )
    )
    if path:
        try:
            Panel(root, path)
        except Exception as e:
            messagebox.showerror("Startup error", str(e))
            raise
        root.deiconify()
        root.mainloop()
