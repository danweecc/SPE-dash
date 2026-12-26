"""Isolate early RC3 polling and September 2021 switch. Never opens hardware."""

from fw import *
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32
from unicorn.mips_const import *
import itertools


def replay(b):
    c = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32)
    for address, size in [(0, 65536), (0x1D000000, 0x40000), (0x1F880000, 65536)]:
        c.mem_map(address, size)
    c.mem_write(0x1D000000, b)
    c.reg_write(UC_MIPS_REG_GP, 0xA0008170)
    c.reg_write(UC_MIPS_REG_SP, 0xA000E000)

    def step(pc, end=0x30000):
        c.reg_write(UC_MIPS_REG_RA, 0x9D030000)
        c.emu_start(0x9D000000 + pc, 0x9D000000 + end, count=150)
        assert c.reg_read(UC_MIPS_REG_PC) == 0x9D000000 + end
        return int.from_bytes(c.mem_read(0x1F8861A0, 4), "little") >> 14 & 1

    return c, step


def put(a, v, n=1):
    c.mem_write(a, v.to_bytes(n, "little"))


if __name__ == "__main__":
    imageset = list(images(sys.argv[1]))
    with open("isolated.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            ["id", "gate", "armed", "RC3", "BIAS CHECK", "RG14 at +0/+1/+2/+3/+4 ticks"]
        )
        for i in [13, 14]:
            for gate, armed, rc, bias in itertools.product(range(2), repeat=4):
                c, step = replay(group(imageset[i][2], 0))
                put(0x37B + (i - 13), gate)
                put(0x2B3, armed)
                put(0x375, bias)
                put(0x1F886090, rc * 8, 4)
                put(0x1F8861A0, 0x5003, 4)
                seq = ""
                for t in range(5):
                    put(0x214, t + 100, 4)
                    seq += str(step(0xBA68 if i == 13 else 0xBBF8))
                assert seq == ("11100" if gate * armed * rc else "11111")
                w.writerow([i, gate, armed, rc, bias, seq])
        for request in [1, 2]:
            for bias in [0, 1]:
                c, step = replay(group(imageset[22][2], 0))
                put(0x300, 1)
                put(0x396, request)
                put(0x38E, bias)
                put(0x1F8861A0, 0x5003, 4)
                seq = [step(0x2B80, 0x2C94) for _ in range(162)]
                assert seq.index(1) == (30 if request == 1 else 160)
                print("request", request, "bias", bias, "ticks low", seq.index(1))
