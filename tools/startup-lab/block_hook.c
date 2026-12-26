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
// behaviour always goes through the original handler, including ADC sampling.
typedef struct {
    void (*fallback)(void *, int, uint64_t, int, int64_t, void *);
    uint32_t *words;
    uint64_t handled, delegated;
    uint32_t offsets[10];
    int64_t values[10];
    uint32_t pos, count;
    uint32_t peer, port_d, port_f;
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
        case 0x7010: w[k/4] = 0; break;
        case 0x7040: w[k/4] = 3; break;
        default: goto delegate;
        }
    } else {
        switch(k) {
        case 0x9004: w[0x9000/4] = 0; break;
        case 0x9008:
            if (value & 2) goto delegate;
            w[0x9000/4] |= (uint32_t)value;
            break;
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
