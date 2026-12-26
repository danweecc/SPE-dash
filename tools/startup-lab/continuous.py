"""Offline paired PIC32 application simulator."""

from peripherals import Board, CPU, dis, UC_MEM_READ, BASE
from unicorn import UC_HOOK_CODE, UC_HOOK_BLOCK, UC_MEM_WRITE
from unicorn.mips_const import *
from collections import Counter, deque
import sys, json, hashlib, os
from pathlib import Path

IO = 0x1F800000
PC = UC_MIPS_REG_PC


from flash import load as package, catalog, digest


class Chip(Board):
    def __init__(self, buf, peer):
        spec = next(
            r["images"][peer]
            for r in catalog()
            if r["images"][peer]["sha"] == digest(buf)
        )
        self.spec = spec
        z = dis(buf)
        if not peer:
            from meter import profile
            self.rf_profile=profile(buf,z)
            from rf_layout import layout
            self.rf = layout(spec["sha"])
        else:
            from feedback import fan_source
            self.fan_source = fan_source(z, spec["sha"])
        self.backend = os.environ.get("SPE_FAST", "python")
        if self.backend in ("native", "mapped", "hybrid"):
            from fast_blocks import MappedCPU
            cpu = MappedCPU(buf, z)
            cpu.native_mmio = self.backend == "native"
        else:
            cpu = CPU(buf, z)
        super().__init__(cpu)
        self.peer = peer
        self.pin_snapshot = self.recent if peer and self.backend == "native" else None
        if self.pin_snapshot is not None:
            self.pin_snapshot.peer = 1
        if not peer:
            self.port.update({0: 0xC000, 1: 0x7C00})
            # These two CPU1 images poll RD9 low during TX. An unconnected
            # simulation input defaults inactive, as for RA14/15.
            if any(row['images'][0]['sha']==spec['sha'] and
                   row['name'] in ('14_10_15_A_15s.pk2','31_07_18_C_15s.pk2') for row in catalog()):
                self.port[3]=1<<9
        else:
            self.port.update({5: 0x1000, 3: 0x4000})
        self.pm = 0
        self.u = u = self.c.u
        u.reg_write(UC_MIPS_REG_SP, 0)
        u.reg_write(UC_MIPS_REG_GP, 0)
        u.reg_write(PC, BASE + 0x1000)
        self.clock_writes = []
        self.cp = Counter()
        self.irqs = Counter()
        self.now = 0
        self.log = []
        self.control = []
        if self.backend != "native":
            self.recent = deque(maxlen=10)
        self.pending = None
        self.words = []
        self.latch = 0
        self.watchdog = self.samples = 0
        self.active = False
        self.bus = [[], []]
        from expander import Bus

        self.i2c = Bus()
        self.ptr = 0
        self.eeops = Counter()
        self.ee_absent = False
        self.changes = []
        self.frames = []
        self.events = Counter()
        self.sent = []
        self.ee = bytearray([255]) * 0x40000
        self.seen = set()
        self._visits = Counter()
        self.visit_hooks = {}
        u._spe_visits = self.visit_hooks
        # Substitute CP0 operations only in the execution copy. Model shadow GPRs by saving context.
        for j, s in z.items():
            if j > spec["end"]:
                break
            if s.startswith(("mfc0 ", "mtc0 ", "di ", "ei ", "eret ")) or s.endswith(
                ("0xe8, 0x5d, 0x41", "0xe0, 0xdc, 0x41")
            ):
                u.mem_write(0x1D000000 + j, b"\x21\x00\x00\x00")
                h = j - 4 if z.get(j - 4) == "jr $ra" else j
                if self.backend == "native":
                    from fast_blocks import attach_special
                    args = s.split()[0], int.from_bytes(buf[j:j+4], "little")
                    if attach_special(u, BASE + h, self.special, args):
                        continue
                u.hook_add(
                    UC_HOOK_CODE,
                    self.special,
                    (s.split()[0], int.from_bytes(buf[j : j + 4], "little")),
                    BASE + h,
                    BASE + h,
                )
        # Move the interrupt-controller store before JAL. Neither operand uses RA.
        j = spec["irq"]
        assert z[j].startswith("jal ") and "0x1008" in z[j + 4], z[j]
        u.mem_write(0x1D000000 + j + 4, bytes(4))
        u.hook_add(
            UC_HOOK_CODE,
            lambda u, *args: self.flag(0x81000, u.reg_read(UC_MIPS_REG_V1)),
            begin=BASE + j,
            end=BASE + j,
        )
        # 2011 2K CPU1 uses I2C PEN in two JAL delay slots. A Unicorn slice
        # ending there can leave a pending branch across exception injection.
        # Keep the call, issue the identical MMIO write before JAL in the
        # execution copy only. Neither store uses the link register.
        for slot,src,base in [(0x2f60,UC_MIPS_REG_V0,UC_MIPS_REG_S2),
                              (0x2fe0,UC_MIPS_REG_S2,UC_MIPS_REG_S1)]:
            if not peer and z.get(slot-4)=='jal 0xd011044' and '0x5208(' in z.get(slot,''):
                w=int.from_bytes(buf[slot:slot+4],'little')
                assert w>>26==43 and UC_MIPS_REG_0+((w>>21)&31)==base and UC_MIPS_REG_0+((w>>16)&31)==src
                u.mem_write(0x1d000000+slot,bytes(4))
                def pen(cpu,pc,size,ctx):
                    a=(cpu.reg_read(ctx[1])+0x5208)&0x1fffffff
                    assert a==IO+0x5208
                    value=cpu.reg_read(ctx[0])
                    self.io(cpu,UC_MEM_WRITE,a,4,value,None)
                    self.c.put(a,value)
                u.hook_add(UC_HOOK_CODE,pen,(src,base),BASE+slot-4,BASE+slot-4)
        marks = (
            [0x4C50, 0x4C68, 0x4C70, 0x4CB4, 0x4E14]
            if peer
            else [
                0x185E0,
                0x1860C,
                0x18618,
                0x18694,
                0x186AC,
                0x187B0,
                0x187D4,
                0x188C8,
                0x188D0,
            ]
        )
        if spec["entry"] != (0x4C50 if peer else 0x185E0):
            marks = [spec["entry"]]
        self.wait = 0x1A68 if peer else 0x1F34
        if not z[self.wait].startswith("jal "):
            self.wait = -1
        for j in marks + [0x1000, 0x1800]:
            if self.backend == "native" and j != 0x188D0:
                from fast_blocks import attach_visit
                self.visit_hooks[j] = attach_visit(u, BASE + j, self.mark, j)
            else:
                u.hook_add(UC_HOOK_CODE, self.mark, j, BASE + j, BASE + j)
        self.io_words = getattr(self.c, "words", None)
        self.tracker = None
        if self.backend in ("blocks", "native", "hybrid"):
            from fast_blocks import attach
            self.tracker = attach(u)
        elif self.backend in ("python", "mapped"):
            u.hook_add(UC_HOOK_BLOCK, self.block)
        else:
            raise ValueError("Unknown SPE_FAST backend")

    @property
    def visits(self):
        for offset, point in self.visit_hooks.items():
            if point.count:
                self._visits[offset] = point.count
        return self._visits

    def mark(self, u, pc, size, j):
        if not self._visits[j]:
            self.log.append((self.now, hex(j)))
        self._visits[j] += 1
        if j == 0x188D0 and u.reg_read(UC_MIPS_REG_V0) & 0x300:
            self.events[(hex(u.reg_read(UC_MIPS_REG_V0)), self.c.get(0x4C9) & 255)] += 1

    def block(self, u, pc, size, data):
        self.seen.add(pc)
        self.last = pc
        self.budget -= size // 4
        # Unicorn splits instructions at 4 KiB boundaries even in branch delay slots.
        # Finish a one-word continuation before injecting any interrupt.
        if pc % 4096 == 0 and size == 4 and self.budget < 0 and self.budget >= -1:
            return
        # Yield after a few passes of the software tick wait, leaving PC at its loop.
        if self.budget < 0 or (
            self.budget < self.slice_limit - 50
            and not self.active
            and pc == BASE + self.wait
        ):
            u.emu_stop()

    def special(self, u, pc, size, args):
        op, w = args
        reg = UC_MIPS_REG_0 + ((w >> 16) & 31)
        key = ((w >> 11) & 31, w & 7)
        # Most ISR CP0 instructions have dedicated native hooks. Synchronize
        # Count and foreground status accesses at the remaining fallback sites.
        engine = getattr(self, "_core", None)
        if engine is not None:
            if key == (9, 0):
                self.cp[key] = engine.count
            if engine.n and not u._spe_shadow.active:
                self.cp[12, 0], self.cp[13, 0], self.cp[14, 0] = u._spe_shadow.cp
        if op == "eret":
            self.returned = True
            u.emu_stop()
        elif op == "mtc0":
            self.cp[key] = u.reg_read(reg)
        elif op == "mfc0":
            u.reg_write(reg, self.cp[key])
        elif op in ("di", "ei"):
            u.reg_write(reg, self.cp[12, 0])
            self.cp[12, 0] = (self.cp[12, 0] & ~1) | int(op == "ei")

        if engine is not None:
            if key == (9, 0):
                engine.count = self.cp[9, 0]
            if engine.n and not u._spe_shadow.active:
                u._spe_shadow.cp[:] = self.cp[12, 0], self.cp[13, 0], self.cp[14, 0]

    def flag(self, k, b):
        self.c.put(IO + k, self.c.get(IO + k) | b)

    def io(self, u, op, a, size, value, data):
        k = a - IO
        read = op == UC_MEM_READ
        if data is not True:
            self.recent.append((hex(k), "R" if read else hex(value)))
        if not read and k in (0xf000,0xf004,0xf008,0xf00c):
            self.clock_writes.append((u.reg_read(PC)-BASE,k,value))
        if not read and k % 16 in (4, 8, 12):
            base = a & ~15
            v = self.c.get(base)
            self.c.put(
                base, {4: v & ~value, 8: v | value, 12: v ^ value}[k % 16] & 0xFFFFFFFF
            )
        if k in (0x5000, 0x5200) and read:
            self.c.put(a, self.c.get(a) & ~31)
        if k in (0x5050, 0x5250) and not read:
            self.bus[(k >> 9) & 1].append(value)
        if k == 0x5050 and not read:
            self.i2c.write(self.now, self.bus[0])
        if k == 0x5060 and read:
            self.c.put(a, self.i2c.read(self.bus[0]))
        # Optional missing virtual EEPROM. The bus still completes each transfer.
        if self.ee_absent:
            if k == 0x5210 and read:
                self.c.put(a, self.c.get(a) | 0x8000)
                return
            if k == 0x5250 and not read:
                self.eeops["nack"] += 1
                return
            if k == 0x5260 and read:
                self.eeops["floating"] += 1
                self.c.put(a, 0xff)
                return
        if k == 0x5250 and not read:
            t = self.bus[1]
            if len(t) == 3 and t[0] & 0xF1 == 0xA0:
                self.ptr = ((t[0] & 14) << 14) | ((t[1] & 127) << 8) | (t[2] & 255)
            if len(t) >= 4 and t[0] & 0xF1 == 0xA0:
                self.eeops["w"] += 1
                self.changes.append((self.now, hex(self.ptr), self.ee[self.ptr], value))
                self.ee[self.ptr] = value
                self.ptr = (self.ptr & 0x38000) | ((self.ptr + 1) & 0x7fff)
        if k == 0x5260 and read and self.bus[1] and self.bus[1][0] & 0xF1 == 0xA1:
            self.eeops["r"] += 1
            self.c.put(a, self.ee[self.ptr])
            self.ptr = (self.ptr & 0x38000) | ((self.ptr + 1) & 0x7fff)
        if k in (0x5008, 0x5208) and value & 7:
            self.bus[(k >> 9) & 1] = []
        if not read and k in (0x6020, 0x6220):
            self.flag(
                0x81040 if k == 0x6220 else 0x81030, 1024 if k == 0x6220 else 1 << 28
            )
        if k == 0x5A20 and not read:
            self.latch = value
            if self.peer:
                self.pending = value
            return
        if not read and k in (0xF610, 0xF618) and value & 1:
            raise RuntimeError("Software reset")
        if not read and k in (0xF400, 0xF408) and value & 32768:
            raise RuntimeError("Flash operation")
        if not read and k == 8 and value & 1:
            self.watchdog += 1
        if not read and k == 0x9008 and value & 2:
            self.samples += 1
        super().io(u, op, a, size, value, data)

    irq_context = None

    def execute(self, budget, entry=None):
        self.budget = self.slice_limit = budget
        tracker = self.tracker
        if tracker is None:
            self.u.emu_start(self.u.reg_read(PC), BASE + 0x3FFFC)
            return
        tracker.remaining = tracker.limit = budget
        tracker.wait = 0 if self.active else BASE + self.wait
        try:
            self.u.emu_start(self.u.reg_read(PC) if entry is None else entry, BASE + 0x3FFFC)
        finally:
            self.budget, self.last = tracker.remaining, tracker.last
            if tracker.used:
                self.seen.update(tracker.added[:tracker.used])
                tracker.used = 0
        if tracker.outside:
            raise RuntimeError("Block outside application flash")

    pin_snapshot = None

    def step(self, delta):
        if self.pin_snapshot is not None:
            self.pin_snapshot.port_d = self.pins(3)
            self.pin_snapshot.port_f = self.pins(5)
        self.now += delta
        cp = self.cp
        prev = cp[9, 0]
        cp[9, 0] = (prev + delta) & 0xFFFFFFFF
        if 0 < ((cp[11, 0] - prev) & 0xFFFFFFFF) <= delta:
            self.flag(0x81030, 1)
        for vec, mask, ofs in [
            *([(5, 32, 0)] if self.mirror_gate and not self.peer else []),
            (0, 1, 0),
            *(
                [(n, 1 << n, 0) for n in (5, 9, 13, 17)]
                if self.peer
                else [(5, 32, 0), (9, 512, 0)]
            ),
            (31, 128, 16),
            (32, 1536, 16),
            (24, 0x18000000, 0),
        ]:
            if not cp[12, 0] & 1 or cp[12, 0] & 6:
                break
            words = self.io_words
            if words is not None:
                index = (0x81030 + ofs) >> 2
                pending = words[index] & words[index + 12]
            else:
                pending = self.c.get(IO + 0x81030 + ofs) & self.c.get(IO + 0x81060 + ofs)
            if pending & mask:
                pri = (
                    self.c.get(IO + 0x81090 + 16 * (vec // 4)) >> (8 * (vec % 4) + 2)
                ) & 7
                if pri <= ((cp[12, 0] >> 10) & 63):
                    continue
                extra_ic1 = vec == 0 and getattr(self, "ic1_after", False)
                self.irqs[vec] += 1
                ctx = self.irq_context
                if ctx is None:
                    ctx = self.u.context_save()
                    if self.backend == "native":
                        self.irq_context = ctx
                else:
                    self.u.context_update(ctx)
                cp[14, 0] = self.u.reg_read(PC)
                cp[13, 0] = (cp[13, 0] & ~0xFC00) | (pri << 10)
                cp[12, 0] |= 2
                entry = cp[15, 1] + 0x200 + 32 * vec
                self.active = True
                self.returned = False
                shadow = getattr(self.u, "_spe_shadow", None)
                if shadow is None:
                    self.u.reg_write(PC, entry)
                    self.execute(25000)
                else:
                    shadow.cp[:] = cp[12, 0], cp[13, 0], cp[14, 0]
                    shadow.active, shadow.returned = 1, 0
                    try:
                        self.execute(25000, entry)
                    finally:
                        shadow.active = 0
                        cp[12, 0], cp[13, 0], cp[14, 0] = shadow.cp
                    if shadow.error:
                        raise RuntimeError(f"CP0 register error {shadow.error}")
                    self.returned = bool(shadow.returned)
                if not self.returned:
                    raise RuntimeError("ISR stall")
                self.active = False
                self.u.context_restore(ctx)
                cp[12, 0] &= ~2
                if extra_ic1:
                    self.flag(0x81030, 32)
        self.execute(2500 * delta // 18000)

    def screen(self):
        return [
            "".join(chr(v + 32) if v < 95 else "~" for v in self.lcd[j : j + 40])
            for j in range(3200, 3520, 40)
        ]

    def report(self):
        return dict(
            events={str(k): v for k, v in self.events.items()},
            clock=self.now,
            pc=hex(self.u.reg_read(PC)),
            last_block=hex(self.last),
            ra=hex(self.u.reg_read(UC_MIPS_REG_RA)),
            tick=self.c.get(0x210 if self.peer else 0x218),
            vectors=self.irqs,
            blocks=len(self.seen),
            first_visits=self.log,
            visits={hex(k): v for k, v in self.visits.items()},
            control=self.control,
            spi_received=len(self.words),
            spi_classes=Counter(hex(w >> 26) for w in self.words),
            adc_samples=self.samples,
            watchdog_clears=self.watchdog,
            lcd_writes=self.writes,
            led=hex(self.led),
            eeprom=self.eeops,
            writes=self.changes,
            last_io=list(self.recent),
        )


def run(path, ticks=3000, scenario="menu", eeprom=None, delta=18000):
    m, p = [Chip(b, i) for i, b in enumerate(package(path))]
    if scenario == "low":
        p.port[3] = 0
    if eeprom is not None:
        if len(eeprom) not in (65536, 262144):
            raise ValueError("Expected 64 or 256 KiB")
        m.ee[:len(eeprom)] = eeprom
    requests = {1930: 128, 2300: 17, 2600: 128} if scenario in ("menu", "low") else {}
    next_frame = 0
    try:
        for i in range(ticks * 36000 // delta):
            if m.now // 36000 in requests:
                key = requests.pop(m.now // 36000)
                m.rx[1].extend(b"\x55" * 5 + bytes([1, key, key]))
                m.flag(0x81040, 512)
                m.sent.append(
                    dict(
                        time=m.now,
                        key=key,
                        offset=len(m.tx[1]),
                        lcd=m.lcd[3200:3520].hex(),
                        led=m.led,
                        screen=m.screen(),
                    )
                )
            if m.now >= next_frame:
                next_frame += 1800000
                if m.writes and (not m.frames or m.frames[-1][1] != m.screen()):
                    m.frames.append((m.now, m.screen()))
            for c in (m, p):
                c.step(delta)
            if p.pending is not None:
                if scenario != "isolated":
                    for c, v in [(m, p.pending), (p, m.latch)]:
                        if c.c.get(IO + 0x5A00) & 32768:
                            c.spi.clear()
                            c.spi.append(v)
                            c.words.append(v)
                            if v >> 26 == 16:
                                c.control.append((c.now, hex(v)))
                            c.flag(0x81040, 128)
                p.pending = None
    except Exception:
        print(m.report(), p.report())
        raise
    for j, r in enumerate(m.sent):
        end = m.sent[j + 1]["offset"] if j + 1 < len(m.sent) else len(m.tx[1])
        packet = m.tx[1][r["offset"] : end]
        r["reply"] = packet.hex()
        if r["key"] == 128:
            r["valid"] = (
                len(packet) == 371
                and packet[:8] == bytes.fromhex("aaaaaa6a0195fe01")
                and (sum(packet[7:-2]) & 65535) == int.from_bytes(packet[-2:], "little")
            )
            r["match"] = packet[9:329].hex() == r["lcd"] and packet[8:9] == bytes(
                [r["led"]]
            )
        else:
            r["valid"] = packet.hex() == "aaaaaa011111"
    return m, p


def result(m, p):
    return dict(main=m.report(), peer=p.report(), requests=m.sent, screens=m.frames)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("firmware")
    ap.add_argument("ticks", nargs="?", type=int, default=3000)
    ap.add_argument(
        "--scenario", choices=["menu", "idle", "isolated", "low"], default="menu"
    )
    ap.add_argument("--delta", type=int, choices=[9000, 18000], default=18000)
    ap.add_argument("--output", type=Path, default=Path("trace.json"))
    args = ap.parse_args()
    m, p = run(args.firmware, args.ticks, args.scenario, delta=args.delta)
    report = result(m, p)
    report.update(scenario=args.scenario, delta=args.delta)
    args.output.write_text(json.dumps(report, indent=2))
    for c in (m, p):
        print(c.report())
    for r in m.sent:
        print(r["key"], len(r["reply"]) // 2, r["valid"], r.get("match"))
    print(*m.screen(), sep="\n")
