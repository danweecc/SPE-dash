// One caller and one persistent peer per pair. Only the caller handles the bus.
// The lock protects the mailbox, never held across either guest callback.
#include <stdlib.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#define API __declspec(dllexport)
typedef SRWLOCK Lock;
typedef CONDITION_VARIABLE Event;
#define lock(p) AcquireSRWLockExclusive(&(p)->mutex)
#define unlock(p) ReleaseSRWLockExclusive(&(p)->mutex)
#define wait_for(p) SleepConditionVariableSRW(&(p)->cv,&(p)->mutex,INFINITE,0)
#define signal_one(p) WakeConditionVariable(&(p)->cv)
#else
#include <pthread.h>
#define API __attribute__((visibility("default")))
typedef pthread_mutex_t Lock;
typedef pthread_cond_t Event;
#define lock(p) pthread_mutex_lock(&(p)->mutex)
#define unlock(p) pthread_mutex_unlock(&(p)->mutex)
#define wait_for(p) pthread_cond_wait(&(p)->cv,&(p)->mutex)
#define signal_one(p) pthread_cond_signal(&(p)->cv)
#endif

extern void core_exec(void *, int);
typedef void (*Step)(int);
typedef struct {
    void *main_core, *peer_core;
    Lock mutex;
    Event cv;
    int delta; // zero idle, positive work, negative shutdown
} Pair;

API Pair *pair_new(void) {
    Pair *p = calloc(1, sizeof(*p));
    if (!p) return NULL;
#ifdef _WIN32
    InitializeSRWLock(&p->mutex);
    InitializeConditionVariable(&p->cv);
#else
    if (pthread_mutex_init(&p->mutex, NULL)) { free(p); return NULL; }
    if (pthread_cond_init(&p->cv, NULL)) {
        pthread_mutex_destroy(&p->mutex);
        free(p);
        return NULL;
    }
#endif
    return p;
}

API void pair_worker(Pair *p, Step peer) {
    lock(p);
    for (;;) {
        while (!p->delta) wait_for(p);
        int delta = p->delta;
        if (delta < 0) break;
        unlock(p);
        if (peer) peer(delta);
        else core_exec(p->peer_core, delta);
        lock(p);
        p->delta = 0;
        signal_one(p);
    }
    unlock(p);
}

API void pair_run(Pair *p, Step main_step, int delta) {
    lock(p);
    p->delta = delta;
    signal_one(p);
    unlock(p);
    if (main_step) main_step(delta);
    else core_exec(p->main_core, delta);
    lock(p);
    while (p->delta) wait_for(p);
    unlock(p);
}

API void pair_stop(Pair *p) {
    lock(p);
    p->delta = -1;
    signal_one(p);
    unlock(p);
}

// Only after joining the worker.
API void pair_free(Pair *p) {
#ifndef _WIN32
    pthread_cond_destroy(&p->cv);
    pthread_mutex_destroy(&p->mutex);
#endif
    free(p);
}

API void core_worker(Pair *p) { pair_worker(p, NULL); }

API void parallel_cores(Pair *p, void *a, void *b, int delta) {
    // Previous work has joined. Publish both pointers before waking the peer.
    p->main_core = a;
    p->peer_core = b;
    pair_run(p, NULL, delta);
}
