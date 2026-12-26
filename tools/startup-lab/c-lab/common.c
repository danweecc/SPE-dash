#include "lab.h"
volatile struct report status __attribute__((section(".report")));
static u32 phase;
void state(u32 next) {
  if (status.state == next)
    return;
  status.state = next;
  uart(next);
#if ROLE == 1
  static const char *const names[] = {"BOOT",
                                      "WAIT POWER",
                                      "SYNC",
                                      "IDLE",
                                      "GUARD",
                                      "FILTER",
                                      "ANTENNA",
                                      "INDUCTOR",
                                      "CAPACITOR",
                                      "SETTLE",
                                      "READY",
                                      "TX MODEL",
                                      "FAULT - RESET REQUIRED"};
  lcd(1, names[next]);
  led(next);
#endif
}
void fail(u32 cause) {
  status.fault |= cause;
  inhibit();
  state(FAULT);
}
void boot(void) {
  hal_init();
  inhibit();
  status.model = sim_read(V_MODEL);
  app_init();
  if (status.model > TAURUS_1K)
    fail(INVALID);
  else
    state(WAIT_POWER);
}
void on_timer(void) {
  if (!phase) {
    phase = 1;
    status.ms++;
    u32 flags = app_flags();
    if (status.fault)
      flags |= TRIP;
    status.sent = (ROLE << 24) | ((status.ms & 65535) << 8) | flags;
    spi_send(status.sent);
    return;
  }
  phase = 0;
  u32 word = spi_read();
  status.received = word;
  if (status.fault)
    return;
  if ((word >> 8) != (((3 - ROLE) << 16) | (status.ms & 65535))) {
    status.good = 0;
    if (status.ms > 3)
      fail(LINK);
    return;
  }
  if (word & TRIP) {
    fail(PEER);
    return;
  }
  if (status.good < 3)
    status.good++;
  app_step(word & 255);
}
