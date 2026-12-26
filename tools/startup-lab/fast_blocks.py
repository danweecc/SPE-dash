"""Optional native block accounting for the pinned Unicorn 2.1.4 binding."""

import ctypes as ct
from functools import lru_cache
from pathlib import Path
import sys
from matrix import CPU
from unicorn import UC_PROT_ALL

HERE = Path(__file__).resolve().parent
LIB = HERE / ".native" / {"win32": "block.dll", "darwin": "block.dylib"}.get(
    sys.platform, "block.so"
)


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
    if not LIB.exists() or any(
        LIB.stat().st_mtime_ns < (HERE / src).stat().st_mtime_ns
        for src in ("block_hook.c", "pair_worker.c", "core_loop.h")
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
        # CPU.__init__ leaves RAM zeroed. Share it for unaligned sensor reads.
        u.mem_unmap(0, 65536)
        u._spe_ram = mmap.mmap(-1, 65536)
        u.mem_map_ptr(0, 65536, UC_PROT_ALL, ct.addressof(ct.c_char.from_buffer(u._spe_ram)))
        self.ram = u._spe_ram
        # Retain the buffer for as long as the Unicorn engine can access it.
        u._spe_io = mmap.mmap(-1, 0x100000)
        self.words = memoryview(u._spe_io).cast("I")
        u.mem_map_ptr(
            IO, 0x100000, UC_PROT_ALL, ct.addressof(ct.c_char.from_buffer(u._spe_io))
        )

    def get(self, a):
        if IO <= a < IO + 0x100000 and not a & 3:
            return self.words[(a - IO) >> 2]
        if 0 <= a <= 65532:
            return int.from_bytes(self.ram[a:a+4], "little")
        return super().get(a)

    def put(self, a, v, n=4):
        if n == 4 and IO <= a < IO + 0x100000 and not a & 3:
            self.words[(a - IO) >> 2] = v
        else:
            super().put(a, v, n)


class Registers(ct.Structure):
    _fields_ = [
        ("fallback", ct.c_void_p),
        ("words", ct.c_void_p),
        ("handled", ct.c_uint64),
        ("delegated", ct.c_uint64),
        ("offsets", ct.c_uint32 * 10),
        ("values", ct.c_int64 * 10),
        ("pos", ct.c_uint32),
        ("count", ct.c_uint32),
        ("peer", ct.c_uint32),
        ("port_d", ct.c_uint32),
        ("port_f", ct.c_uint32),
        ("adc_enabled", ct.c_uint32),
        ("adc", ct.c_uint32 * 16),
        ("samples", ct.c_uint32 * 16),
        ("changed", ct.c_uint32),
        ("spi_mode", ct.c_uint32),
        ("spi_word", ct.c_uint32),
        ("consumed", ct.c_uint32),
        ("panel", ct.c_uint32),
        ("control", ct.c_uint32),
        ("read_reg", ct.c_void_p),
        *[(name,ct.c_uint32) for name in (
            "pc_id","fast","scan","port_b","mirror","missing",
            "tx_count","tx_pc","tx_word","dirty","line_b","line_d","used")],
        ("stream", ct.c_uint32 * 256),
        ("lcd", ct.c_void_p),
        *[(name, ct.c_uint32) for name in ("cursor","nargs","writes","touched","dirty_lcd")],
        ("commands", ct.c_uint32 * 256),
        ("args", ct.c_uint8 * 64),
        ("keys", ct.c_uint8 * 256),
    ]

    def __iter__(self):
        for index in range(self.pos - self.count, self.pos):
            k = self.offsets[index % 10]
            yield hex(k & 0x7FFFFFFF), "R" if k >> 31 else hex(self.values[index % 10])

    def __repr__(self):
        from collections import deque

        return repr(deque(self, maxlen=10))

    def append(self, pair):
        # Explicit calls to Device.io outside the hook also participate.
        offset, value = pair
        self.offsets[self.pos] = int(offset, 16) | ((value == "R") << 31)
        self.values[self.pos] = 0 if value == "R" else int(value, 16)
        self.pos = (self.pos + 1) % 10
        self.count = min(10, self.count + 1)


def attach_io(u, callback):
    from unicorn.unicorn_py3.unicorn import uclib, uccallback, HOOK_MEM_ACCESS_CFUNC
    from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_READ

    if UC_MEM_READ != 16:
        raise RuntimeError("Unexpected Unicorn access type")

    # Preserve Unicorn's exception guard and keep the callback alive on the engine.
    @uccallback(u, HOOK_MEM_ACCESS_CFUNC)
    def fallback(cpu, op, address, size, value, _):
        callback(cpu, op, address, size, value, True)

    if library().registers_size() != ct.sizeof(Registers):
        raise RuntimeError("Rebuild native helper")
    regs = Registers()
    regs.fallback = ct.cast(fallback, ct.c_void_p)
    from unicorn.mips_const import UC_MIPS_REG_PC
    regs.read_reg = ct.cast(uclib.uc_reg_read,ct.c_void_p)
    regs.pc_id = UC_MIPS_REG_PC
    regs.words = ct.addressof(ct.c_char.from_buffer(u._spe_io))
    handle = ct.c_size_t()
    err = uclib.uc_hook_add(
        u._uch,
        ct.byref(handle),
        UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE,
        library().access_sfr,
        ct.byref(regs),
        IO,
        IO + 0xFFFFF,
    )
    if err:
        raise RuntimeError(f"Failed to install peripheral hook ({err})")
    u._spe_registers = regs
    u._spe_fallback = fallback
    return regs


class Shadow(ct.Structure):
    _fields_ = [
        ("read", ct.c_void_p), ("write", ct.c_void_p), ("stop", ct.c_void_p),
        ("active", ct.c_uint32), ("returned", ct.c_uint32), ("error", ct.c_uint32),
        ("cp", ct.c_uint32 * 3),
    ]


class Instruction(ct.Structure):
    _fields_ = [
        ("state", ct.POINTER(Shadow)), ("fallback", ct.c_void_p),
        ("op", ct.c_uint32), ("reg", ct.c_uint32), ("index", ct.c_uint32),
    ]


def attach_special(u, pc, callback, args):
    from unicorn.unicorn_py3.unicorn import uclib, uccallback, HOOK_CODE_CFUNC
    from unicorn import UC_HOOK_CODE
    from unicorn.mips_const import UC_MIPS_REG_0

    op, w = args
    if op == ".byte":  # Chip.special also ignores these shadow GPR operations
        return True
    index = ((w >> 11) & 31) - 12 if op in ("mtc0", "mfc0") else 0
    if not 0 <= index < 3 or (op in ("mtc0", "mfc0") and w & 7):
        return False
    if not hasattr(u, "_spe_shadow"):
        u._spe_shadow = Shadow(*(ct.cast(fn, ct.c_void_p) for fn in
                                 (uclib.uc_reg_read, uclib.uc_reg_write, uclib.uc_emu_stop)))
        u._spe_instructions = []

    @uccallback(u, HOOK_CODE_CFUNC)
    def fallback(cpu, addr, size, _):
        callback(cpu, addr, size, args)

    inst = Instruction(ct.pointer(u._spe_shadow), ct.cast(fallback, ct.c_void_p),
                       ("mtc0", "mfc0", "di", "ei", "eret").index(op),
                       UC_MIPS_REG_0 + ((w >> 16) & 31), index)
    handle = ct.c_size_t()
    if uclib.uc_hook_add(u._uch, ct.byref(handle), UC_HOOK_CODE, library().special,
                         ct.byref(inst), pc, pc):
        raise RuntimeError("Failed to install CP0 hook")
    u._spe_instructions.append((inst, fallback))
    return True


class Visit(ct.Structure):
    _fields_ = [("first", ct.c_void_p), ("count", ct.c_uint64)]


def attach_visit(u, pc, mark, offset):
    from unicorn.unicorn_py3.unicorn import uclib, uccallback, HOOK_CODE_CFUNC
    from unicorn import UC_HOOK_CODE

    @uccallback(u, HOOK_CODE_CFUNC)
    def first(cpu, addr, size, _):
        mark(cpu, addr, size, offset)

    point = Visit(ct.cast(first, ct.c_void_p), 0)
    handle = ct.c_size_t()
    err = uclib.uc_hook_add(
        u._uch, ct.byref(handle), UC_HOOK_CODE, library().visit, ct.byref(point), pc, pc
    )
    if err:
        raise RuntimeError(f"Failed to install diagnostic hook ({err})")
    point.callback = first
    return point


if __name__ == "__main__":
    import os, subprocess

    LIB.parent.mkdir(exist_ok=True)
    subprocess.run(
        [
            os.environ.get("CC", "clang" if sys.platform == "darwin" else "gcc"),
            "-O3",
            "-std=c11",
            "-dynamiclib" if sys.platform == "darwin" else "-shared",
            *([] if sys.platform == "win32" else ["-pthread"]),
            str(HERE / "pair_worker.c"),
            "-fPIC",
            str(HERE / "block_hook.c"),
            "-o",
            str(LIB),
        ],
        check=True,
    )
    print(LIB)
