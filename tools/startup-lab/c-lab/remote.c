/* UART2: small dashboard subset, independent of the internal SPI protocol. */
#include "lab.h"
static void header(u8 type) {
  for (int i = 0; i < 3; i++)
    remote_tx(0xaa);
  remote_tx(type);
}
static void checksum(u32 sum) {
  remote_tx(sum);
  remote_tx(sum >> 8);
}
static void report_status(void) {
  // Fixed-width simulated measurements. Only mode, TX, band, ANT and fault
  // vary.
  static const char text[] =
      ",13K,S,R,A,1,03,1a,0r,L,0000, 0.00, 0.00, 0.0, 0.0, 25,000,000,N,N,";
  u32 sum = 0;
  header(67);
  for (u32 i = 0; i < 67; i++) {
    u8 v = text[i];
    if (i == 1 && status.model == TWO_K)
      v = '2';
    if (i == 2 && status.model != SMALL)
      v = '0';
    if (i == 3 && status.model == TAURUS_1K)
      v = 'T';
    if (i == 5 && !status.fault && sim_read(V_ENABLE))
      v = 'O';
    if (i == 7 && status.permit)
      v = 'T';
    if (i == 14 && status.band == 20)
      v = '5';
    if (i == 16 && status.antenna == 2)
      v = '2';
    if (i == 65 && status.fault)
      v = 'A';
    sum += v;
    remote_tx(v);
  }
  checksum(sum);
  remote_tx(',');
  remote_tx(13);
  remote_tx(10);
}
static void screen(void) {
  header(0x6a);
  remote_tx(1);
  remote_tx(149);
  remote_tx(254);
  remote_tx(1);
  remote_tx(0xf8);
  u32 sum = 249;
  for (u32 i = 0; i < 360; i++) {
    u8 v = i < 320 ? display_bytes[i] : 0;
    sum += v;
    remote_tx(v);
  }
  checksum(sum);
}
u32 remote_key(void) {
  static u32 n, cmd;
  for (int i = 0; i < 24 && remote_ready(); i++) {
    u8 b = remote_rx();
    if (n < 3)
      n = b == 0x55 ? n + 1 : 0;
    else if (n == 3)
      n = b == 1 ? 4 : b == 0x55 ? 3 : 0;
    else if (n == 4) {
      cmd = b;
      n++;
    } else {
      n = 0;
      if (b != cmd)
        continue;
      if (cmd == 0x90)
        report_status();
      else if (cmd == 0x80)
        screen();
      else if (cmd == 4 || cmd == 0x81) {
        header(1);
        remote_tx(cmd);
        remote_tx(cmd);
        return cmd;
      }
      return 0;
    }
  }
  return 0;
}
