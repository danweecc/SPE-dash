"""Local RF stimulus window. No device access."""

from panel import (
    tk,
    filedialog,
    row,
    label,
    btn,
    field,
    pick,
    CARD,
    BG,
    SUB,
    INK,
    TEAL,
    GOLD,
    Sweep,
)
from plant import Drive, Plant, swr, gamma
from feedback import Dummy
from detector import Detector, PROFILES
from rf_network import Network


class Bench:
    def __init__(self, ui):
        self.ui = ui
        self.win = t = tk.Toplevel(ui.root)
        t.title("SPE  /  RF bench     •     Simulation")
        t.configure(bg=BG, padx=12, pady=8)
        t.protocol("WM_DELETE_WINDOW", self.hide)
        from tkinter import ttk
        from connectors import Wiring

        tabs = ttk.Notebook(t)
        tabs.pack(fill="both", expand=True)
        t = tk.Frame(tabs, bg=BG)
        io = tk.Frame(tabs, bg=BG)
        tabs.add(t, text=" RF and antennas ")
        tabs.add(io, text=" USB / pins ")
        self.wiring = Wiring(ui, io)
        from board_panel import BoardPanel

        board = tk.Frame(tabs, bg=BG)
        tabs.add(board, text=" Power / faults ")
        self.board = BoardPanel(ui, board)
        from bus_panel import BusPanel

        buses = tk.Frame(tabs, bg=BG)
        tabs.add(buses, text=" I2C / filters ")
        self.buses = BusPanel(ui, buses)
        from scope_panel import Scope

        scope = tk.Frame(tabs, bg=BG)
        tabs.add(scope, text=" Buzzer / ALC ")
        self.scope = Scope(ui, scope)
        from pa_tab import PATab

        pa = tk.Frame(tabs, bg=BG)
        tabs.add(pa, text=" PA rails ")
        from pa_supply import profiles
        mapped = ui.r.m.spec["sha"] in profiles()
        self.pa = PATab(ui, pa) if mapped else None
        from observer_tab import ObserverTab

        obs = tk.Frame(tabs, bg=BG)
        tabs.add(obs, text=" Heat / monitor ")
        self.observer = ObserverTab(ui, obs) if mapped else None
        if not mapped:
            for frame in (pa, obs):
                label(row(frame), "No verified PA or thermal profile for this firmware.", GOLD)
        label(row(t, BG), "01    Radio source", TEAL, 12)
        w = row(t)
        self.port = pick(w, ["IN 1", "IN 2"], 6)
        label(w, "kHz")
        self.freq = field(w, "7148", 7)
        label(w, "Drive W")
        self.power = field(w, "5", 6)
        label(w, "PA gain dB")
        self.gain = field(w, "0", 5)
        w = row(t)
        label(w, "ALC")
        self.alc = pick(w, ["Legacy", "Connected", "Open cable", "Slow radio"], 13)
        label(w, "Detector")
        self.detector = pick(w, ["Ideal", *PROFILES], 10)
        label(w, "ATU")
        self.network = pick(w, ["Ideal", "Lossy"], 7)
        w = row(t)
        self.cat = tk.IntVar(value=1)
        tk.Checkbutton(
            w,
            text="Send CI-V on Apply",
            variable=self.cat,
            bg=CARD,
            fg=INK,
            selectcolor=BG,
            activebackground=CARD,
            activeforeground=TEAL,
        ).pack(side="left")
        btn(w, "Apply", self.apply, "#156558")
        btn(w, "PTT on", lambda: self.key(True))
        btn(w, "Release", lambda: self.key(False))
        w = row(t)
        btn(w, "RF on", lambda: self.rf(True), "#156558")
        btn(w, "Mute RF", lambda: self.rf(False))
        btn(w, "Stop RF + PTT", self.stop, "#8c4140")
        btn(w, "Release bench", self.release)
        label(row(t, BG), "02    Antenna connections", TEAL, 12)
        self.slots = {}
        for i in range(1, 7):
            w = row(t)
            l = label(w, f"ANT{i}", SUB, 10, True)
            name = label(w, "", INK, 10, True)
            name.configure(width=29)
            self.slots[i] = (l, name)
            btn(w, "S11…", lambda i=i: self.attach(i))
            btn(w, "50 Ω", lambda i=i: self.assign(i, Dummy()))
            btn(w, "Clear", lambda i=i: self.assign(i, None))
        label(row(t, BG), "03    Live hardware readings", TEAL, 12)
        self.status = label(row(t), "", GOLD, 10, True)
        self.status.configure(width=64)
        self.monitor = label(row(t), "", INK, 10, True)
        self.monitor.configure(height=5, width=64, justify="left")
        label(
            row(t, BG),
            "Simulated gain in OPERATE only   •   400 W model ceiling",
            SUB,
            9,
        )

    def assign(self, i, load):
        if load is None:
            self.ui.profiles.pop(i, None)
        else:
            self.ui.profiles[i] = load
        q = self.ui.r.plant
        if q:
            q.loads.last = None
        self.ui.r.note(f"ANT{i} " + (load.name if load else "disconnected"))
        self.draw()

    def attach(self, i):
        path = filedialog.askopenfilename(
            parent=self.win,
            title=f"ANT{i} measured load",
            filetypes=[("S11", "*.s1p *.csv")],
        )
        if path:
            self.assign(i, Sweep(path))

    def apply(self):
        u = self.ui
        d = Drive(
            self.port.current() + 1,
            int(self.freq.get()),
            float(self.power.get()),
            float(self.gain.get()),
        )
        q = u.r.plant
        if not q:
            q = Plant(
                ambient=float(u.params[4].get()),
                speed=float(u.params[5].get()),
                flip=u.side.current() == 0,
            )
            u.saved = [u.r.m.adc[i] for i in (0, 1, 2, 3, 5, 4)]
            u.r.plant = q
        if q.drive and q.drive.port == d.port:
            d.enabled = q.drive.enabled
        elif u.r.ptt and u.r.ptt != d.port:
            self.key(False)
        from radio_alc import RadioALC

        if q.radio:
            u.r.m.adc[4] = u.saved[-1]
        q.radio = RadioALC(self.alc.get()) if self.alc.current() else None
        if self.network.current() and not hasattr(q, "network"):
            q.network = Network()
        elif not self.network.current() and hasattr(q, "network"):
            del q.network
        mode = self.detector.get()
        if mode != getattr(getattr(q, "detector", None), "mode", "Ideal"):
            q.detector = Detector(701, *PROFILES[mode]) if mode in PROFILES else None
            if q.detector:
                q.detector.mode = mode
            u.r.note("Virtual PD1/PR1 detector " + mode)
        q.drive = d
        q.source = "RF bench"
        q.khz = d.khz
        u.sync()
        u.r.note(f"RF IN{d.port} {d.khz} kHz {d.power} W gain {d.gain} dB")
        if self.cat.get():
            u.r.send(
                bytes.fromhex("fefe00a400")
                + bytes.fromhex(f"{d.khz * 1000:010d}")[::-1]
                + b"\xfd",
                2 - d.port,
                True,
            )
        self.draw()

    def current(self):
        q = self.ui.r.plant
        return q.drive if q else None

    def key(self, on):
        if on and not self.current():
            raise ValueError("Apply the source first")
        v = self.current().port if on else 0
        self.ui.ptt.current(v)
        self.ui.r.setptt(v)
        self.draw()

    def rf(self, on):
        d = self.current()
        if not d:
            raise ValueError("Apply the source first")
        d.enabled = on
        self.ui.r.note("RF enabled" if on else "RF muted")
        self.draw()

    def stop(self):
        if self.current():
            self.rf(False)
        self.key(False)

    def release(self):
        if self.current():
            self.stop()
            self.ui.disable_model()
        self.draw()

    def hide(self):
        self.release()
        self.win.withdraw()

    def draw(self):
        u = self.ui
        r = u.r
        self.wiring.draw()
        self.board.draw()
        if self.pa:
            self.pa.draw()
            self.observer.draw()
        self.buses.draw()
        self.scope.draw()
        d = self.current()
        q = r.plant
        route = getattr(q.loads, "route", None) if d else None
        for i, (l, name) in self.slots.items():
            active = route and route[2] == i
            l.config(fg=TEAL if active else SUB)
            a = u.profiles.get(i)
            text = "Disconnected"
            if a:
                text = a.name
                if isinstance(a, Sweep):
                    text = f"{a.name[:14]} {a.freq[0]:g}–{a.freq[-1]:g}"
            name.config(text=text[:29], fg=TEAL if active else INK)
        if not d:
            self.status.config(
                text=(
                    "Bench idle   •   Apply source to start"
                )
            )
            self.monitor.config(
                text="Assign a sweep or 50 Ω to the active antenna.\nApply sends optional CAT. Key PTT and enable RF separately.\nClosing releases bench control."
            )
            return
        self.status.config(
            text=f"IN{d.port}  {d.khz} kHz  {d.power:g} W  +{d.gain:g} dB   PTT {r.ptt or 'off'}   RF {'on' if d.enabled else 'off'}"
        )
        if not route or q.loads.last is None:
            self.monitor.config(text="Waiting for next CPU slice")
            return
        inp, bank, ant = route
        valid = q.loads.valid
        cat = q.loads.freq[inp - 1]
        group = f"Bank {'AB'[bank]}  " if r.m.rf["bank"] is not None else ""
        line = f"IN{inp}  {group}ANT{ant}   CAT {cat} kHz   {q.state}"
        load = (
            f"Load {q.load.real:.2f} {q.load.imag:+.2f}j Ω   SWR {swr(q.load):.2f}   ATU SWR {swr(q.z):.2f}"
            if valid
            else "Missing or out-of-range load   •   RF suppressed"
        )
        power = (
            f"Forward {q.forward:.2f} W   Reflected {q.forward * gamma(q.z) ** 2:.2f} W"
            if valid
            else "Forward 0 W"
        )
        if q.radio:
            power = f"Drive {q.radio.actual:.2f} W   ALC {q.radio.volts:.2f} V   AN4 {r.m.adc[4]}   Fwd {q.forward:.1f} W"
        adc = (
            "Main AN0–3  "
            + "  ".join(str(r.m.adc[i]) for i in range(4))
            + f"    AN5 {r.m.adc[5]}"
        )
        if "antenna_swr" in r.m.rf:
            value = r.m.c.get(r.m.rf["antenna_swr"]) & 65535
            adc += "  CPU1 ANT " + (f"{value / 100:.2f}" if value and q.forward else "--")
        self.monitor.config(
            text="\n".join(
                [
                    line,
                    load,
                    power,
                    adc,
                    f"L / C / side  {q.lc}    Sink {q.temp:.1f} °C",
                ]
            )
        )
