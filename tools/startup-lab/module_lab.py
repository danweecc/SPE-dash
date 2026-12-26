"""Small offline MIPS32 function fixture. No board, peripherals or firmware required."""

from pathlib import Path
from struct import pack
import argparse
from unicorn import (
    Uc,
    UcError,
    UC_ARCH_MIPS,
    UC_MODE_MIPS32,
    UC_PROT_READ,
    UC_PROT_EXEC,
    UC_PROT_WRITE,
)
from unicorn.mips_const import (
    UC_MIPS_REG_PC,
    UC_MIPS_REG_RA,
    UC_MIPS_REG_SP,
    UC_MIPS_REG_V0,
    UC_MIPS_REG_A0,
    UC_MIPS_REG_A1,
    UC_MIPS_REG_A2,
    UC_MIPS_REG_A3,
)

ENTRY = 0x9D001000
RETURN = 0x9D010000


def call(code, *args):
    if not code or len(code) % 4 or len(code) > RETURN - ENTRY or len(args) > 4:
        raise ValueError(
            "Expected 1 to 15360 whole instructions and up to four arguments"
        )
    u = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32)
    u.mem_map(0x1D001000, 65536, UC_PROT_READ | UC_PROT_EXEC)
    u.mem_write(0x1D001000, code)
    u.mem_map(0, 65536, UC_PROT_READ | UC_PROT_WRITE)
    u.reg_write(UC_MIPS_REG_SP, 0xA000FF00)
    u.reg_write(UC_MIPS_REG_RA, RETURN)
    for reg, arg in zip(
        (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3), args
    ):
        u.reg_write(reg, arg & 0xFFFFFFFF)
    try:
        u.emu_start(ENTRY, RETURN, count=100000)
    except UcError as error:
        raise ValueError(
            f"Stopped at {u.reg_read(UC_MIPS_REG_PC):#x}: {error}"
        ) from error
    if u.reg_read(UC_MIPS_REG_PC) != RETURN:
        raise ValueError("Instruction limit reached without return")
    return u.reg_read(UC_MIPS_REG_V0)


def demo():
    # Original example. Is frequency within the current inclusive hold range?
    code = pack(
        "<6I",
        0x0085102B,  # sltu v0,a0,a1
        0x00C4182B,  # sltu v1,a2,a0
        0x00431025,  # or   v0,v0,v1
        0x38420001,  # xori v0,v0,1
        0x03E00008,  # jr   ra
        0,
    )  # nop
    for low, high in [(7121, 7153), (7146, 7178)]:
        for f in range(7110, 7190):
            assert call(code, f, low, high) == int(low <= f <= high)
        print(f"{low}..{high} kHz at 7150: hold={call(code, 7150, low, high)}")
    try:
        call(pack("<II", 0x1000FFFF, 0))
    except ValueError as exc:
        assert "limit" in str(exc)
    else:
        raise AssertionError("Loop guard failed")
    print("PASS 160 comparisons and instruction budget")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("code", type=Path, nargs="?")
    parser.add_argument("args", type=lambda s: int(s, 0), nargs="*")
    opts = parser.parse_args()
    if opts.code:
        print(hex(call(opts.code.read_bytes(), *opts.args)))
    else:
        demo()
