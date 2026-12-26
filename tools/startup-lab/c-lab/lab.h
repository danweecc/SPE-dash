/* Startup Lab only. All registers below describe the emulator contract. */
#pragma once
typedef unsigned int u32;
typedef unsigned char u8;
_Static_assert(sizeof(u32) == 4, "MIPS32 required");

enum {
  BOOT,
  WAIT_POWER,
  SYNC,
  IDLE,
  GUARD,
  FILTER,
  ANTENNA,
  INDUCTOR,
  CAPACITOR,
  SETTLE,
  READY,
  TX,
  FAULT
};
enum {
  LINK = 1,
  POWER = 2,
  HOT = 4,
  PROTECT = 8,
  INVALID = 16,
  BUS = 32,
  PEER = 64
};
enum { GOOD = 1, OFF = 2, TRIP = 4, REQUEST = 8, GRANT = 16, KEYED = 32 };
enum { V_POWER, V_KHZ, V_KEY, V_MODEL, V_ENABLE, V_LOGIC, V_PA, V_TUNE };
enum { SMALL, TWO_K, TAURUS_1K };
struct report {
  u32 ms, state, fault, good, sent, received, permit, band, antenna, l, c,
      model;
};
extern volatile struct report status;
void boot(void);
void on_timer(void);
void app_init(void);
void tune_tick(u32 flags);
void plateau_tick(u32 flags);
void bench_write(u32 addr, u8 value);
u32 app_flags(void);
void app_step(u32 flags);
void inhibit(void);
void fail(u32 cause);
void state(u32 next);
void hal_init(void);
u32 sim_read(u32 index);
void sim_out(u32 index, u32 value);
void uart(u8 byte);
void spi_send(u32 value);
u32 spi_read(void);
void lcd(u32 row, const char *s);
u32 adc(u32 channel);
u32 pins(u32 port);
void gpio(u32 port, u32 mask, u32 high);
u32 keypad(void);
u32 ee_read(u32 addr);
void expander(u32 dev, u32 reg, u8 value);
void led(u32 bits);

extern u8 display_bytes[320];
u32 remote_key(void);
u32 remote_ready(void);
u8 remote_rx(void);
void remote_tx(u8 byte);
