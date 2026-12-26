/* CPU1 controls virtual routing. Only the bench frequency fixtures are defined.
 */
#include "lab.h"
struct route {
  u32 band, ant, slot;
};
static struct route target;
static u32 deadline, antenna, request, armed, next_l, next_c;
static int same(struct route r) {
  return r.band == target.band && r.ant == target.ant && r.slot == target.slot;
}
void inhibit(void) {
  request = 0;
  status.permit = 0;
  gpio(5, 2, 1);
  gpio(0, 128, 0);
}
void app_init(void) {
  antenna = 1;
  lcd(0, "DUAL PIC32 / SIM ONLY");
  for (u32 dev = 32; dev <= 34; dev++) {
    expander(dev, 0, 0);
    expander(dev, 1, 0);
  }
}
u32 app_flags(void) {
  if ((pins(0) & 0xc000) != 0xc000)
    fail(PROTECT);
  if (adc(5) >= 245)
    fail(HOT);
  u32 cmd = remote_key();
  if (!status.fault && (keypad() == 4 || cmd == 4))
    antenna = 3 - antenna;
  return request ? REQUEST : OFF;
}
static void wait_for(u32 next, u32 ms) {
  deadline = status.ms + ms;
  state(next);
}
static u32 bank_bits(void) { return target.band == 20 ? 8 : 16; }
static void set_filter(void) {
  if (status.model == TWO_K)
    expander(33, 19, bank_bits() | 2);
  else
    expander(34, 18, target.band == 20 ? 32 : 128);
}
static void start_route(struct route r) {
  inhibit();
  u32 addr = 0x10400 + r.slot * 3 + (r.ant - 1) * 1024;
  next_l = ee_read(addr);
  next_c = ee_read(addr + 1);
  if (next_l > 127 || next_c == 255 || ee_read(addr + 2) != 0) {
    fail(BUS);
    return;
  }
  target = r;
  wait_for(GUARD, 4);
}
void app_step(u32 flags) {
  if (!(flags & GOOD)) {
    if (armed || status.ms >= 55)
      fail(POWER);
    return;
  }
  if (status.good < 3)
    return;
  armed = 1;
  static u32 tuning;
  if (sim_read(V_TUNE) || tuning) {
    if (!tuning && (target.band || status.permit)) { fail(INVALID); return; }
    if (!tuning) tuning=sim_read(V_TUNE);
    inhibit();
    if (tuning==2) plateau_tick(flags);
    else if (tuning==1) tune_tick(flags);
    else fail(INVALID);
    return;
  }
  u32 f = sim_read(V_KHZ);
  struct route r = {f == 14200 ? 20u : 40u, antenna,
                    f == 14200  ? 77u
                    : f == 7160 ? 61u
                                : 60u};
  if (status.model == TAURUS_1K && r.band == 40)
    r.slot += 20;
  if (f != 7140 && f != 7160 && f != 14200) {
    fail(INVALID);
    return;
  }
  if (!same(r)) {
    start_route(r);
    return;
  }
  if (status.state == READY || status.state == TX) {
    if (!(flags & KEYED) || !sim_read(V_ENABLE)) {
      inhibit();
      state(READY);
    } else {
      request = 1;
      if (flags & GRANT) {
        gpio(0, 128, 1);
        gpio(5, 2, 0);
        status.permit = 1;
        state(TX);
      } else if (status.permit)
        fail(PROTECT);
    }
    return;
  }
  if ((int)(status.ms - deadline) < 0)
    return;
  if (!(flags & OFF) || (flags & GRANT)) {
    fail(PROTECT);
    return;
  }
  switch (status.state) {
  case GUARD:
    if (status.band != target.band) {
      status.band = 0;
      if (status.model != TWO_K)
        expander(34, 18, 160);
      wait_for(FILTER, 21);
    } else
      wait_for(ANTENNA, 1);
    break;
  case FILTER:
    set_filter();
    status.band = target.band;
    wait_for(ANTENNA, 1);
    break;
  case ANTENNA:
    status.antenna = target.ant;
    expander(32, 19, target.ant == 1 ? 0 : 12);
    wait_for(INDUCTOR, 1);
    break;
  case INDUCTOR:
    status.l = next_l;
    expander(33, 18, status.l);
    wait_for(CAPACITOR, status.model == TWO_K ? 11 : 1);
    break;
  case CAPACITOR:
    status.c = next_c;
    expander(32, 18, status.c);
    wait_for(SETTLE, 20);
    break;
  case SETTLE:
    state(READY);
    break;
  default:
    fail(INVALID);
  }
}
