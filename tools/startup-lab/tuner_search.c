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
