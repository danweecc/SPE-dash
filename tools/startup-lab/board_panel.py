"""Controls for the experimental external board."""

from panel import tk, row, label, btn, field, pick, TEAL, GOLD, SUB, INK, BG, CARD


class BoardPanel:
    def __init__(self, u, parent):
        self.u = u
        self.last = None
        self.toggles = {}

        def section(s):
            label(row(parent, BG), s, TEAL, 11)

        def check(w, title, k):
            v = tk.IntVar()
            self.toggles[k] = v
            tk.Checkbutton(
                w,
                text=title,
                variable=v,
                bg=CARD,
                fg=INK,
                selectcolor=BG,
                activebackground=CARD,
                activeforeground=TEAL,
                command=lambda: self.change(k, v.get()),
            ).pack(side="left")

        section("01    Power sequence    •    2011 2K reference circuit")
        w = row(parent)
        check(w, "Wake circuit", "schematic")
        check(w, "RS232 DTR cable", "rs232")
        check(w, "AC", "mains")
        check(w, "Logic", "logic")
        check(w, "PA", "pa")
        label(w, "Grace")
        self.grace = field(w, "1500", 5)
        w = row(parent)
        btn(w, "Front ON", lambda: u.r.board.on())
        btn(w, "KTerm", lambda: u.r.io.kterm())
        btn(w, "Hard cut", lambda: u.r.board.off(), "#8c4140")
        btn(w, "Reset M", lambda: u.r.reset_cpu(0))
        btn(w, "Reset P", lambda: u.r.reset_cpu(1))
        self.wake = label(row(parent), "", GOLD, 10, True)
        section("02    Supply and RF    •    illustrative transfer functions")
        w = row(parent)
        self.model = pick(w, ["Manual", "RSP-2000-48", "RSP-3000-48"], 14)
        self.model.bind("<<ComboboxSelected>>", self.preset)
        self.fields = []
        for name, x in zip(["V", "A", "Eff %", "Delay"], [48, 25, 55, 25]):
            label(w, name)
            self.fields.append(field(w, str(x), 4))
        w = row(parent)
        check(w, "Use LOW / MID / MAX gains (dB)", "levels")
        self.gains = [field(w, str(v), 4) for v in [3, 6, 9]]
        btn(w, "Apply", self.apply, "#156558")
        w = row(parent)
        check(w, "Follow RF0", "track")
        check(w, "Active high", "active_high")
        check(w, "Supply ADCs", "supply")
        check(w, "TMR4 + IC1", "counter")
        self.ps = label(row(parent), "", TEAL, 10, True)
        section("03    Fans and faults")
        w = row(parent)
        self.fan = pick(w, ["Auto", "Shared", "Dual"], 9)
        self.fan.bind("<<ComboboxSelected>>", self.fans)
        check(w, "FAN5 edges", "fan5")
        check(w, "PSU fan", "PSU fan")
        check(w, "PSU thermal", "PSU thermal")
        w = row(parent)
        for name in ("Drive trip", "SWR trip", "AL high", "Temp2", "Temp3"):
            check(w, name, name)
        w = row(parent)
        check(w, "Main temp high", "bad_temp")
        check(w, "RD9 low", "RD9 low")
        check(w, "Freeze L/C", "stuck")
        btn(w, "Toggle SPI", u.cut)
        w = row(parent)
        check(w, "Relay feedback", "contacts")
        self.delays = []
        for name, default in [("Pull ms", 5), ("Drop", 3), ("Bounce", 0)]:
            label(w, name)
            self.delays.append(field(w, str(default), 4))
        label(w, "Stuck")
        self.jam = pick(
            w,
            ["None"]
            + [
                f"{prefix}{bit}"
                for prefix, size in (("L", 7), ("C", 10), ("ANT", 6), ("F", 8))
                for bit in range(size)
            ]
            + ["C_IN", "C_OUT", "K_OUT"],
            7,
        )
        self.jam.current(0)
        self.jam.bind("<<ComboboxSelected>>", self.jam_contact)
        self.contact_line = label(row(parent), "", TEAL, 9, True)
        self.monitor = label(row(parent), "", INK, 10, True)
        self.monitor.configure(width=64, height=4, justify="left")
        label(
            row(parent),
            "RF, sensor and fan simulation use the active Load & heat model.",
            SUB,
            9,
        )

    def preset(self, e):
        for field, v in zip(
            self.fields, [48, [25, 42, 62.5][self.model.current()], 55, 25]
        ):
            field.delete(0, "end")
            field.insert(0, str(v))

    def fans(self, e):
        self.u.r.board.pwm = self.fan.get() if self.fan.current() else False

    def jam_contact(self, event=None):
        rack = self.u.r.board.contacts
        if rack:
            name = self.jam.get()
            rack.stuck = set() if name == "None" else {name}
            self.u.r.note("Stuck contact " + name)

    def change(self, k, on):
        r = self.u.r
        b = r.board
        try:
            if k == "schematic":
                b.mode(bool(on))
            elif k == "contacts":
                from relay_bank import Contacts, Timing

                b.contacts = (
                    Contacts(Timing(*(float(v.get()) for v in self.delays)))
                    if on
                    else None
                )
                self.jam_contact()
            elif k == "stuck":
                if on and not r.plant:
                    raise ValueError("Apply RF or enable the ADC model first")
                b.stuck = r.plant.lc if on else None
            elif k == "levels":
                self.apply()
            elif k == "supply":
                if on:
                    if b.pa_model:
                        raise ValueError("Release PA simulation first")
                    b.saved_adc = r.p.adc.copy()
                else:
                    for j in [0, 1, 2, 3, 4, 5, 8]:
                        r.p.adc[j] = b.saved_adc[j]
                b.supply = bool(on)
            elif hasattr(b, k):
                setattr(b, k, bool(on))
            elif on:
                b.faults.add(k)
            else:
                b.faults.discard(k)
            b.record(f"{k} {on}")
        except Exception:
            self.toggles[k].set(not on)
            raise

    def apply(self):
        b = self.u.r.board
        g = [float(x.get()) for x in self.gains]
        if not all(0 <= v <= 40 for v in g):
            raise ValueError("Gain 0–40 dB")
        grace = int(self.grace.get())
        if not 0 <= grace <= 10000:
            raise ValueError("Grace 0–10000 ticks")
        b.grace = grace
        b.configure(*[float(x.get()) for x in self.fields])
        b.gains = g if self.toggles["levels"].get() else None
        if b.psu != self.model.get():
            b.on_time = None
        b.psu = self.model.get()
        b.record(f"{b.psu} {b.volts:g} V {b.limit:g} A")

    def draw(self):
        r = self.u.r
        b = r.board
        if self.last != b:
            self.last = b
            for k, v in self.toggles.items():
                v.set(int(bool(getattr(b, k, False))))
            self.grace.delete(0, "end")
            self.grace.insert(0, "1500")
            self.jam.current(0)
            self.model.current(0)
            self.fan.set(b.pwm or "Auto")
            self.preset(None)
        rack = b.contacts
        if rack:
            l, c, side = rack.network
            self.contact_line.config(
                text=f"L {l}  C {c}  side {side}  K {int(rack.k_out)}  ANT {rack.antenna}  filter {rack.bits('F', 8):02X}  pending {len(rack.pending)}"
            )
        else:
            self.contact_line.config(
                text="Set times before enabling. Contact delays are illustrative."
            )
        state = "RUN" if b.live else "RAMP" if b.latch else "OFF"
        self.wake.config(
            text=f"{state}   ISO2 {int(b.opto)}    remote {int(b.remote)}    RG15 {r.p.pins(6) >> 15}    PM2 {int(bool(r.m.pm & 4))}   RF0 {int(b.rc)}"
        )
        self.ps.config(
            text=f"{b.vout:5.1f} V    {b.amps:5.2f} A   limiting {b.alc:3.0%}   TMR4 {b.count}   IC1 {r.m.irqs[5]}"
        )
        p = r.p
        self.monitor.config(
            text=f"OC1 {p.c.get(0x1F803020)}   OC3 {p.c.get(0x1F803220)}   PR3 {p.c.get(0x1F800A20)}   FAN5 edges {b.pulses}\nPeer AN0–5 {p.adc[:6]}  AN8 {p.adc[8]}\n"
            + "\n".join(f"{t:8.1f}  {s}" for t, s in b.events[-2:])
        )
