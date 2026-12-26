#include "lab.h"
#define REG(x) (*(volatile u32 *)(0xbf800000u + (x)))
/* Private virtual test ports. No board pin or physical address is inferred. */
u32 sim_read(u32 index) { return REG(0x70000 + 4 * index); }
void sim_out(u32 index, u32 value) { REG(0x70000 + 4 * index) = value; }
u32 pins(u32 port) { return REG(0x86010 + 64 * port); }
void gpio(u32 port, u32 mask, u32 high) {
  REG((high ? 0x86028 : 0x86024) + 64 * port) = mask;
}
u8 display_bytes[320];
u32 remote_ready(void) { return REG(0x6210) & 1; }
u8 remote_rx(void) { return REG(0x6230); }
void remote_tx(u8 byte) { REG(0x6220) = byte; }
void uart(u8 byte) { REG(0x6020) = byte; }
void spi_send(u32 value) { REG(0x5a20) = value; }
u32 spi_read(void) { return (REG(0x5a10) & 1) ? REG(0x5a20) : 0; }
u32 adc(u32 channel) {
  REG(0x9040) = channel << 16;
  REG(0x9008) = 2;
  return REG(0x9070);
}
u32 keypad(void) {
  static u32 previous;
  u32 k = sim_read(V_KEY), edge = k != previous ? k : 0;
  previous = k;
  return edge;
}
static void pmp(u32 address, u32 byte) {
  REG(0x7020) = address;
  REG(0x7040) = byte;
}
void lcd(u32 row, const char *s) {
  u32 dest = 3200 + 40 * row;
  pmp(4, dest & 255);
  pmp(4, dest >> 8);
  pmp(5, 0x24);
  for (u32 i = 0; i < 24; i++) {
    display_bytes[row * 40 + i] = *s ? *s++ - 32 : 0;
    pmp(4, display_bytes[row * 40 + i]);
    pmp(5, 0xc0);
  }
}
void led(u32 bits) { REG(0x7020) = (bits & 31) << 3; }
void expander(u32 dev, u32 reg, u8 value) {
  REG(0x5008) = 1;
  REG(0x5050) = dev << 1;
  REG(0x5050) = reg;
  REG(0x5050) = value;
  REG(0x5008) = 4;
}
u32 ee_read(u32 addr) {
  u32 dev = 0xa0 | ((addr >> 14) & 14);
  REG(0x5208) = 1;
  REG(0x5250) = dev;
  REG(0x5250) = (addr >> 8) & 127;
  REG(0x5250) = addr & 255;
  REG(0x5208) = 2;
  REG(0x5250) = dev | 1;
  u32 result = REG(0x5260);
  REG(0x5208) = 4;
  return result;
}
void hal_init(void) { REG(0x5a00) = 0x8000; }

/* Only the synthetic CPU1 experiment uses this three-byte scratch area. */
void bench_write(u32 addr, u8 value) {
  if (addr<0x300 || addr>0x302) return;
  REG(0x5208) = 1;
  REG(0x5250) = 0xa0;
  REG(0x5250) = addr>>8;
  REG(0x5250) = addr&255;
  REG(0x5250) = value;
  REG(0x5208) = 4;
}
