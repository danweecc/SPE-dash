/* Simulator experiment only. No relay, EEPROM, USB or hardware interface.
 * probe returns reflected ADC count at fixed forward power, negative on abort.
 * The caller supplies a previously admitted test case and a repeatable detector. */
typedef struct { int l, c, side, score; } point;
typedef int (*detector)(int, int, int);
enum { BUDGET = 112 };

typedef struct {
    detector read;
    int count;
    point history[BUDGET];
    point best;
} search;

static int visit(search *s, point *center, int l, int c, int side) {
    if (l < 0 || l > 127 || c < 0 || c > 1023) return 0;
    point p = {l, c, side, 0};
    for (int i = 0; i < s->count; ++i) {
        point q = s->history[i];
        if (q.l == l && q.c == c && q.side == side) {
            if (q.score < center->score) *center = q;
            return 0;
        }
    }
    if (s->count == BUDGET) return 1;
    p.score = s->read(l,c,side);
    if (p.score < 0) return -1;
    s->history[s->count++] = p;
    if (p.score < center->score) *center = p;
    if (p.score < s->best.score) s->best = p;
    return p.score <= 1;
}

/* Scan both sides with coarse axial and diagonal probes, then halve spacing.
 * Strict improvement prevents flat regions from causing back-and-forth walks. */
int tune(int khz, detector read, point *result) {
    if (!read || !result || khz < 1000 || khz > 30000) return -1;
    search s = {.read=read, .best={0,0,1,1024}};
    point centers[2] = {s.best,s.best};
    int step = 1;
    while (step * khz < 50000) step *= 2;
    static const int directions[][2] = {
        {1,0},{-1,0},{0,1},{0,-1},{1,1},{-1,-1},{1,-1},{-1,1}
    };
    for (int spacing=step*4; spacing; spacing/=2) {
        for (int side=1; side>=0; --side) {
            point *center = &centers[side];
            int status = visit(&s,center,0,0,side);
            if (status < 0) return -1;
            if (status) goto done;
            for (int iteration=0; iteration<6; ++iteration) {
                point origin = *center;
                int dl = spacing >= 4 ? spacing/4 : 1;
                for (int i=0; i<8; ++i) {
                    status = visit(&s,center,origin.l + dl*directions[i][0],
                                   origin.c + spacing*directions[i][1],side);
                    if (status < 0) return -1;
                    if (status) goto done;
                }
                if (center->score == origin.score) break;
            }
        }
    }
done:
    *result = s.best;
    return s.count;
}

/* Optional host-side refinement. The callback supplies forward and reverse
 * sums for each half-window after settling. Nonzero return aborts immediately.
 * A successful return leaves the selected setting under a fresh observation.
 * Use a separate result object: fine scores are 100000*R/F, not ADC counts. */
typedef struct { int f1, r1, f2, r2; } sums;
typedef int (*observe)(int, int, int, int, sums *);
typedef struct { point p; int spread; } reading;

static int ratio(int f, int r) {
    if (f <= 0 || r < 0 || r >= f) return -1;
    return (int)((100000LL*r + f/2)/f);
}

static int sample(observe read, int ms, reading *x) {
    sums v = {0};
    if (read(x->p.l,x->p.c,x->p.side,ms,&v)) return -1;
    int n = ms-15;
    if (v.f1 < 26*(n/2) || v.f2 < 26*(n-n/2) ||
        v.f1 > 1023*(n/2) || v.f2 > 1023*(n-n/2)) return -1;
    int a = ratio(v.f1,v.r1), b = ratio(v.f2,v.r2);
    if (a<0 || b<0) return -1;
    x->p.score = ratio(v.f1+v.f2,v.r1+v.r2);
    x->spread = a>b ? a-b : b-a;
    return 0;
}

/* ms=0 permits one extra 75 ms read on disagreement. Count each window
 * against the limit and preserve space for confirmation and rollback. */
static int measure(observe read, int ms, reading *x, int adaptive, int *used, int limit) {
    if (*used >= limit || sample(read,ms,x)) return -1;
    ++*used;
    if (adaptive && x->spread>180 && *used<limit) {
        reading y=*x;
        if (sample(read,ms,&y)) return -1;
        ++*used;
        int delta = x->p.score-y.p.score;
        x->spread = delta<0 ? -delta : delta;
        x->p.score = (x->p.score+y.p.score+1)/2;
    }
    return 0;
}

int refine(const point *start, observe read, int ms, int budget_ms, point *out) {
    int adaptive = ms==0;
    if (adaptive) ms=75;
    if (!start || !read || !out || ms<47 || ms>250 || budget_ms<2*ms ||
        start->l<0 || start->l>127 || start->c<0 || start->c>1023 ||
        start->side<0 || start->side>1) return -1;
    reading initial = {*start,0};
    int used=0, max=budget_ms/ms;
    if (measure(read,ms,&initial,adaptive,&used,max-1)) return -1;
    reading best=initial;
    /* Nominal SWR <= 1.02: just confirm. Favor coupled steps for larger errors. */
    static const int offsets[][2] = {
        {1,8},{-1,-8},{1,-8},{-1,8},{1,6},{-1,-6},{1,-6},{-1,6},
        {0,1},{0,-1},{1,0},{-1,0},{1,1},{-1,-1},{1,-1},{-1,1}
    };
    int first = initial.p.score>2500 ? 0 : 8;
    for (int i=first; i<16 && used+2<max && best.p.score>990; ++i) {
        reading x=initial;
        x.p.l+=offsets[i][0];
        x.p.c+=offsets[i][1];
        if (x.p.l<0 || x.p.l>127 || x.p.c<0 || x.p.c>1023) continue;
        if (measure(read,ms,&x,adaptive,&used,max-2)) return -1;
        if (x.p.score + 60 + (x.spread+best.spread)/2 < best.p.score) best=x;
    }
    int moved = best.p.l!=start->l || best.p.c!=start->c;
    if (measure(read,ms,&best,adaptive,&used,max-moved)) return -1;
    if (moved &&
        best.p.score+60+(best.spread+initial.spread)/2 >= initial.p.score) {
        best=initial;
        if (measure(read,ms,&best,adaptive,&used,max)) return -1;
    }
    *out=best.p;
    return used;
}
