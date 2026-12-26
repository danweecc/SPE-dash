// Optional Unicorn UC_HOOK_BLOCK callback. See Chip.block in continuous.py.
#include <stdint.h>
#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT
#endif

typedef struct {
    int (*stop)(void *);
    int32_t remaining, limit;
    uint64_t wait, last;
    uint32_t used, outside;
    uint8_t visited[65536];
    uint32_t added[65536];
} Tracker;

EXPORT void track(void *uc, uint64_t pc, uint32_t size, Tracker *s) {
    uint64_t offset = pc - 0x9d000000ULL;
    if (offset >= 0x40000 || (offset & 3)) {
        s->outside = 1;
        s->stop(uc);
        return;
    }
    uint32_t index = (uint32_t)(offset >> 2);
    if (!s->visited[index]) {
        s->visited[index] = 1;
        s->added[s->used++] = (uint32_t)pc;
    }
    s->last = pc;
    s->remaining -= (int32_t)(size / 4);
    // Complete the continuation of a branch delay slot at a page boundary.
    if (!(pc & 4095) && size == 4 && s->remaining == -1) return;
    if (s->remaining < 0 || (pc == s->wait && s->remaining < s->limit - 50))
        s->stop(uc);
}

// UC_HOOK_MEM_READ/WRITE, Unicorn 2.1.4. A register with dynamic Python
// behaviour uses the original handler unless its inputs are stable for a slice.
typedef struct {
    void (*fallback)(void *, int, uint64_t, int, int64_t, void *);
    uint32_t *words;
    uint64_t handled, delegated;
    uint32_t offsets[10];
    int64_t values[10];
    uint32_t pos, count;
    uint32_t peer, port_d, port_f;
    uint32_t adc_enabled, adc[16], samples[16], changed;
    uint32_t spi_mode, spi_word, consumed;
    uint32_t panel, control;
    // Enabled only by the C processor loop, while both devices are isolated.
    int (*read_reg)(void *,int,void *);
    uint32_t pc_id, fast, scan, port_b, mirror, missing;
    uint32_t tx_count, tx_pc, tx_word;
    uint32_t dirty, line_b, line_d;
    uint32_t used, stream[256];
    uint8_t *lcd;
    uint32_t cursor, nargs, writes, touched, dirty_lcd, commands[256];
    uint8_t args[64], keys[256];
} Registers;

EXPORT uint32_t registers_size(void) {return sizeof(Registers);}

