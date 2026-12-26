"""Per-slice native processor loop. Host I/O and SPI commit stay at the barrier."""

import ctypes as ct
from contextlib import contextmanager
from functools import lru_cache
from threading import Thread, get_ident

from unicorn import UcError
from unicorn.unicorn_py3.unicorn import uclib

from continuous import BASE, PC
from parallel_pair import bindings

P = ct.c_void_p
U = ct.c_uint32


class Core(ct.Structure):
    _fields_ = (
        [
            (name, P)
            for name in [
                "uc",
                "ctx",
                "track",
                "io",
                "shadow",
                "start",
                "save",
                "restore",
            ]
        ]
        + [
            (name, U)
            for name in [
                "pc_reg",
                "wait",
                "count",
                "compare",
                "ebase",
                "mirror",
                "after",
                "n",
            ]
        ]
        + [("vectors", U * 9), ("error", ct.c_int)]
    )

    def __init__(self, c):
        if c.backend != "native" or c.partner is not None:
            raise ValueError("requires independent native chips")
        if c.irq_context is None:
            c.irq_context = c.u.context_save()
        super().__init__(
            c.u._uch,
            c.irq_context.context,
            ct.addressof(c.tracker),
            ct.addressof(c.recent),
            ct.addressof(c.u._spe_shadow),
            *(
                ct.cast(fn, P)
                for fn in (
                    uclib.uc_emu_start,
                    uclib.uc_context_save,
                    uclib.uc_context_restore,
                )
            ),
            PC,
            BASE + c.wait,
        )
        self.chip = c
        if hasattr(c, "lcd"):
            c.recent.lcd = None
            if getattr(c, "native_lcd", True) and len(c.args) <= 64 and 0 <= c.pointer < 65536:
                # Keep the exported buffer alive for the lifetime of this core.
                self.display = (ct.c_uint8 * 65536).from_buffer(c.lcd)
                c.recent.lcd = ct.addressof(self.display)
                c.recent.cursor = c.pointer
                c.recent.nargs = len(c.args)
                c.recent.args[:len(c.args)] = c.args
        self.ptr = ct.byref(self)

    def prepare(self, d):
        c = self.chip
        c.prepare_io()
        if c.recent.panel:
            s = c.recent
            s.scan = bool(c.key)
            s.port_b = c.pins(1)
            s.mirror = c.mirror_gate
            s.missing = c.ee_absent
            s.fast = 1
        if c.pin_snapshot is not None:
            c.pin_snapshot.port_d = c.pins(3)
            c.pin_snapshot.port_f = c.pins(5)
        c.now += d
        cp = c.cp
        self.count = cp[9, 0]
        self.compare = cp[11, 0]
        self.ebase = cp[15, 1]
        self.mirror = c.mirror_gate
        self.after = getattr(c, "ic1_after", False)
        shadow = c.u._spe_shadow
        shadow.cp[:] = cp[12, 0], cp[13, 0], cp[14, 0]
        c.u._hook_exception = None
        c._core = self

    def finish(self):
        c = self.chip
        del c._core
        c.finish_io()
        cp = c.cp
        cp[9, 0] = self.count
        if self.n:
            cp[12, 0], cp[13, 0], cp[14, 0] = c.u._spe_shadow.cp
            c.returned = bool(c.u._spe_shadow.returned)
            for v in self.vectors[: self.n]:
                c.irqs[v] += 1
        t = c.tracker
        c.budget, c.slice_limit, c.last = t.remaining, t.limit, t.last
        if t.used:
            c.seen.update(t.added[: t.used])
            t.used = 0

    def check(self):
        if self.chip.u._hook_exception is not None:
            raise self.chip.u._hook_exception
        if self.error > 0:
            raise UcError(self.error)
        if self.error:
            raise RuntimeError(
                "ISR stall" if self.error == -2 else "block outside application flash"
            )


@lru_cache
def api():
    lib = bindings()
    if lib.core_size() != ct.sizeof(Core):
        raise RuntimeError("Rebuild native helper")
    for f, args in [
        (lib.serial_cores, [P, P, ct.c_int]),
        (lib.core_worker, [P]),
        (lib.parallel_cores, [P, P, P, ct.c_int]),
    ]:
        f.argtypes = args
        f.restype = None
    return lib


@contextmanager
def cores(rig, parallel=False):
    if rig._parallel is not None:
        raise RuntimeError("nested scheduler")
    a, b = Core(rig.m), Core(rig.p)
    lib = api()
    owner = get_ident()
    live = True
    busy = False
    handle = None
    worker = None

    def dispatch(d):
        nonlocal a, b, busy
        if not live or busy or get_ident() != owner or not 0 < d <= 0x7FFFFFFF:
            raise RuntimeError("invalid processor dispatch")
        if rig.m.u is rig.p.u:
            raise ValueError("independent Unicorn engines required")
        if a.chip is not rig.m:
            a = Core(rig.m)
        if b.chip is not rig.p:
            b = Core(rig.p)
        if a.chip.partner is not None or b.chip.partner is not None:
            raise ValueError("direct partners require reference scheduler")
        busy = True
        a.prepare(d)
        b.prepare(d)
        try:
            if parallel:
                lib.parallel_cores(handle, a.ptr, b.ptr, d)
            else:
                lib.serial_cores(a.ptr, b.ptr, d)
        finally:
            a.finish()
            b.finish()
        a.check()
        b.check()
        busy = False

    try:
        if parallel:
            handle = lib.pair_new()
            if not handle:
                raise MemoryError
            worker = Thread(
                target=lib.core_worker, args=(handle,), name="SPE native CPU2"
            )
            worker.start()
        rig._parallel = dispatch
        yield rig
    finally:
        live = False
        for core in (a, b):
            if hasattr(core, "display"):
                core.chip.recent.lcd = None
        rig._parallel = None
        if handle:
            if worker and worker.ident is not None:
                lib.pair_stop(handle)
                worker.join()
            lib.pair_free(handle)
