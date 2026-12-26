"""C schedules and joins two chip steps. Python owns the thread for a stable
CPython thread state across Unicorn hook callbacks. Single scheduler owner.
"""

import ctypes as ct
from contextlib import contextmanager
from functools import lru_cache
from threading import Thread, get_ident

from fast_blocks import library

Step = ct.CFUNCTYPE(None, ct.c_int)


@lru_cache
def bindings():
    dll = library()
    ptr = ct.c_void_p
    dll.pair_new.argtypes = []
    dll.pair_new.restype = ptr
    for f, args in (
        (dll.pair_worker, [ptr, Step]),
        (dll.pair_run, [ptr, Step, ct.c_int]),
        (dll.pair_stop, [ptr]),
        (dll.pair_free, [ptr]),
    ):
        f.argtypes = args
        f.restype = None
    return dll


@contextmanager
def parallel(rig):
    if rig._parallel is not None:
        raise RuntimeError("already running a pair")
    if any(c.backend != "native" for c in (rig.m, rig.p)):
        raise ValueError("parallel execution requires SPE_FAST=native")
    owner = get_ident()
    dll = bindings()
    errors = [None, None]

    def callback(i):
        @Step
        def run(delta):
            try:
                (rig.p if i else rig.m).step(delta)
            except BaseException as exc:
                errors[i] = exc

        return run

    main, peer = callback(0), callback(1)
    busy = False
    closed = False

    def step(delta):
        nonlocal busy
        if closed or busy or get_ident() != owner or not 0 < delta <= 0x7FFFFFFF:
            raise RuntimeError("invalid or concurrent pair dispatch")
        if rig.m.partner is not None or rig.p.partner is not None:
            raise ValueError("directly linked chips require sequential stepping")
        if any(errors):
            raise RuntimeError("pair stopped after chip failure")
        busy = True
        try:
            dll.pair_run(handle, main, delta)
            for error in errors:
                if error is not None:
                    raise error
        finally:
            busy = False

    handle = dll.pair_new()
    if not handle:
        raise MemoryError("pair allocation")
    try:
        worker = Thread(target=dll.pair_worker, args=(handle, peer), name="SPE CPU2")
        worker.start()
        try:
            rig._parallel = step
            yield rig
        finally:
            closed = True
            rig._parallel = None
            dll.pair_stop(handle)
            worker.join()
    finally:
        dll.pair_free(handle)
