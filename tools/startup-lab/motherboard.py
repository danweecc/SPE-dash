"""Virtual power and signal fixtures. Deliberately separate from PIC state."""


from comparators import Comparators


class Motherboard:
    def __init__(self, r):
        self.r = r
        self.mains = True
        self.logic = True
        self.pa = True
        self.latch = True
        self.live = True
        self.ready = 0
        self.pa_model = None
        self.psu = "Manual"
        self.faults = set()
        self.vout = 0
        self.alarm = False
        self.fault_saved = {}
        self.on_time = None
        self.rc = False
        self.track = False
        self.active_high = False
        self.demand = False
        self.delay = 25
        self.schematic = False
        self.rs232 = False

        self.hold = False
        self.grace = 1500
        self.strap = 0
        self.remote = False
        self.opto = False
        self.button = False
        self.seen = False
        self.expire = None
        self.pwm = False
        self.supply = False
        self.tach5 = 0
        self.fan5 = False
        self.pulses = 0
        self.filters = FilterBoard()
        self.contacts = None
        self.source = "Initial application start"
        self.prev = (False, False, False)

        self.analog = False
        self.comparators = Comparators()
        self.trip = set()
        self.counter = False
        from meter import Divider

        self.divider = Divider()
        self.gated = True
        self.volts = 48.0
        self.limit = 25.0
        self.eff = 0.55
        self.amps = self.alc = 0.0

        self.stuck = None
        self.bad_temp = False

        self.power_index = None
        self.gains = None
        self.count = 0
        self.events = []

    def record(self, s):
        self.events.append((self.r.time, s))
        self.r.note(s)

    def off(self, source="Bench cutoff"):
        if self.latch or self.live:
            self.record(source)
        self.latch = self.live = False
        if self.contacts:
            self.contacts.power_off(self.r.time)
        if self.pa_model:
            self.pa_model.rail = self.pa_model.current = self.pa_model.target = self.pa_model.out = 0
            self.pa_model.enabled = False
            self.pa_model.inject(self)
        self.hold = self.seen = False
        self.amps = self.alc = self.count = self.vout = 0
        self.on_time = None
        self.source = source
        if self.r.plant:
            self.r.plant.forward = 0
            self.r.plant.state = "Unpowered"

    def on(self, source="Bench ON"):
        if self.live or self.latch or not self.mains or not self.logic:
            return
        self.ready = self.r.time + self.delay
        self.expire = self.ready + self.grace
        self.source = source
        self.record(source)
        self.latch = True

    def step(self):
        r = self.r
        d, s, remote = [r.io.effective(i) for i in (2, 3, 4)]
        self.opto = self.mains and s and not d
        self.remote = self.mains and (
            remote or r.io.effective(5) or self.opto or self.rs232 and d
        )
        if self.schematic:
            if self.remote != self.prev[2]:
                self.record(f"Remote bus {int(self.remote)}")
            if self.live:
                h = bool(r.m.pm & 4)
                if h != self.hold:
                    self.record(f"ON_ALIM {int(h)}")
                self.hold = h
                self.seen |= h
            if self.mains and self.logic:
                if self.remote or self.button:
                    self.on(
                        "USB optocoupler"
                        if self.opto
                        else "Remote bus" if self.remote else "Front ON"
                    )
                elif (
                    self.live
                    and not self.hold
                    and (self.seen or self.expire is not None and r.time >= self.expire)
                ):
                    self.off(
                        "ON_ALIM released" if self.seen else "Startup grace expired"
                    )
                elif self.latch and not self.live and r.time < self.ready:
                    self.off("Short wake")
            remote = self.remote
            self.button = False
        pd, ps, pr = self.prev
        self.prev = d, s, remote
        if not self.mains or not self.logic:
            self.off("AC absent" if not self.mains else "Logic supply failed")
            return False

        if self.latch and not self.live and r.time >= self.ready:
            r.reset_cpu(0)
            r.reset_cpu(1)
            self.live = True
            self.record("Logic stable, application pair released")
        if self.schematic:
            r.p.port[6] = (r.p.port.get(6, 0) & ~32768) | (0 if self.remote else 32768)
        if self.live:
            if not r.plant or not self.analog:
                self.trip.clear()
                if self.comparators.inhibit or self.comparators.pins:
                    self.comparators.reset()
            self.rails()
            r.m.i2c.strap = self.strap
            self.filters.update(r)
            if self.contacts:
                self.contacts.update(r.time,r.m.i2c,self.filters)
            for cpu, port, bit, name, value in [
                (r.m, 0, 14, "Drive trip", 0),
                (r.m, 3, 9, "RD9 low", 0),
                (r.m, 0, 15, "SWR trip", 0),
                (r.p, 0, 14, "AL high", 1),
            ]:
                v = cpu.port.get(port, 0)
                if name in self.faults or name in self.trip:
                    self.fault_saved.setdefault(name, v & (1 << bit))
                    cpu.port[port] = (v & ~(1 << bit)) | (value << bit)
                elif name in self.fault_saved:
                    cpu.port[port] = (v & ~(1 << bit)) | self.fault_saved.pop(name)
        if self.live and self.fan5:
            self.tach5 += r.delta / 36000000 * 50
            if self.tach5 >= 1:
                self.tach5 -= 1
                self.pulses += 1
                r.m.flag(0x81030, 1 << 9)
        return self.live

    def mode(self, on):
        if on and any(pin == "P RG15" for pin, _ in self.r.io.routes.values()):
            raise ValueError("Unwire P RG15 first")
        self.schematic = on
        self.expire = None
        self.seen = self.hold = False
        if not on:
            self.r.p.port[6] = self.r.p.port.get(6, 0) & ~32768
        self.record("2K wake circuit " + ("on" if on else "off"))

    def rails(self):
        r = self.r
        self.rc = bool(r.p.lines.get(5, 0) & 1)
        self.alarm = bool(self.faults.intersection({"PSU fan", "PSU thermal"}))
        if self.pa_model:
            self.pa_model.step(self)
            self.demand = self.pa_model.enabled
            return
        self.demand = self.pa and not self.alarm and (not self.track or self.rc == self.active_high)
        if not self.demand:
            self.vout = 0
            self.on_time = None
            return
        if self.on_time is None:
            self.on_time = r.time
        setup, rise = {
            "RSP-2000-48": (1500, 60),
            "RSP-3000-48": (1000, 80),
            "Manual": (0, 0),
        }[self.psu]
        self.vout = self.volts * (
            min(1, max(0, (r.time - self.on_time - setup) / rise)) if rise else 1
        )

    def power(self, p, operate, tx):
        self.amps = self.alc = 0
        if not operate:
            return p
        if self.pa_model:
            return self.pa_model.draw(self,p if tx else 0)
        if not self.vout:
            return 0
        limit = self.vout * self.limit * self.eff
        out = min(p, limit)
        self.amps = out / (self.vout * self.eff)
        self.alc = (1 - out / p) if p else 0
        return out

    def inject(self, q):
        m = self.r.m
        if self.bad_temp:
            m.adc[5] = 1023
        if self.pa_model:
            self.pa_model.inject(self)
        elif self.supply:
            adc = self.r.p.adc

            def sample(v):
                return min(1023, max(0, round(v * 1023 / 3.3)))

            adc[1] = sample(
                self.vout / (1 + 36.5 * (1 / 1.62 + 1 / 78.7)) if self.pa else 0
            )
            adc[2] = sample(self.amps * 0.005 * 38.3 / 4.64)
            adc[3] = adc[4] = sample(12 * 4.99 / 19.99)
            adc[5] = sample(5 * 4.99 / 8.31)
            adc[0] = adc[8] = m.adc[5]
            if "Temp2" in self.faults:
                adc[0] = 1023
            if "Temp3" in self.faults:
                adc[8] = 1023
        self.count = 0
        m.ic1_after = False
        active = bool(self.counter and self.gated)
        if m.mirror_gate and not active:
            self.divider.chip = None
        m.mirror_gate = active
        if m.mirror_gate and m.c.get(0x1F800C00) & 0x8000:
            self.divider.step(self.r, q.khz if q.forward and q.drive else 0)
            self.count = self.divider.last
        elif self.counter and q.forward and q.drive and m.c.get(0x1F800C00) & 0x8000:
            from meter import direct_count
            self.count = direct_count(q.khz, m.rf_profile["mult"])
            m.c.put(0x1F800C10, self.count)
            m.flag(0x81030, 32)

    def configure(self, v, a, eff, delay):
        if not (
            1 <= v <= 100
            and 0.1 <= a <= 100
            and 1 <= eff <= 100
            and 0 <= delay <= 10000
        ):
            raise ValueError("Use 1–100 V, 0.1–100 A, 1–100% and 0–10000 ticks")
        self.volts, self.limit, self.eff, self.delay = v, a, eff / 100, delay


class FilterBoard:
    def __init__(self):
        self.command = self.coil = self.contacts = 0
        self.failure = 0
        self.stuck = False
        self.loss = False
        self.ready = 0
        self.valid = False

    def update(self, r):
        bus = r.m.i2c
        self.valid = (
            33 in bus.chips and 34 not in bus.chips and not (bus.chips[33].reg[1] & 28)
        )
        self.command = bus.decode()["filter_index"] + 1 if self.valid else 0
        if self.command == 8:
            self.command = 0
        active = 0 if self.loss or self.failure == self.command else self.command
        if active != self.coil:
            self.ready = r.time + 5
            self.coil = active
        if not self.stuck and r.time >= self.ready:
            self.contacts = self.coil
