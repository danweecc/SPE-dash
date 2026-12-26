"""Virtual cable state and experimental routing into PORT reads."""


class Connectors:
    names = (
        "USB attached",
        "USB open",
        "DTR",
        "RTS",
        "REMOTE ON",
        "CAT2 ON*",
        "Aux 2",
        "Aux 3",
    )

    def __init__(self, r):
        self.r = r
        self.level = [True, True] + [False] * 6
        self.routes = {}
        self.timers = {}
        self.sequence = []

    @property
    def online(self):
        return all(self.level[:2])

    def effective(self, i):
        return self.level[i] and (
            self.online if i in (2, 3) else self.level[0] if i == 1 else True
        )

    def set(self, i, value, ticks=0):
        if ticks and not 0 < ticks <= 60000:
            raise ValueError("Pulse duration 1–60000 ticks")
        old = self.level[i]
        self.timers.pop(i, None)
        if ticks:
            self.timers[i] = (self.r.time + ticks, old)
        self.level[i] = bool(value)
        self.refresh()
        self.r.note(
            f"{self.names[i]} {int(value)}" + (f" for {ticks} ticks" if ticks else "")
        )

    def kterm(self):
        if not self.online:
            raise ValueError("Connect and open USB first")
        self.sequence = [
            (self.r.time + t, d, s)
            for t, d, s in [
                (0, True, False),
                (0, False, True),
                (1000, True, False),
                (3000, False, False),
            ]
        ]
        self.tick()

    def tick(self):
        while self.sequence and self.r.time >= self.sequence[0][0]:
            _, d, s = self.sequence.pop(0)
            self.set(2, d)
            self.set(3, s)
        for i, (at, old) in list(self.timers.items()):
            if self.r.time >= at:
                self.set(i, old)

    def route(self, i, pin, invert):
        if pin:
            if pin == "P RG15" and self.r.board.schematic:
                raise ValueError("P RG15 used by wake circuit")
            if pin in [p for j, (p, _) in self.routes.items() if j != i]:
                raise ValueError("Pin already assigned")
            if (
                pin in ("P RF12", "P RD14")
                or pin.startswith("M RB")
                and 10 <= int(pin[4:]) <= 14
            ):
                raise ValueError("Reserved for the dedicated PTT or keypad controls")
            self.routes[i] = (pin, invert)
        else:
            self.routes.pop(i, None)
        self.refresh()
        self.r.note(f"{self.names[i]} → {pin or 'unwired'} invert={int(invert)}")

    def refresh(self):
        for cpu in [self.r.m, self.r.p]:
            cpu.overrides.clear()
        for i, (pin, invert) in self.routes.items():
            cpu = self.r.m if pin[0] == "M" else self.r.p
            port = ord(pin[3]) - 65
            bit = 1 << int(pin[4:])
            mask, v = cpu.overrides.get(port, (0, 0))
            cpu.overrides[port] = (
                mask | bit,
                v | (bit if self.effective(i) ^ invert else 0),
            )


class Wiring:
    def __init__(self, ui, parent):
        from panel import row, label, btn, pick, field, TEAL, GOLD, SUB, BG

        self.ui = ui
        self.rows = []
        self.io = None
        label(row(parent, BG), "01    Virtual USB and control lines", TEAL, 12)
        label(
            row(parent),
            "Line                 Level       Action       Pulse       Test pin      Asserted",
            SUB,
            10,
            True,
        )
        pins = ["Unwired"] + [
            f"{cpu} R{port}{j}" for cpu in "MP" for port in "ABCDEFG" for j in range(16)
        ]
        for i, n in enumerate(Connectors.names):
            w = row(parent)
            label(w, n).configure(width=13)
            state = label(w, "", GOLD, 10, True)
            state.configure(width=6)
            btn(w, "Toggle", lambda i=i: self.change(i, False))
            btn(w, "Pulse", lambda i=i: self.change(i, True))
            pin = pick(w, pins, 9)
            pol = pick(w, ["High", "Low"], 6)
            for widget in (pin, pol):
                widget.bind("<<ComboboxSelected>>", lambda e, i=i: self.route(i))
            self.rows.append((state, pin, pol))
        w = row(parent)
        label(w, "Pulse ticks")
        self.duration = field(w, "500", 6)
        btn(w, "KTerm lines", lambda: self.ui.r.io.kterm())
        btn(w, "Request LCD", lambda: self.ui.r.command(128))
        btn(w, "Reset lines", self.reset)
        self.summary = label(row(parent), "", TEAL, 10, True)
        label(
            row(parent, BG), "02    GPIO monitor    •    M main   /   P peer", TEAL, 12
        )
        self.ports = label(row(parent), "", SUB, 10, True)
        self.ports.configure(justify="left")
        label(
            row(parent),
            "Test routing is hypothetical. Unwired lines cannot power the CPUs.",
            GOLD,
            9,
        )

    def reset(self):
        r = self.ui.r
        r.io = Connectors(r)
        r.io.refresh()
        self.draw()

    def change(self, i, pulse):
        c = self.ui.r.io
        ticks = int(self.duration.get()) if pulse else 0
        if pulse and (ticks < 1 or i in c.timers):
            raise ValueError("Use a positive duration and wait for the current pulse")
        if i < 4:
            c.sequence.clear()
        c.set(i, not c.level[i], ticks)
        self.draw()

    def route(self, i):
        _, pin, pol = self.rows[i]
        try:
            self.ui.r.io.route(
                i, pin.get() if pin.current() else None, bool(pol.current())
            )
        except ValueError:
            self.io = None
            raise
        finally:
            self.draw()

    def draw(self):
        r = self.ui.r
        c = r.io
        for i, (state, pin, pol) in enumerate(self.rows):
            if self.io != c:
                p, v = c.routes.get(i, ("Unwired", False))
                pin.set(p)
                pol.current(int(v))
            state.config(
                text=("ON" if c.effective(i) else "held" if c.level[i] else "off")
                + ("*" if i in c.timers else "")
            )
        self.io = c
        self.summary.config(
            text=f"USB {'open' if c.online else 'blocked'}    Main UART2 TX {len(r.m.tx[1])} bytes    * timed pulse"
        )
        self.ports.config(
            text="     A    B    C    D    E    F    G\n"
            + "\n".join(
                n + "  " + " ".join(f"{cpu.pins(j)&65535:04X}" for j in range(7))
                for n, cpu in zip("MP", [r.m, r.p])
            )
        )
