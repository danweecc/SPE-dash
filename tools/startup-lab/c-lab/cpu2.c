/* CPU2 owns simulated rails and the independent transmit grant. */
#include "lab.h"
static u32 stable, qualified, ptt;
void inhibit(void) {
  status.permit = 0;
  if (status.fault)
    sim_out(V_PA, 0);
  gpio(5, 1, status.model != TWO_K);
}
void app_init(void) {
  sim_out(V_LOGIC, 1);
  sim_out(V_PA, 0);
  inhibit();
}
u32 app_flags(void) {
  ptt = !(pins(5) & 4096);
  if (adc(0) >= 245)
    fail(HOT);
  if (!(pins(0) & 1))
    fail(PROTECT);
  if (!sim_read(V_POWER)) {
    stable = 0;
    if (qualified || status.ms >= 50)
      fail(POWER);
  } else if (stable < 5)
    stable++;
  if (status.fault) {
    sim_out(V_PA, 0);
    return TRIP;
  }
  return (qualified ? GOOD : 0) | (status.permit ? GRANT : OFF) |
         (ptt ? KEYED : 0);
}
void app_step(u32 flags) {
  if (!qualified && stable == 5 && status.good == 3) {
    qualified = 1;
    sim_out(V_PA, 1);
    state(SYNC);
  }
  if (!qualified)
    return;
  if ((flags & REQUEST) && ptt) {
    status.permit = 1;
    gpio(5, 1, status.model == TWO_K);
    state(TX);
  } else {
    inhibit();
    state(READY);
  }
}
