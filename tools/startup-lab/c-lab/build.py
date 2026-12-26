"""Build local, freestanding MIPS32r2 test guests. Never emits a vendor container."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / ".tools"))
import ziglang
from elftools.elf.elffile import ELFFile

OUT = ROOT / "build"
ZIG = Path(ziglang.__file__).with_name("zig.exe" if os.name == "nt" else "zig")


def command(*args):
    subprocess.run([ZIG, *args], cwd=ROOT, check=True)


def readback(side):
    with (OUT / f"cpu{side}.elf").open("rb") as f:
        elf = ELFFile(f)
        if (
            elf["e_entry"] != 0x9D001000
            or not elf.little_endian
            or elf["e_machine"] != "EM_MIPS"
        ):
            raise ValueError("Invalid ELF target")
        for name, expected in [
            (".vector", 0x9D000200),
            (".start", 0x9D001000),
            (".idle", 0x9D001100),
            (".bss", 0xA0000100),
        ]:
            if elf.get_section_by_name(name)["sh_addr"] != expected:
                raise ValueError("Unexpected address: " + name)
        image = bytearray(b"\xff" * 0x40000)
        end = 0
        for section in elf.iter_sections():
            if (
                not section["sh_flags"] & 2
                or section["sh_type"] == "SHT_NOBITS"
                or not section.data_size
            ):
                continue
            start = section["sh_addr"] - 0x9D000000
            stop = start + section.data_size
            if not 0 <= start < stop <= len(image):
                raise ValueError(section.name)
            image[start:stop] = section.data()
            end = max(end, stop)
        return bytes(image[: (end + 4095) & ~4095])


def build(watch=False):
    OUT.mkdir(exist_ok=True)
    for side in [1] if watch else [1, 2]:
        target = "1watch" if watch else side
        objects = []
        for src in (
            ["startup.S", "hal.c", "watch.c"]
            if watch
            else [
                "startup.S",
                "hal.c",
                "common.c",
                *(["remote.c", "scalar.c", "plateau.c"] if side == 1 else []),
                f"cpu{side}.c",
            ]
        ):
            obj = OUT / f"{target}-{src}.o"
            command(
                "cc",
                "-target",
                "mipsel-freestanding",
                "-mcpu=mips32r2",
                "-fno-pic",
                "-ffreestanding",
                "-fno-builtin",
                "-fno-stack-protector",
                "-Os",
                "-mllvm",
                "-disable-mips-delay-filler",
                "-Wall",
                "-Werror",
                f"-DROLE={side}",
                "-c",
                src,
                "-o",
                obj,
            )
            objects.append(obj)
        command(
            "ld.lld",
            "-m",
            "elf32ltsmip",
            "-T",
            "lab.ld",
            *objects,
            "-o",
            OUT / f"cpu{target}.elf",
        )
        print(f"CPU{target}: {len(readback(target))} bytes")


if __name__ == "__main__":
    build()
