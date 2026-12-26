/* Standalone virtual instrument. Never grants PA drive. Inputs are the
 * simulated ADC pair and test frequency, not a host-supplied impedance. */
#include "lab.h"

struct setting {
  int l, c, side, rho;
};
enum { PROBE, SEED, RECHECK, LOCAL, VERIFY, RETURN, DONE };
static struct setting current, shortlist[3], best, center, initial, seeds[4];
static int af, ar;
static int phase, idx, age, f, pl, pc, probes, sf, sr, first[3], roundno;
static int bound(int x, int hi) { return x < 0 ? 0 : x > hi ? hi : x; }
static int root(int n) {
  int r = 0;
  for (int i = 512; i; i >>= 1)
    if ((r + i) * (r + i) <= n)
      r += i;
  return r;
}
/* Reactance and susceptance normalized to 50 ohms, scaled by 1000. */
static int cap(int code) {
  static const int pf2[] = {5, 10, 20, 40, 80, 160, 328, 656, 1320, 2640};
  int v = 0;
  for (int i = 0; i < 10; i++)
    if (code & (1 << i))
      v += pf2[i];
  return (v * f + 3183) / 6366;
}
static int code(int b) {
  int v = 0;
  for (int i = 512; i; i >>= 1)
    if (cap(v + i) <= b)
      v += i;
  return v < 1023 && cap(v + 1) - b < b - cap(v) ? v + 1 : v;
}
static struct setting candidate(int l, int c, int side) {
  struct setting p = {bound(l, 127), bound(c, 1023), side, 10001};
  return p;
}
static int same(struct setting a, struct setting b) {
  return a.l == b.l && a.c == b.c && a.side == b.side;
}
static void apply(struct setting p) {
  current = p;
  sf = sr = age = 0;
  status.l = p.l;
  status.c = p.c;
  expander(33, 18, p.l);
  expander(32, 18, p.c);
  expander(32, 19, p.c >> 8);
  expander(33, 19, p.side ? 1 : 2);
}
static void rank_candidate(void) {
  struct setting p = current;
  for (int i = 0; i < 3; i++) {
    if (shortlist[i].rho <= 10000 && same(p, shortlist[i]))
      return;
    if (p.rho < shortlist[i].rho) {
      struct setting old = shortlist[i];
      shortlist[i] = p;
      p = old;
    }
  }
}
static int factor(int rho) {
  int g = (rho + 5) / 10;
  return 1000 + (2000 * g * g) / (1000000 - g * g);
}
static int solve(void) {
  int a = first[0], d = first[1], e = first[2];
  int x = (pl * f + 79) / 159, b = cap(pc);
  int slope = (d - a) * 1000 / x;
  int u = 2000 * ((d - e) * 1000 / b + b * d / 1000 - slope) / (x + b);
  int v = slope - x * u / 2000;
  int inv = 2 * a - u;
  if (u < 150 || u > 6000 || inv < 150 || inv > 6000 || v > 5000 || v < -5000)
    return 0;
  int r = 1000000 / u, h = 1000 * v / u, g = 1000000 / inv, k = 1000 * v / inv;
  sim_out(12, r);
  sim_out(16, h);
  int t = root(r * (1000 - r)), j = root(g * (1000 - g));
  seeds[0] = candidate(((t - h) * 159 + f / 2) / f, code(t * 1000 / r), 0);
  seeds[1] = candidate((j * 1000 / g * 159 + f / 2) / f, code(j + k), 1);
  seeds[2] = candidate((-h * 159 + f / 2) / f, 0, 0);
  seeds[3] = candidate(0, code(k), 1);
  return 1;
}

