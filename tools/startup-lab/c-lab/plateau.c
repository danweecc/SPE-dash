/* Virtual PIC32 only. Bounded search, no PA permission and no EEPROM writes.
 * The 8-neighbour trajectory is ours. Only scalar bridge ADCs are available. */
#include "lab.h"

typedef struct {
  int l, c, side, swr;
} Point;
static Point center, best, probe, start, winner, previous;
static int frequency, phase, age, forward, reverse, index_in_round;
static int side_best, near_count, near_last;
static int scale, rounds, last_swr, stable, samples;
static const int dl[] = {1, -1, 0, 0, 1, 1, -1, -1};
static const int dc[] = {0, 0, 1, -1, 1, -1, 1, -1};
enum { BASELINE, SEARCH, ENDPOINT, VERIFY_BEST, COMPLETE };

static void set_point(Point p) {
  probe = p;
  age = forward = reverse = 0;
  status.l = p.l;
  status.c = p.c;
  expander(33, 18, p.l);
  expander(32, 18, p.c);
  expander(32, 19, p.c >> 8);
  expander(33, 19, p.side ? 1 : 2);
}

static void next(void) {
  while (index_in_round < 8) {
    int i = index_in_round++;
    Point p = center;
    p.l += dl[i] * (scale > 4 ? scale / 4 : 1);
    p.c += dc[i] * scale;
    if (p.l < 0 || p.c < 0 || p.l > 127 || p.c > 1023)
      continue;
    phase = SEARCH;
    set_point(p);
    return;
  }
  phase = ENDPOINT;
  set_point(winner);
}

static void begin_round(void) {
  index_in_round = 0;
  winner = center;
  next();
}

static void begin_side(int side) {
  side_best = 1000000;
  scale = 16;
  while (scale * frequency < 180000)
    scale *= 2;
  phase = BASELINE;
  rounds = 0;
  last_swr = 0;
  set_point((Point){0, 0, side, 0});
}

void plateau_tick(u32 flags) {
  if (phase == COMPLETE)
    return;
  if (!(flags & OFF) || (flags & GRANT) || !(flags & KEYED) ||
      sim_read(V_ENABLE) || sim_read(V_TUNE) != 2) {
    fail(PROTECT);
    return;
  }
  if (!frequency) {
    frequency = sim_read(V_KHZ);
    if (frequency < 1800 || frequency > 30000) {
      fail(INVALID);
      return;
    }
    state(READY);
    sim_out(8, 1);
    best.swr = 1000000;
    begin_side(1);
    return;
  }
  if (sim_read(V_KHZ) != (u32)frequency) {
    fail(INVALID);
    return;
  }
  if (++age <= 15)
    return;
  int f = adc(0), r = adc(1);
  if (f < 26 || f >= 1023 || r >= f) {
    fail(PROTECT);
    return;
  }
  forward += f;
  reverse += r;
  if (age < 47)
    return;
  probe.swr = (1000 * (forward + reverse) + (forward - reverse) / 2) /
              (forward - reverse);
  sim_out(20, ++samples);
  if (samples > 500) {
    fail(INVALID);
    return;
  }
  if (phase == BASELINE && probe.side && !near_count) {
    start = probe;
    if (probe.swr >= 3500) {
      fail(PROTECT);
      return;
    }
  }
  /* Three independent dwell windows on one unchanged network. If a
   * confirmation misses, process the latest sample in the original phase. */
  if (sim_read(24) && phase != VERIFY_BEST && probe.swr <= 1030 &&
      probe.swr <= start.swr + 10 &&
      (!near_count || (probe.swr <= near_last + 10 && near_last <= probe.swr + 10))) {
    near_last = probe.swr;
    if (++near_count < 3) {
      age = forward = reverse = 0;
      return;
    }
    sim_out(25, 1);
    phase = VERIFY_BEST;
  }
  near_count = 0;
  if (phase == VERIFY_BEST) {
    if (probe.swr > start.swr + 10) {
      fail(PROTECT);
      return;
    }
    phase = COMPLETE;
    sim_out(8, 2);
    lcd(1, "LAB SEARCH COMPLETE");
    return;
  }
  if (phase == BASELINE) {
    center = probe;
    if (probe.swr < best.swr)
      best = probe;
    begin_round();
    return;
  }
  if (phase == SEARCH) {
    if (probe.swr + 6 < winner.swr)
      winner = probe;
    next();
    return;
  }
  if (probe.swr < best.swr)
    best = probe;
  if (probe.swr < side_best)
    side_best = probe.swr;
  /* At unit spacing the center uniquely determines the entire ordered
   * in-bounds path. Require a settled, unchanged winner on repeat. */
  int same = center.l == probe.l && center.c == probe.c;
  int repeat = !sim_read(23) && probe.swr <= side_best + 10 && scale == 1 &&
               same && last_swr && previous.l == center.l &&
               previous.c == center.c && probe.swr <= last_swr + 10 &&
               last_swr <= probe.swr + 10;
  previous = center;
  last_swr = scale == 1 ? probe.swr : 0;
  center = probe;
  if (scale > 1 && (same || ++rounds >= 4)) {
    scale /= 2;
    rounds = 0;
  } else if (scale == 1 && (repeat || ++rounds >= 8)) {
    if (repeat)
      sim_out(21, ++stable);
    if (center.side)
      begin_side(0);
    else {
      phase = VERIFY_BEST;
      set_point(best);
    }
    return;
  }
  begin_round();
}
