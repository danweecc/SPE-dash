"""Reusable in-process checkpoints for paused, offline dual-CPU experiments."""

import ctypes as ct
from copy import deepcopy

IO = 0x1F800000


class Checkpoint:
    """Keep engine handles and callbacks in place. Never deserialize native pointers."""

    def __init__(self, r):
        self.rig = r
        self.chips = (r.m, r.p)
        self.images = r.images
        self.check()
        self.fixed = [r, *self.chips]
        self.contexts, self.memory, self.buffers, self.visits = [], [], [], []
        for c in self.chips:
            self.contexts.append(c.u.context_save())
            self.memory.append((bytes(c.u.mem_read(0, 65536)),
                                bytes(c.u.mem_read(IO, 0x100000))))
            self.fixed.extend([c.c, c.u, c.visit_hooks])
            for item in (c.io_words, c.irq_context):
                if item is not None:
                    self.fixed.append(item)
            for buf in (c.tracker, c.recent if c.backend == "native" else None):
                if buf is not None:
                    self.fixed.append(buf)
                    # Skip function and memory pointers in the prefix.
                    offset = type(buf).remaining.offset if buf is c.tracker else type(buf).handled.offset
                    self.buffers.append((buf, offset, ct.string_at(ct.addressof(buf) + offset,
                                                                  ct.sizeof(buf) - offset)))
            self.visits.extend((v, v.count) for v in c.visit_hooks.values())
        self.state = self.clone([vars(x) for x in (r, *self.chips)])

    def check(self):
        r = self.rig
        if (r.m, r.p) != self.chips or r.images is not self.images:
            raise ValueError("CPU reset or package change invalidated checkpoint")
        if getattr(r, "_parallel", None) is not None:
            raise ValueError("Enter parallel mode after saving or restoring a checkpoint")
        if r.flash or r.observer or "send" in vars(r) or "set" in vars(r.io):
            raise ValueError("Use an offline rig without recorder, flash or observer")
        if any(c.active or getattr(c.tracker, "used", 0) for c in self.chips):
            raise ValueError("Pause between complete steps")

    def clone(self, state):
        return deepcopy(state, {id(x): x for x in self.fixed})

    def restore(self):
        self.check()
        state = self.clone(self.state)
        for obj, attrs in zip((self.rig, *self.chips), state):
            vars(obj).clear()
            vars(obj).update(attrs)
        for c, ctx, (ram, io) in zip(self.chips, self.contexts, self.memory):
            c.u.mem_write(0, ram)
            c.u.mem_write(IO, io)
            c.u.context_restore(ctx)
        for buf, offset, data in self.buffers:
            ct.memmove(ct.addressof(buf) + offset, data, len(data))
        for point, count in self.visits:
            point.count = count
        return self.rig