/* Private scratch record for a single test. No amplifier EEPROM layout. */
static void finish(void) {
  int data[3] = {current.l, current.c & 255,
                 (current.c >> 8) | (current.side << 6)};
  for (int i = 0; i < 3; i++) {
    if (ee_read(0x300 + i) != (u32)data[i])
      bench_write(0x300 + i, data[i]);
    if (ee_read(0x300 + i) != (u32)data[i]) {
      fail(BUS);
      return;
    }
  }
  phase = DONE;
  sim_out(8, 2);
  lcd(1, "ATU TEST COMPLETE");
}
static void advance_search(void) {
  static const int dl[] = {1, -1, 0, 0, 1, -1, 1, -1};
  static const int dc[] = {0, 0, 1, -1, 1, -1, -1, 1};
  while (phase == LOCAL) {
    if (best.rho <= 90 || roundno == 3) {
      phase = VERIFY;
      apply(best);
      return;
    }
    /* If the winning branch uses almost no shunt capacitance, also
     * test the other placement locally before accepting that boundary. */
    if (idx == 8 && roundno == 2 && center.c <= 4 && best.rho > 200) {
      ++idx;
      apply(candidate(center.l, center.c, 1 - center.side));
      return;
    }
    if (idx == 9) {
      ++idx;
      apply(candidate(center.l, center.c + 1, 1 - center.side));
      return;
    }
    if (idx == 10) {
      ++idx;
      apply(candidate(center.l, center.c + 2, 1 - center.side));
      return;
    }
    if (idx >= 8) {
      ++roundno;
      idx = 0;
      center = best;
      continue;
    }
    int l = center.l + dl[idx] * (roundno == 0 ? 2 : 1);
    int c = center.c + dc[idx] * (roundno == 0 ? 8 : roundno == 1 ? 4 : 1);
    ++idx;
    if (l < 0 || l > 127 || c < 0 || c > 1023)
      continue;
    apply(candidate(l, c, center.side));
    return;
  }
}

void tune_tick(u32 flags) {
  if (phase == DONE)
    return;
  if (!(flags & OFF) || (flags & GRANT) || !(flags & KEYED) ||
      sim_read(V_ENABLE)) {
    fail(PROTECT);
    return;
  }
  if (!f) {
    f = sim_read(V_KHZ);
    if (f < 1800 || f > 30000) {
      fail(INVALID);
      return;
    }
    pl = (111408 + f / 2) / f;
    pc = (891268 + f / 2) / f;
    for (int i = 0; i < 3; i++)
      shortlist[i] = candidate(0, 0, 0);
    sim_out(8, 1);
    state(READY);
    apply(candidate(0, 0, 0));
    return;
  }
  if ((int)sim_read(V_KHZ) != f) {
    fail(INVALID);
    return;
  }
  if (++age <= 15)
    return;
  int forward = adc(0), reverse = adc(1);
  if (forward < 26 || forward > 1023 || reverse >= forward) {
    fail(PROTECT);
    return;
  }
  if (phase == PROBE && !idx) {
    af += adc(2);
    ar += adc(3);
  }
  sf += forward;
  sr += reverse;
  if (age < 75)
    return;
  current.rho = (10000 * sr + sf / 2) / sf;
  sim_out(20, ++probes);
  if (probes > 40 || current.rho > 9000) {
    fail(INVALID);
    return;
  }
  if (phase == PROBE) {
    if (!idx) {
      /* Virtual standby antenna path uses a 1.11 reverse correction.
       * Reject SWR >=3.5 (rho >=5/9) independently of the input bridge. */
      if (af < 26 * 60 || ar * 111 * 9 >= af * 500) {
        fail(PROTECT);
        return;
      }
      initial = current;
    }
    rank_candidate();
    first[idx++] = factor(current.rho);
    if (idx < 3) {
      apply(candidate(pl, idx == 2 ? pc : 0, 0));
      return;
    }
    if (!solve()) {
      fail(INVALID);
      return;
    }
    phase = SEED;
    idx = 0;
    apply(seeds[0]);
  } else if (phase == SEED) {
    rank_candidate();
    if (++idx < 4) {
      apply(seeds[idx]);
      return;
    }
    phase = RECHECK;
    idx = 0;
    best = initial;
    apply(shortlist[0]);
  } else if (phase == RECHECK) {
    int old = shortlist[idx].rho;
    current.rho = (old + current.rho + 1) / 2;
    if (current.rho < best.rho)
      best = current;
    if (++idx < 3) {
      apply(shortlist[idx]);
      return;
    }
    phase = LOCAL;
    center = best;
    idx = 0;
    advance_search();
  } else if (phase == LOCAL) {
    if (current.rho + 6 < best.rho)
      best = current;
    advance_search();
  } else if (phase == VERIFY && current.rho > initial.rho + 12) {
    phase = RETURN;
    apply(initial);
  } else {
    finish();
  }
}
