"""Instruction replay to the reset request only. Never opens a transport."""

from fw import addr, sites, dis, group, struct, hashlib, csv, sys
from detector_fixtures import all_jobs
from pathlib import Path
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_HOOK_CODE
from unicorn.mips_const import *

BASE = 0x9D000000


def target(s):
    return addr(s) & 0xFFFFFF


class CPU:
    def __init__(self, buf, z):
        u = self.u = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32)
        u.mem_map(0, 65536)
        u.mem_map(0x1D000000, 0x40000)
        u.mem_write(0x1D000000, buf)
        u.mem_map(0x1F800000, 0x100000)
        u.reg_write(UC_MIPS_REG_GP, 0xA0010000 + addr(z[0x102C]))
        u.reg_write(UC_MIPS_REG_SP, 0xA0007000)

    def run(self, start, end):
        u = self.u

        def stop(u, pc, size, data):
            u.emu_stop()

        h = u.hook_add(UC_HOOK_CODE, stop, begin=BASE + end, end=BASE + end)
        u.ctl_flush_tb()
        u.emu_start(BASE + start, BASE + 0x3FFFC, count=2000000)
        u.hook_del(h)
        pc = u.reg_read(UC_MIPS_REG_PC) - BASE
        assert pc == end, (hex(start), hex(end), hex(pc))

    def get(self, a):
        return int.from_bytes(self.u.mem_read(a, 4), "little")

    def put(self, a, v, n=4):
        self.u.mem_write(a, int(v).to_bytes(n, "little"))

    def stub(self, off):
        def skip(u, pc, size, data):
            u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA))

        self.u.hook_add(UC_HOOK_CODE, skip, begin=BASE + off, end=BASE + off)


def marker(z):
    return next(
        j
        for j in sites(z, "^ori .*0x17f4$")
        if "0x9d00" in " ".join(z[k] for k in range(j - 96, j, 4))
    )


def wait_probe(buf, z, pc, ticks):
    c = CPU(buf, z)
    target_pc = target(z[pc])
    counter = (c.u.reg_read(UC_MIPS_REG_GP) & 65535) + int(
        z[target_pc + 8].split(", ")[1].split("(")[0], 0
    )
    seen = []

    def tick(u, adr, size, data):
        seen.append(len(seen))
        c.put(counter, [0, ticks, ticks + 1][len(seen) - 1])

    c.u.hook_add(
        UC_HOOK_CODE,
        tick,
        begin=BASE + target(z[target_pc + 28]),
        end=BASE + target(z[target_pc + 28]),
    )
    c.run(pc, pc + 8)
    assert len(seen) == 3


def reset(c, z, m, start):
    call = m - 4 if z[m - 4].startswith("jal ") else m + 4
    helper = target(z[call])
    reset = next(
        k for k in range(m, m + 96, 4) if z[k].startswith("sw ") and "-0x9e8(" in z[k]
    )
    read = next(k for k in range(reset, reset + 16, 4) if "-0x9f0(" in z[k])
    for j in range(start, call, 4):
        if z[j].startswith("jal "):
            c.stub(target(z[j]))
    inner = next(k for k in range(helper, helper + 64, 4) if z[k].startswith("jal "))
    c.run(start, target(z[inner]))
    assert (
        c.get(0x1F80F420) == 0x1D0017F4
        and c.get(0x1F80F430) == 0
        and c.u.reg_read(UC_MIPS_REG_A0) == 0x4001
    )
    c.u.reg_write(UC_MIPS_REG_V0, 0x2000)
    c.run(inner + 8, read + 4)
    assert c.get(0x1F80F618) == 1
    return [hex(helper), hex(reset)]


def run(i, n, p):
    assert list(p) == list(range(64, 64 + sum(j >= 64 for j in p))) + list(
        range(sum(j < 64 for j in p))
    )
    A, B = group(p, 0), group(p, 1)
    a, b = map(dis, [A, B])
    m, r = map(marker, [a, b])
    assert A[0x17F4:0x17F8] == B[0x17F4:0x17F8] == b"\xff" * 4
    c = CPU(A, a)
    assert "0x4954" in a[m - 192]
    c.run(m - 200, m - 188)
    assert addr(a[m - 184]) == 500 and a[m - 188].startswith("jal ")
    assert not [j for j in range(m - 180, m - 12, 4) if a[j].startswith("b")]

    c.u.reg_write(UC_MIPS_REG_RA, BASE + 0x3F000)
    c.run(0x19CC, 0x3F000)
    word = c.u.reg_read(UC_MIPS_REG_V0)
    assert word
    wait_probe(A, a, m - 188, 500)
    main = reset(c, a, m, m - 180)
    q = sites(b, "^ori .*0x4954$")[0]
    rx = max(k for k in range(q - 256, q, 4) if "0x1040(" in b[k]) - 4
    end = addr(b[q + 4])
    switch = max(j for j in sites(b, "^jr ") if j < r)
    table = addr(b[switch - 12])
    entry = struct.unpack_from("<I", B, table)[0] - BASE
    dispatch = max(
        j
        for j in range(switch - 96, switch, 4)
        if b[j].startswith("jal ") and target(b[j]) == 0x1884
    )
    for corrupt in (1, 0):
        c = CPU(B, b)
        c.put(0x1F881040, 128)
        c.put(0x1F805A20, word ^ corrupt)
        c.run(rx, end)
        if corrupt:
            c.u.reg_write(UC_MIPS_REG_RA, BASE + 0x3F000)
            c.run(0x1884, 0x3F000)
            assert c.u.reg_read(UC_MIPS_REG_V0) == 0
    c.run(dispatch, entry)
    delay = 0
    if b[entry].startswith("jal "):
        delay = addr(b[entry + 4])
        assert delay == 1000 and target(b[entry]) == 0x1A4C
        wait_probe(B, b, entry, 1000)
    peer = reset(c, b, r, entry)
    return [
        i,
        n,
        len(A) // 4096,
        len(B) // 4096,
        hashlib.sha256(B).hexdigest(),
        hex(m - 200),
        500,
        *main,
        hex(q),
        hex(entry),
        delay,
        *peer,
        "pass",
        "pass",
    ]


if __name__ == "__main__":
    assert __debug__
    with (Path(sys.argv[6]) / "migration-handoff.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            "id package main_pages peer_pages peer_sha main_enqueue main_wait main_marker_fn main_reset peer_match peer_event1 peer_wait peer_marker_fn peer_reset corrupt_rejected reset_after_error".split()
        )
        for i, n, a, b in all_jobs():
            print(i, n)
            p = {
                base + k // 4096: data[k : k + 4096]
                for base, data in [(64, b), (0, a)]
                for k in range(0, len(data), 4096)
            }
            w.writerow(run(i, n, p))
