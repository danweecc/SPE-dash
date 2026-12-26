"""Optional native block accounting for the pinned Unicorn 2.1.4 binding."""

import ctypes as ct
from functools import lru_cache
from pathlib import Path
import sys
from matrix import CPU
from unicorn import UC_PROT_ALL

HERE = Path(__file__).resolve().parent
LIB = HERE / ".native" / ("block.dll" if sys.platform == "win32" else "block.so")


class Tracker(ct.Structure):
    _fields_ = [
        ("stop", ct.c_void_p),
        ("remaining", ct.c_int32),
        ("limit", ct.c_int32),
        ("wait", ct.c_uint64),
        ("last", ct.c_uint64),
        ("used", ct.c_uint32),
        ("outside", ct.c_uint32),
        ("visited", ct.c_uint8 * 65536),
        ("added", ct.c_uint32 * 65536),
    ]


@lru_cache
def library():
    import unicorn

    if unicorn.__version__ != "2.1.4" or ct.sizeof(ct.c_void_p) != 8:
        raise RuntimeError("Use 64-bit Unicorn 2.1.4 or disable SPE_FAST")
    if (
        not LIB.exists()
        or LIB.stat().st_mtime_ns < (HERE / "block_hook.c").stat().st_mtime_ns
    ):
        raise RuntimeError("Run python fast_blocks.py to build the native hook first")
    return ct.CDLL(str(LIB))


def attach(u):
    from unicorn.unicorn_py3.unicorn import uclib
    from unicorn import UC_HOOK_BLOCK

    s = Tracker()
    s.stop = ct.cast(uclib.uc_emu_stop, ct.c_void_p)
    handle = ct.c_size_t()
    err = uclib.uc_hook_add(
        u._uch, ct.byref(handle), UC_HOOK_BLOCK, library().track, ct.byref(s), 1, 0
    )
    if err:
        raise RuntimeError(f"Failed to install block hook ({err})")
    u._spe_tracker = s
    return s


IO = 0x1F800000


class MappedCPU(CPU):
    """Keep the SFR region in a shared page-aligned buffer for host-side get/put."""

    def __init__(self, buf, z):
        import mmap

        super().__init__(buf, z)
        if sys.byteorder != "little":
            raise RuntimeError("Requires little endian host")
        u = self.u
        u.mem_unmap(IO, 0x100000)
        # Retain the buffer for as long as the Unicorn engine can access it.
        u._spe_io = mmap.mmap(-1, 0x100000)
        self.words = memoryview(u._spe_io).cast("I")
        u.mem_map_ptr(
            IO, 0x100000, UC_PROT_ALL, ct.addressof(ct.c_char.from_buffer(u._spe_io))
        )

    def get(self, a):
        if IO <= a < IO + 0x100000 and not a & 3:
            return self.words[(a - IO) >> 2]
        return super().get(a)

    def put(self, a, v, n=4):
        if n == 4 and IO <= a < IO + 0x100000 and not a & 3:
            self.words[(a - IO) >> 2] = v
        else:
            super().put(a, v, n)


if __name__ == "__main__":
    import os, subprocess

    LIB.parent.mkdir(exist_ok=True)
    subprocess.run(
        [
            os.environ.get("CC", "gcc"),
            "-O3",
            "-std=c11",
            "-shared",
            "-fPIC",
            str(HERE / "block_hook.c"),
            "-o",
            str(LIB),
        ],
        check=True,
    )
    print(LIB)
