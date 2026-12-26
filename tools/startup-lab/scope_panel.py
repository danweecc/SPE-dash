from panel import tk, row, label, btn, pick, TEAL, GOLD, SUB, INK, BG, filedialog


class Scope:
    def __init__(self, u, parent):
        self.u = u
        self.last = None
        label(
            row(parent, BG), "01    CPU1 buzzer    •    RD3 / OC4 and Timer 2", TEAL, 11
        )
        w = row(parent)
        import scope
        btn(w, "Scope", lambda: scope.show(self.u))
        self.sound = btn(w, "Enable sound", self.toggle)
        btn(w, "Save last minute as WAV", self.export)
        self.beeps = label(row(parent), "", INK, 10, True)
        self.beeps.config(width=64, height=4, justify="left")
        label(
            row(parent, BG), "02    Frequency meter    •    RD0, RC3 and RD8", TEAL, 11
        )
        w = row(parent)
        self.mode = pick(
            w, ["Effective /8 (inferred)", "Pin 7 /4 (drawing)", "Direct by firmware"], 24
        )
        self.mode.bind("<<ComboboxSelected>>", self.change)
        label(w, "Enable TMR4 + IC1 in Power and faults", SUB, 9)
        self.gate = label(row(parent), "", INK, 10, True)
        self.gate.config(height=3, justify="left")
        label(row(parent, BG), "03    Bias, comparator inputs and SPI1", TEAL, 11)
        self.trip = btn(row(parent), "Enable 2K comparator approximation", self.switch)
        self.status = label(row(parent), "", GOLD, 10, True)
        self.status.config(height=3, justify="left")
        self.log = label(row(parent), "", INK, 10, True)
        self.log.config(height=5, justify="left")
        label(
            row(parent),
            "Approximation only. ALC voltages and bias dynamics are uncalibrated.",
            SUB,
            9,
        )

    def change(self, e):
        b = self.u.r.board
        from meter import Divider

        b.divider = Divider()
        b.gated = self.mode.current() != 2
        b.divider.divide = 4 if self.mode.current() == 1 else 8

    def toggle(self):
        a = self.u.r.buzzer
        a.error = ""
        a.listen = not a.listen
        self.draw()

    def switch(self):
        b = self.u.r.board
        b.analog = not b.analog
        self.draw()

    def export(self):
        path = filedialog.asksaveasfilename(defaultextension=".wav")
        if path:
            self.u.r.buzzer.export(path, self.u.r.time)

    def draw(self):
        r = self.u.r
        m = r.m
        b = r.board
        if self.last != b:
            self.last = b
            self.mode.current((1 if b.divider.divide==4 else 0) if b.gated else 2)
        a = r.buzzer
        self.sound.config(text="Mute" if a.listen else "Enable sound")
        self.beeps.config(
            text=(
                a.error[:60]
                or f"{a.pitch:.0f} Hz now    {len(a.history)} completed tones    {a.pb/1e6:g} MHz PBCLK"
            )
            + "\n"
            + "\n".join(
                f"{t:7.1f}    {h:7.1f} Hz   {d:.0%}    {e-t:.1f} ticks"
                for t, e, h, d in a.history[-3:]
            )
        )
        self.gate.config(
            text=f"RD0 {m.lines.get(3,0)&1}   Last count {b.count}   IC1 services {m.irqs[5]}\n"
            + (
                "\n".join(
                    f"{t:.1f}    {w:.6f} ms open    {n} edges"
                    for t, w, n in b.divider.windows[-2:]
                )
                if b.gated
                else f"Direct TMR4 count, {m.rf_profile['mult']} kHz per count"
            )
        )
        self.trip.config(
            text=("Disable" if b.analog else "Enable") + " 2K comparator approximation"
        )
        f = m.lines.get(5, 0)
        g = m.lines.get(6, 0)
        p = m.pins(0)
        self.status.config(
            text=f"/PW_IN_PROT {p>>14&1}    /SWR1_PROT {p>>15&1}   /BIAS {f>>1&1}   /PTT1 {r.p.pins(5)>>12&1}   /PTT2 {r.p.pins(3)>>14&1}\n/ALC1 {g&1}    /ALC2 {g>>1&1}    /CS {g>>12&1}    pot codes {m.pots}\n"
            + f"VPA select {r.p.lines.get(6, 0)&3:02b}   Power code {b.power_index}   "
            + ("Bias cut requested   " if b.analog and b.comparators.inhibit else "")
            + (", ".join(sorted(b.trip)) or "No comparator pin")
        )
        self.log.config(
            text="CPU1 ticks     SPI1 PC      Data\n"
            + "\n".join(
                f"{t:10.1f}     +{pc:05X}       {w:04X}"
                for t, pc, w in list(m.spi1)[-4:]
            )
        )
