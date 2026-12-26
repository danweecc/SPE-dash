/* Receive-only virtual CPU1. No TX grants, relay commands or persistent writes.
 * CPU2 clocks the link. The only return commands configure receive CAT. */
#include "lab.h"
volatile struct report status __attribute__((section(".report")));
static u32 last_report, half, page;
static void inhibit_all(void) {
  status.permit = 0;
  gpio(5, 2, 1);
  gpio(0, 128, 0);
}
static void latch(u32 cause) {
  if (!status.fault) {
    status.state = FAULT;
    lcd(1, "FAULT - RESET REQUIRED");
    led(FAULT);
  }
  status.fault |= cause;
}
void boot(void) {
  inhibit_all();
  hal_init();
  status.state = SYNC;
  lcd(0, "CPU1 LAB / RX ONLY");
  lcd(1, "WAIT FOR CPU2");
  lcd(2, "PA LOCKED OUT");
}
void on_timer(void) {
  inhibit_all();
  if (++half == 2) {
    ++status.ms;
    half = 0;
  }
  if ((pins(0) & 0xc000) != 0xc000)
    latch(PROTECT);
  if (adc(5) >= 245)
    latch(HOT);
  if (sim_read(V_ENABLE))
    latch(INVALID);
  u32 word = spi_read(), type = word >> 26;
  if (word && !status.fault && sim_read(38) == 1) {
    /* Only the tested receive-only ICOM fixture is allowed. */
    u32 slot = status.sent % 3;
    u32 config = sim_read(39 + (slot == 1));
    if (config == 0x0380ff || config == 0x0300ff || config == 0x0301ff) {
      /* Standby only, no OPERATE or power bits. */
      spi_send(slot == 2 ? 0x8c002202u | (sim_read(41) & 1)
                         : ((33u + slot) << 26) | config);
      ++status.sent;
    } else
      latch(INVALID);
  }
  if (word)
    status.received = word;
  if (type == 7) {
    last_report = status.ms;
    sim_out(32, word & 0x3ffffff);
    if (++status.good == 2 && !status.fault) {
      status.state = READY;
      lcd(1, "CPU2 REPORTS PRESENT");
      led(READY);
    }
  } else if (type == 2) {
    sim_out(33, word & 1023);
    sim_out(34, (word >> 16) & 1023);
  } else if (type == 5 || type == 6)
    sim_out(30 + type, word & 0xffffff);
  else if (type == 16) {
    u32 ptt = word & 3;
    sim_out(37, ptt);
    lcd(3, ptt == 1   ? "PTT IN1 / INHIBIT"
           : ptt == 2 ? "PTT IN2 / INHIBIT"
                      : "PTT IDLE");
  }
  if (last_report ? status.ms - last_report > 400 : status.ms > 2300)
    latch(LINK);
  if (keypad() == 12) {
    page ^= 1;
    lcd(2, page ? "DISPLAY / PEER MONITOR" : "PA LOCKED OUT");
  }
}
