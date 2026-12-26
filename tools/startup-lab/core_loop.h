// Uses the pinned Unicorn ABI through the same function table as the other hooks.
// Included after Tracker, Registers and Shadow in block_hook.c.
typedef struct {
    void *uc, *ctx;
    Tracker *track;
    Registers *io;
    Shadow *shadow;
    int (*start)(void *, uint64_t, uint64_t, uint64_t, size_t);
    int (*save)(void *, void *);
    int (*restore)(void *, void *);
    uint32_t pc_reg, wait, count, compare, ebase, mirror, after, n, vectors[9];
    int error;
} Core;

EXPORT uint32_t core_size(void) { return sizeof(Core); }

static int execute(Core *c, uint32_t pc, int budget, uint32_t wait) {
    Tracker *t = c->track;
    t->remaining = t->limit = budget;
    t->wait = wait;
    int err = c->start(c->uc, pc, 0x9d03fffcULL, 0, 0);
    if (err) return err;
    if (t->outside) return -1;
    return c->shadow->error;
}

typedef struct { uint32_t vec, mask, offset; } Vector;
static const Vector order[] = {
    {5,32,0}, {0,1,0}, {5,32,0}, {9,512,0}, {13,8192,0}, {17,131072,0},
    {31,128,16}, {32,1536,16}, {24,0x18000000,0}
};

static int slice(Core *c, uint32_t delta) {
    Shadow *s = c->shadow;
    uint32_t *w = c->io->words;
    uint32_t until = c->compare - c->count;
    c->count += delta;
    c->n = 0;
    if (until && until <= delta) w[0x81030/4] |= 1;
    for (unsigned i = c->mirror && !c->io->peer ? 0 : 1; i < 9; ++i) {
        if (!c->io->peer && (i == 4 || i == 5)) continue;
        if ((s->cp[0] & 7) != 1) break;
        const Vector *v = &order[i];
        uint32_t j = (0x81030 + v->offset)/4;
        if (!(w[j] & w[j+12] & v->mask)) continue;
        uint32_t pri = (w[0x81090/4 + 4*(v->vec/4)] >> (8*(v->vec%4)+2)) & 7;
        if (pri <= ((s->cp[0] >> 10) & 63)) continue;
        c->vectors[c->n++] = v->vec;
        int err = c->save(c->uc, c->ctx);
        if (err) return err;
        err = s->read(c->uc, c->pc_reg, &s->cp[2]);
        if (err) return err;
        s->cp[1] = (s->cp[1] & ~0xfc00u) | (pri << 10);
        s->cp[0] |= 2;
        s->active = 1;
        s->returned = 0;
        err = execute(c, c->ebase + 0x200 + 32*v->vec, 25000, 0);
        s->active = 0;
        if (err) return err;
        if (!s->returned) return -2;
        err = c->restore(c->uc, c->ctx);
        if (err) return err;
        s->cp[0] &= ~2u;
        if (!v->vec && c->after) w[0x81030/4] |= 32;
    }
    uint32_t pc = 0;
    int err = s->read(c->uc, c->pc_reg, &pc);
    if (err) return err;
    return execute(c, pc, (int)(2500ULL * delta / 18000), c->wait);
}

void core_exec(void *ptr, int delta) {
    Core *c = ptr;
    c->error = slice(c, delta);
}

EXPORT void serial_cores(Core *a, Core *b, int delta) {
    core_exec(a, delta);
    if (!a->error) core_exec(b, delta);
}