EXPORT void access_sfr(void *uc, int op, uint64_t address, int size, int64_t value, Registers *r) {
    uint32_t k = (uint32_t)(address - 0x1f800000ULL);
    uint32_t read = op == 16;
    uint32_t i = r->pos;
    r->offsets[i] = k | (read << 31);
    r->values[i] = value;
    r->pos = (i+1)%10;
    if (r->count < 10) r->count++;
    uint32_t *w = r->words;
    if (r->fast) {
        if (read) {
            switch (k) {
            case 0x86050:
                if (r->scan) break;
                w[k/4] = r->port_b;
                goto handled;
            case 0x5210:
                if (r->missing) w[k/4] |= 0x8000;
                goto handled;
            }
        } else {
            switch (k) {
            case 0x7040:
                if (!r->lcd) goto delegate;
                if ((r->control & 7) == 4) {
                    if (r->nargs == 64) goto delegate;
                    r->args[r->nargs++] = (uint8_t)value;
                } else if ((r->control & 7) == 5) {
                    if ((uint64_t)value > 255) goto delegate;
                    if (!r->commands[value]++) r->keys[r->touched++] = (uint8_t)value;
                    uint32_t n = r->nargs;
                    if (value == 0x24 && n >= 2)
                        r->cursor = r->args[n-2] | (r->args[n-1] << 8);
                    if ((value == 0xc0 || value == 0xc4) && n) {
                        r->lcd[r->cursor] = r->args[n-1];
                        r->writes++;
                        r->cursor = (r->cursor + (value == 0xc0)) & 65535;
                    }
                    r->nargs = 0;
                } else goto handled;
                r->dirty_lcd = 1;
                goto handled;
            case 0x5a20:
                if (r->read_reg(uc, r->pc_id, &r->tx_pc)) goto delegate;
                r->tx_count++;
                r->tx_word = (uint32_t)value;
                goto handled;
            case 0x86050:
                r->line_b = value & 65535;
                r->dirty |= 1;
                goto handled;
            case 0x860d0: case 0x860e0:
                r->line_d = value & 65535;
                r->dirty |= 2;
                if (k == 0x860d0 && r->mirror) w[0x860e0/4] = r->line_d;
                goto handled;
            case 0x5210: case 0x5200:
                goto handled;
            // Maintain ordered I2C1 events. Drain before reads and on overflow.
            case 0x5008:
                if ((value & 7) && r->used == 256) goto delegate;
                w[0x5000/4] |= (uint32_t)value;
                if (value & 7) r->stream[r->used++] = 256;
                goto handled;
            case 0x5050:
                if (r->used == 256 || (uint64_t)value > 255) goto delegate;
                r->stream[r->used++] = (uint32_t)value;
                goto handled;
            }
        }
    }
    if (read) {
        switch(k) {
        // CPU2 PTT inputs are external pins, resolved at each scheduling boundary.
        case 0x860d0: case 0x86150:
            if (!r->peer) goto delegate;
            w[k/4] = k == 0x860d0 ? r->port_d : r->port_f;
            break;
        case 0x5000: case 0x5200:
            w[k/4] &= ~31u;
            break;
        case 0x5010: case 0x9000: case 0x9070: case 0x81040:
        case 0x81030: case 0x860e0:
            break;
        case 0x5a10:
            if (!r->spi_mode) goto delegate;
            w[k/4] = 8 | (r->spi_mode == 2);
            break;
        case 0x5a20:
            if (!r->spi_mode) goto delegate;
            w[k/4] = r->spi_mode == 2 ? r->spi_word : 0;
            r->consumed |= r->spi_mode == 2;
            r->spi_mode = 1;
            break;
        case 0x7010: w[k/4] = 0; break;
        case 0x7040: w[k/4] = 3; break;
        default: goto delegate;
        }
    } else {
        switch(k) {
        case 0x9004: w[0x9000/4] = 0; break;
        case 0x9008:
            if (value & 2) {
                if (!r->adc_enabled) goto delegate;
                uint32_t ch = (w[0x9040/4] >> 16) & 15;
                w[0x9070/4] = r->adc[ch];
                w[0x9000/4] = 0x8001;
                r->samples[ch]++;
                r->changed |= 1u << ch;
                break;
            }
            w[0x9000/4] |= (uint32_t)value;
            break;
        case 0x7020:
            if (!r->panel) goto delegate;
            r->control = value & 255;
            break;
        case 0x86184: w[0x86180/4] &= ~(uint32_t)value; break;
        case 0x86188: w[0x86180/4] |= (uint32_t)value; break;
        case 0x5a14: w[0x5a10/4] &= ~(uint32_t)value; break;
        case 0x5a30: case 0x5a00:
        case 0x9040: break; // Unicorn performs the actual store after this hook.
        case 0x81034: case 0x81044: case 0x81074: case 0x81104: case 0x5a04:
            w[k/4-1] &= ~(uint32_t)value;
            break;
        case 0x81038: case 0x81048: case 0x81078: case 0x81108: case 0x5a08:
            w[k/4-2] |= (uint32_t)value;
            break;
        default: goto delegate;
        }
    }
handled:
    r->handled++;
    return;
delegate:
    r->delegated++;
    r->fallback(uc,op,address,size,value,0);
}

// Diagnostic program points with no register-dependent side effects.
typedef struct {
    void (*first)(void *, uint64_t, uint32_t, void *);
    uint64_t count;
} Visit;

EXPORT void visit(void *uc, uint64_t pc, uint32_t size, Visit *point) {
    if (++point->count == 1) point->first(uc, pc, size, 0);
}

// Fast paths for the simulated CP0 shadow registers during an interrupt.
// Outside an ISR, the Python Counter remains authoritative.
typedef struct {
    int (*read)(void *,int,void *);
    int (*write)(void *,int,const void *);
    int (*stop)(void *);
    uint32_t active, returned, error, cp[3];
} Shadow;
typedef struct {
    Shadow *state;
    void (*fallback)(void *,uint64_t,uint32_t,void *);
    uint32_t op, reg, index;
} Instruction;

EXPORT void special(void *uc, uint64_t pc, uint32_t size, Instruction *i) {
    Shadow *s = i->state;
    if (!s->active) { i->fallback(uc,pc,size,0); return; }
    uint32_t *v = &s->cp[i->index];
    if (i->op == 4) {
        s->returned = 1;
        s->stop(uc);
        return;
    }
    if (i->op == 0) s->error = s->read(uc,i->reg,v);
    else {
        s->error = s->write(uc,i->reg,v);
        if (i->op >= 2) *v = (*v & ~1u) | (i->op - 2);
    }
    if (s->error) s->stop(uc);
}

#include <stddef.h>
#include "core_loop.h"
