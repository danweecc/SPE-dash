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
