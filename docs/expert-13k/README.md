# SPE Expert 1.3K-FA developer reference

[Back to the SPE-dash protocol guide](../amp-protocol.md)

**Serial protocol, LCD rendering and remote settings** · Firmware `09_11_21_B_V3` · Independent analysis · Revision 1.0

![Captured standby screen rendered with the custom characters from the firmware](figures/STANDBY.png)

*The amplifier supplied the character codes and attributes in a recorded reply. The logo and line work use the firmware’s pixel data. The regular text font and colors are approximations.*

Read live measurements with `90`, reconstruct the panel with `80`, read the working serial number with `94` and export a per-band table with `99`. The normal UART dispatcher exposes no general command to write a user preference by name or address. A client can still set a target value by reading the current menu selection, sending one key and checking the next screen.

> **Before connecting hardware**
>
> Start with the included captures. Do not scan the command space. Some single bytes can restore factory defaults, change identification data or erase records. An echoed key can have different effects on different screens. Keep a single owner of the serial port and disable competing automation during menu work.

## Reading guide

| Goal | Sections |
|---|---|
| Try it without hardware | [Offline examples](#offline-examples) |
| Implement a client | [Serial link](#serial-link) · [Frame parsing](#frame-parsing) · [Command map](#command-map) |
| Decode measurements | [Status](#status) · [Diagnostic codes](#diagnostic-codes) |
| Reproduce the panel | [LCD record](#lcd-record) · [Character generator](#character-generator) · [Meters](#meters) |
| Read identity and tables | [Short replies](#short-replies) · [Power table](#power-table) · [Keys and version](#keys-and-version) |
| Control preferences | [User settings](#user-settings) · [Worked example](#worked-example) · [Service actions](#service-actions) |
| Integrate and verify | [SPE-dash integration](#spe-dash-integration) · [Reproduction](#reproduction) · [Sources and limits](#sources-and-limits) |

## Scope and evidence

This guide describes the UART application in one SPE update. It contains 1.3K and 1.5K code paths. The original 1K-FA uses a different protocol. Do not assume compatibility with other firmware, the 2K-FA, Taurus models or the update loader. The code is little-endian MIPS32 consistent with PIC32. The precise MCU and USB bridge remain unidentified.

| Evidence | What it establishes |
|---|---|
| Capture | SPE-dash includes standby and OTHER SETTINGS replies from a 1.3K-FA. Both pass the LCD checksum. The capture firmware was not independently established. |
| Disassembly | Branches, constants, data layout and string references. Each five-digit program offset is hexadecimal relative to `0x9D000000`. |
| Emulation | Original routines run with synthetic RAM and stubbed peripherals. Tests check output bytes, state transitions and intended writes. |
| Host convention | Serial settings, timing, button labels and most diagnostic names come from SPE-dash. |
| Inference | Physical pin labels, calibration units and persistence after a real restart need hardware confirmation. |

**Notation.** Command codes, masks, storage addresses and program offsets are hexadecimal. Sizes, counts, row numbers and frame positions are decimal. Position zero is the first byte of the complete frame. Table ranges include both endpoints. Code slices exclude the upper endpoint. RX and TX mean radio receive and transmit. ATU means automatic antenna tuner.

## Offline examples

Clone or download the repository and open [LCD-workbench.html](LCD-workbench.html) locally with [spe-lcd.js](spe-lcd.js) beside it. GitHub displays the HTML source in its file viewer. Select **Other settings** to see the cursor and check mark independently. Select **Meters** to change the level and held peak. Paste an isolated LCD reply to inspect a new screen. The workbench never opens a serial port.

Run the commands below from `docs/expert-13k/` with Python 3.9 or newer and Node.js 18 or newer. See [the decoder](spe_decode.py), [sample replies](examples/) and [renderer checks](check.cjs). No third-party dependency is needed to inspect captures.

```sh
python spe_decode.py --command 80 --file examples/lcd-standby.bin
python spe_decode.py --command 90 --file examples/status.bin
python spe_decode.py --command 94 --file examples/serial.bin
python spe_decode.py --command 99 --file examples/power-table.txt
python spe_decode.py --command 81 --hex "AA AA AA 02 FD 02 05 07"
python -B check_examples.py
node check.cjs
```

Only `lcd-standby.bin` and `lcd-menu.bin` are host captures. All other files in `examples/` are emulated. Menu flags were initialized synthetically. The SO, RS and CB examples exercise suffixes against a test pattern. The zero measurements in the table are deliberate test inputs.

## Serial link

SPE-dash opens the newer FA virtual serial port at **115200 baud, 8 data bits, no parity, 1 stop bit and no flow control**. It lowers both DTR and RTS on connection. A held control line can prevent shutdown and produce warning R.

| Operation | Host default | Implementation note |
|---|---|---|
| STATUS in transmit / operate receive / standby | 150 / 300 / 1000 ms | Wait for the previous transaction to finish |
| Offline retry | 2000 ms | Never retry state-changing keys on this timer |
| STATUS or key echo timeout | 150 ms | Allow for scheduling and USB latency |
| LCD watch | 300 ms | Poll for a fresh snapshot after a key |

These are host defaults. At 115200 8N1 the 371-byte reply alone takes about 32.2 ms on the wire. A test export of 806 bytes takes about 70 ms before processing delays. Give the export a separate bounded timeout.

**Power on.** SPE-dash uses line control on a supported USB connection. With the amplifier offline it asserts DTR and clears RTS, immediately reverses both, restores DTR high and RTS low after one second, then releases both at three seconds from the start. Replies may resume another one to three seconds later. This is host-reported behavior. No power-on command was found in the application. The shutdown key is `0A`.

## Frame parsing

```text
Host request     55 55 55  N   DATA[N]  SUM8
Key echo         AA AA AA  01  key key
Example STATUS   55 55 55  01  90 90
Example LCD      55 55 55  01  80 80
```

Send 55 55 55 N DATA... SUM8 where SUM8 is the low byte of the sum of DATA alone. For one byte use 55 55 55 01 cc cc. The receiver at 02740–028A4 accepts one or more sync bytes, masks the count to four bits, collects data and compares the sum. A timing test uses 500 firmware ticks referenced to sync. Use the conventional three sync bytes and send the request in one write. A bad sum is discarded. The analysis found no general NAK.

One-byte codes below 80 queue as `0x100 | code`. The key handler normally sends AA AA AA 01 cc cc before applying the action (17FCC–17FEC, 07ABC). State filtering at 08EB8 can suppress keys. ACK means receipt, even for an unrecognized or inapplicable key. The current screen also processes the key at 19A18. Codes 80 and above queue as `0x200 | code` and do not receive this generic echo. The only multi-byte opcode found is 94. Use exactly five data bytes for its address-bearing form.

### Stream handling

| Byte after AA AA AA | Expected reply | Complete size | Validation |
|---|---|---|---|
| 01 | Key echo | 6 | Both key bytes match the outstanding key |
| 02 | 81 or 94 | 8 or normally 9–10 | Choose by request, then validate the corresponding structure |
| 43 | STATUS | 73 plus 3-byte trailer | 16-bit sum, low byte first |
| 6A | LCD | 371, 376 or 378 | Length, complement, constant and 16-bit sum |
| No AA header | 99 table | Variable | ASCII header, columns and LF then S |

Accumulate bytes across reads. One read may contain a partial frame or several frames. Dispatch the text export before trying to find AA sync. Once a binary length is known, consume that record as a unit. A degree glyph inside LCD data can itself be AA. Keep an incomplete suffix prefix until it can be identified. When validation fails, retain a possible next sync prefix and resume scanning. Never turn a partial number or unverified screen into a device action. The decoders accept isolated records.

The transmitter at 029D0 declines a new send while busy. Serialize requests and wait for a state change after a key. An echo can precede the updated screen.

## Command map

| Code | Behavior in this image | Handler |
|---|---|---|
| 80 | Read one LCD snapshot, including optional antenna data | 18CA4 |
| 81 | Read three peripheral input bits, eight-byte reply | 18DA0 |
| 82 / 83 | Restore stored backlight brightness × 200 or set drive to zero. No key echo | 18DC4 / 18DE8 |
| 84–87 | **Persistent write.** Set CAL field to 0–3 at storage C4 and clear the working serial number in RAM | 18E00–18EC4 |
| 88 / 89 | Increment working serial number by 1000 / 100 | 18EC8 / 18EE4 |
| 90 | Read ASCII STATUS | 18F00 |
| 91 / 92 | Increment working serial number by 10 / 1 | 18F38 / 18F54 |
| 93 | **Persistent write.** Save working serial number at C5 and C6, low byte first | 18F6C |
| 94 | Read working serial number. Multi-byte form also updates four RAM bytes used on SYSTEM INFO | 18FA4 |
| 99 | Export per-band power table as plain ASCII | 18FDC |

No other high-bit cases were found in the normal dispatcher at 18984–18B38. STATUS reports band, antenna and power level. No dedicated setters for those three values or separate queries for temperature units or firmware version were found. The CAL label comes from 19F58 and the serial label from 19EBC. Storage is read at 09210–0927C. The working value is a 16-bit integer. A loaded value above 9999 is replaced with 9999, displayed as xxxx. Avoid changing these service fields.

## Status

Request **55 55 55 01 90 90**. The builder at 16FB4–17824 writes AA AA AA 43, then 67 ASCII bytes including leading and trailing commas, then the sum of those 67 bytes as a little-endian 16-bit value, then 2C 0D 0A. Normal length is 76, of which the first 73 suffice for verification. Preserve empty CSV fields and spaces.

The emulated STATUS example has these exact components. The last comma inside the payload participates in the checksum. The comma after the checksum does not.

```text
Header    AA AA AA 43
Payload   ,13K,S,R,A,1,00,0 ,0r,L,0000, 0.00, 0.00, 0.0, 0.0, 25,000,000,2,N,
Sum       D3 0C
Trailer   2C 0D 0A
```

| CSV index | Frame bytes | Meaning |
|---|---|---|
| 1 | 5–7 | Model, e.g. 13K or 15K |
| 2 | 9 | S standby, O operate |
| 3 | 11 | R receive, T transmit |
| 4 | 13 | Memory bank A or B |
| 5 | 15 | Input 1 or 2 |
| 6 | 17–18 | Two decimal digits identifying the band |
| 7 | 20–21 | TX antenna and ATU indicator. SPE-dash reads a as active, b as bypass and t as tunable. Preserve spaces. |
| 8 | 23–24 | RX antenna text, e.g. 0r |
| 9 | 26 | L, M or H power selection |
| 10 | 28–31 | Output power in watts |
| 11 | 33–37 | ATU SWR |
| 12 | 39–43 | Antenna SWR |
| 13 | 45–48 | Supply voltage in volts |
| 14 | 50–53 | PA current in amperes |
| 15 | 55–57 | Upper temperature, including padding |
| 16 / 17 | 59–61 / 63–65 | Lower and combiner temperatures, placeholders here |
| 18 / 19 | 67 / 69 | Warning and alarm |

The boundary commas produce empty fields 0 and 20. Preserve placeholders such as `--.--` as unavailable values. Band codes 00 through 11, in order, correspond to 160, 80, 60, 40, 30, 20, 17, 15, 12, 10, 6 and 4 metres.

**Temperature clue.** In this build bytes 55–57 are three characters. With configuration mask 08 set the firmware formats the Celsius byte with spaces. With it clear it formats `floor((18*C+325)/10)` with zeros. Replay at 25°C produced " 25" and "077". A leading space strongly suggests °C and a leading zero suggests °F. Three significant digits are ambiguous. Preserve a user override. The lower and combiner fields in this builder are placeholders. See 16FB4 and 1759C–17638.

Prefer the actual degree and unit cells on the standby display. STATUS carries no separate TUNE or unit bit.

**Short frames.** The caller uses a C string length routine at 01A38. A zero low checksum byte can therefore cut STATUS to 71 bytes. Treat this as incomplete and resynchronize on a fresh response. Do not accept it as checksum-verified.

## Diagnostic codes

The following descriptions use SPE-dash terminology, with the additional SO2R case established from this image. Log unknown characters verbatim with the raw packet.

| Warning | Meaning | Alarm | Meaning |
|---|---|---|---|
| M | Amplifier alarm | S | Excess SWR |
| A | No antenna selected | A | Amplifier protection |
| S | Antenna SWR | D | Excess input drive |
| B | Invalid band | H | Excess temperature |
| P | Power limit | C | Combiner fault |
| O | Overheating | N | No alarm |
| Y | ATU unavailable | | |
| W | Tuning without input power | | |
| K | Tuner bypassed | | |
| R | Remote holding the power line | | |
| T | Combiner overheating | | |
| C | Combiner fault | | |
| 2 | SO2R antenna selection conflict | | |
| N | No warning | | |

**Warning addition.** ASCII 2 (0x32) means SO2R antenna selection error. The code at 131DC sets the flag and references text at 1FF0C. The serializer at 176F4–1770C emits 2. Priority from first tested to default is M A S B P O Y W K R T C 2 N. Alarm priority is S A D H C N. A higher-priority flag can hide another condition.

## LCD record

Request **55 55 55 01 80 80**. The 371-byte base record is built at 054D0. The apparent count 6A is the low byte of a two-byte length.

| Frame bytes | Meaning |
|---|---|
| 0–2 | AA AA AA |
| 3–4 | 6A 01 = 362 little-endian |
| 5–6 | 95 FE, the one's complement of the length |
| 7 | 01, constant in this builder |
| 8 | Active-low flag byte |
| 9–328 | 8 rows × 40 columns, row-major |
| 329–368 | 40 attribute bytes, one per column. Bit r belongs to row r |
| 369–370 | Little-endian sum of bytes 7 through 368 inclusive, modulo 65536 |

| Mask at byte 8 | Meaning when clear | Evidence |
|---|---|---|
| 08 | TX | 069BC and STATUS 1709C share the TX variable |
| 10 | OPERATE | 06B38 and STATUS 1706C share the operate variable |
| 20 | SET/setup indication | 06BB4, setup entry 0E45C, SPE-dash captures |
| 40 | TUNE indication | 06A38 and key handler 18450 |
| 80 | Warning indication | 06AB4 and SYSTEM WARNING entry 105D0 |
| 07 | Low three bits masked out | 04D88 |

These mirror panel outputs. Some service screens override multiple bits at once, for example 140D0. Avoid treating them as universal screen identifiers. F8 is the ordinary idle pattern, E8 is operate, D8 is setup.

**Optional suffix.** The builder at 07DF8 appends SO=xy, RS=xy or CB=xy, with two ASCII antenna digits derived from low three bits. RS and CB produce 376 bytes total. SO sends 378 bytes even though the routine only sets five suffix bytes. Treat the final two bytes as opaque. The checksum excludes all suffix bytes. Buffer partial reads. If the next bytes after the base are AA AA AA, preserve them for the next packet.

## Character generator

Offsets below are zero-based. Program addresses are hex relative to 9D000000. In the main application, startup 17DF0 loads the 16-bit length at 203A6 and calls 04D98 with the table at 203A8. The upload starts at display RAM 1C00. All 824 bytes are included in the module, comprising 103 glyphs at codes 80–E6 inclusive. The ordinary characters live in the LCD controller's internal ROM. This firmware does not provide those bitmaps. The supplied printable ASCII font is a hand-defined approximation. For a controller ROM dump, replace the low half of a copy of SPELCD.font and pass it to draw as glyphs. Unmapped characters are boxed by default.

The LCD initialization at 04FC8 uses a command set consistent with the [Toshiba T6963C attribute mode](https://www.futurlec.com/Datasheet/LED/T6963C.pdf#page=20). The exact controller marking was not checked. The firmware sets mode 84, text/attribute width 40, offset 03 and display mode 9C. A hardware attribute of 05 means reverse video. The serial image compresses this to one bit per cell. Graphics come from the glyphs themselves.

* Bytes 9–328 hold 40 × 8 character codes. For cell column c and row r use frame[9+40*r+c].
* Bytes 329–368 encode highlights. Use (frame[329+c] >> r) & 1. The selected menu text can be recovered by grouping horizontal runs. Never use a checkbox alone to infer cursor position.
* For scanline y=0..7 and dot x=0..5 use ((font[8*code+y] >> (5-x)) & 1) XOR highlight. Pixel coordinates are (6*c+x,8*r+y).
* The 16-bit little-endian checksum at 369 is sum(frame[7..369]) modulo 65536 with exclusive end. Bytes 3–6 are 6A 01 95 FE. The base frame is 371 bytes.
* See 04E78, 0519C, 05578, 054D0 and 1A72C for positioning, glyph write, attributes, serialization and cursor drawing.

| Hex | Use |
|---|---|
| 80 | Micro symbol |
| 81–8C | Meter ends, tick marks, half and full segments |
| 8D–91 | Table rules and dividers |
| 99–9E | Directional symbols |
| 9F–A6 | Frame borders and corners |
| AA | Degree mark |
| AD / AE | Meter overrange marker / check mark |
| B0–DF | SPE logo tiles, including blank and border tiles |
| E0–E6 | Small digits and N |

**Read the temperature unit without opening SET.** In the captured standby layout row 6 contains TEMP, row 7 columns 38–39 contain AA 23 for °C. AA 26 represents °F. These are full-frame offsets 327 and 328. The module returns screen.unit as C, F or null. Cache only a positive reading for the current device. The Fahrenheit mapping follows the character encoding. Only the Celsius standby capture was available.

![Captured OTHER SETTINGS with BNK A in reverse video](figures/MENU.png)

*The check mark records the active choice. Reverse video records the cursor. Moving the cursor to BNK B does not by itself change the check mark.*

Glyph AE has eight scanlines `00 00 01 12 14 18 10 00`. Bit 5 is the leftmost dot. In the standby capture the LCD sum is 923A hex, transmitted as 3A 92. The menu capture ends in AC 29.

```python
def cell_scanline(frame, font, row, col, y):
    code = frame[9 + 40 * row + col]
    mask = font[8 * code + y] & 0x3f
    if frame[329 + col] & (1 << row):
        mask ^= 0x3f
    return [(mask >> (5 - x)) & 1 for x in range(6)]
```

## Meters

The packet already contains rendered glyphs. Draw those bytes directly for faithful display. No interpolation or new telemetry requests are needed. SPELCD.meter(level, peak, over) is a separate generator for synthetic meters. The emulated test page labels are illustrative.

The generic caller at 058AC clamps working and held values to the current full scale. It divides the scale by 40 with integer truncation. The builder at 1A7EC divides each value by that integer. Consequently a reconstruction from reported watts alone may differ from the screen, particularly at scale boundaries. The 21 cells contain 40 half steps, with an end cap at either side and ticks every five cells. The marker is a retained peak, not a second live channel.

| Template start | Function |
|---|---|
| 1F23C | Empty |
| 1F224 | Full |
| 1F20C | Left half |
| 1F1F4 | Right half |

Begin with the empty template and fill all cells before floor(level/2). Replace that cell with the full template for odd level or the left-half template for even level. For a higher peak, use the left half for an even peak or the right half for an odd peak more than one step beyond level. The end-cap templates handle the limits. The overrange indicator replaces cell 20 with AD. Displayed patterns are not always invertible, e.g. level 39 and 40 can look identical. A separate numeric display should continue to use STATUS.

![Meter segments with a separated held peak and test labels](figures/Meters.png)

*Firmware-generated examples with synthetic inputs and labels added by the workbench. The last row is adjustable in the browser.*

## Short replies

### 81 • short input report

Request **55 55 55 01 81 81**. Reply **AA AA AA 02 FD 02 v s**. The normal path reads device selector 1, register 13 hex, shifts right five bits and sends v in 0–7 with s = 2 + v. Example for input A0 is AA AA AA 02 FD 02 05 07. The precise external pin meanings remain unknown. A busy guard can reuse the previous buffer. See 16F2C–16FB0. The handler shows no RCU disable action.

### 94 • working serial number and optional IP display

Use **55 55 55 01 94 94** to read without changing the displayed address. The reply from 07B10 is AA AA AA 02 HI LO SUMLO [SUMHI] 0D 0A. Number = 256*HI + LO. The sum is HI + LO with its high byte included only on carry. For 1234 the reply is AA AA AA 02 04 D2 D6 0D 0A. For 5119 it is AA AA AA 02 13 FF 12 01 0D 0A. Match the outstanding request because 81 also has count 02.

The same C string length issue truncates this binary message. Replay gave only AA AA AA 02 for serial 255 and AA AA AA 02 01 FF for 511. A zero LO also ends it early. Do not infer a serial number from a partial frame.

For a displayed IP address A.B.C.D the five data bytes are 94 D C B A, with the standard sum over all five. The receiver copies four octets to RAM and the SYSTEM INFO renderer prints them in reverse order (02858–02894 and 1A110–1A1EC). It returns the same serial response. This is evidence for display data only. The analysis found no networking configuration write here.

## Power table

Request **55 55 55 01 99 99**. Suspend other polling, collect plain ASCII beginning with BAND, and read through LF followed by a single uppercase S. No AA header, CR, final newline after S or binary checksum. The builder at 17828–17D18 uses a 1000-byte buffer. The exact length varies. The synthetic 12-band test produced 806 bytes.

```
BAND,PWOUT-L,IPA-L,PWIN-L,MUL-L,PWOUT-M,IPA-M,PWIN-M,MUL-M,PWOUT-H,IPA-H,PWIN-H,MUL-H
```

These are per-band values for low, mid and high power. The names indicate output power, PA current, input power and multiplier. They appear to be calibration data. The exact physical units for all stored values are unverified. Rows can have a trailing comma. On 60m the PWOUT and IPA positions are empty for each level. Keep them empty. This is a table export, distinct from live telemetry.

## Keys and version

The key code is the single data byte. These labels follow SPE-dash. Context determines how the UI interprets them.

| Code | Key | Code | Key |
|---|---|---|---|
| 01 | INPUT | 0A | Switch off |
| 02 / 03 | Band down / up | 0B | Cycle power |
| 04 | Cycle antenna | 0C | DISPLAY |
| 05 / 06 | L minus / plus | 0D | OPERATE toggle |
| 07 / 08 | C minus / plus | 0E | CAT |
| 09 | TUNE | 0F / 10 | Left / right |
| 11 | SET | | |

**Read the version via the LCD.** From the ordinary idle home screen, while in standby and receiving, send 55 55 55 01 0E 0E once. Wait for the echo, then read 80 until the CAT SETTING REPORT is visible. Only from that screen send 0E once more and read 80 for SYSTEM INFO. Look at zero-based row 2, column 13 for the version. The next row contains the series string. The next CAT key from SYSTEM INFO returns home. Check each observed screen before moving on. Stop on any unexpected page. The replay test verifies the version field and the return to standby. Depending on the calibration flag, the title can instead say Calibration Invalidated. It changes the local display. SPE-dash normally blocks CAT, so the sequence describes the wire protocol.

Trace: home state 0 at 12038 uses the jump table at 1D350. CAT leads to 10300 and state 0F. Handler 11E58 dispatches CAT to 1123C and state 10. Renderer 1A064 loads the version at 206E0. Handler 11DB8 dispatches CAT back to 0DBC0. Repeated DISPLAY from home cycles a separate selector through four values. Where supported, the extra fields show serial number, HW and CAL (120DC and 19E88). This is another way to inspect the serial without using the binary 94 reply.

## User settings

**No arbitrary setting-address or key/value writer was found on this UART.** The receive parser at 02740–028A4 routes one-byte keys or high-bit commands. Its only multi-byte exception is 94, which updates the displayed IP octets and returns the serial number. The 84–93 service operations include identity writes. They do not offer a general user settings interface. Commands 82/83 restore or extinguish the backlight temporarily without choosing a new brightness.

You can implement explicit targets in SPE-dash using screen feedback. For example, “set Celsius” is a read, compare, conditional key, verify and save operation. Key codes below are hex. A key uses 55 55 55 01 kk kk. Request the screen with 55 55 55 01 80 80. Only run in confirmed standby and receive, with the intended input shown. Suspend conflicting clients, automatic OPERATE recovery and ordinary key retries. An echo only confirms receipt. Require a fresh screen after each key. Never automatically repeat a toggle if the next screen is delayed.

For a multi-page restore, follow the [cross-model restore order](../amp-protocol.md#cat-and-set-restore-order). Saving TUN ANT or RX ANT can rewrite both assignment tables. See the [EEPROM dependency study](../eeprom-study/README.md) for the tested firmware and exceptions.

### Navigation and persistence

1. From confirmed normal standby, use SET (11). Require SETUP OPTIONS vs. INPUT 1 or 2. In the emulated build CONFIG begins selected. Right (10) advances, left (0F) goes back, both wrap. SET acts on the highlighted item. The bottom help line reflects that item.
2. The order is CONFIG, ANTENNA, CAT, MANUAL TUNE, DISPLAY, BEEP, START, TEMP/FANS, ALARMS LOG, TUN ANT, RX ANT, EXIT. Use the highlight to verify position instead of transmitting a precomputed burst.
3. Select the required item as described below. On this version main-menu EXIT calls the grouped save routine. TEMP/FANS and CONFIG have their own SAVE selections. Wait for the storing message to clear and read the setting again. Reopening a page verifies the working value. Only a later restart can independently confirm retention.
4. DISPLAY (0C) can return home without the grouped save, but it is **not a rollback**. The emulator retained changed BEEP and temperature bits in RAM after 0C. A later save could persist them.

| Target | How to inspect and change it | Save behavior |
|---|---|---|
| Keyboard beep | Setup row 2, column 23. SET on BEEP toggles Off/On | Main EXIT → SET |
| Startup mode | Setup row 3, column 23. SET on START toggles Oprt/Stby. This chooses future startup behavior | Main EXIT → SET |
| Temperature | SET on TEMP/FANS. Row 2, column 23 reads FAHRENHEIT or CELSIUS. SET on TEMPERATURE SCALE toggles it | Select SAVE → SET |
| Fan policy | Same page, row 3, column 23. SET on FAN MANAGEMENT toggles CONTEST/NORMAL | Select SAVE → SET |
| Antenna/ATU memory bank | SET on CONFIG. OTHER SETTINGS uses AE at column 3 of row 2 for A or 3 for B. SET on BNK A or BNK B assigns that bank explicitly. Verify the check mark | Select SAVE → SET |

The bank change selects a different antenna/ATU memory set. Verify its assignments before use. In this firmware configuration byte 01 has masks 02 for beep On, 04 for startup Stby, 08 for Celsius and 20 for Normal fans. Bank A/B is stored as 0/1 at 2C. These are internal storage addresses, not serial commands. The group writer at 0E654 issued 16 writes in the simulated save. A temperature-only change can also commit unrelated pending edits.

**Display adjustments require special care.** Only within DISPLAY SETTINGS, 05/06 decrease/increase backlight through 0–16, and 07/08 decrease/increase contrast through 84–132 decimal. They call a write routine for working locations 7FFF and 8000. SET quits this page. The page-specific 0D branch stores contrast and brightness at 8001 and 8002. Elsewhere 0D can put the amplifier into OPERATE. Do not automate this branch from an assumed screen. The module deliberately offers no 0D suggestion. The page's INPUT legend mentions defaults, but the traced handler calls the reload routine. This behavior remains unverified on hardware.

## Worked example

**Change Fahrenheit to Celsius while retaining the fan policy.** These are observed state transitions. Do not send them as a timed macro.

![Temperature submenu in a simulated Fahrenheit configuration](figures/Temperature.png)

| Observed screen | Decision | Verify on the next 80 reply |
|---|---|---|
| Home, standby, receiving | Press SET once | Correct input and SETUP OPTIONS |
| Setup | Move by one item with 10 or 0F | Check the highlight after each key until it reaches TEMP/FANS |
| TEMP/FANS highlighted | SET | TEMPERATURE AND FANS heading and both values |
| TEMPERATURE SCALE highlighted | If Fahrenheit, SET once. If Celsius, leave it alone | CELSIUS displayed, fan policy unchanged |
| Change verified | Move to SAVE one step at a time | Only SAVE highlighted |
| SAVE selected | Confirm with SET if the grouped write is intended | STORING DATA or return to home, followed by fresh readback |

If nothing changed, avoid an unnecessary write. If a key times out or another client moves the cursor, stop, read the screen again and reconcile before proceeding. Keep the original values in the host log.

### Helper example

```js
const s = SPELCD.decode(reply);
const state = SPELCD.settings(s);
const next = SPELCD.suggest(s, 'temperature', 'CELSIUS');
// Only after the operator has navigated to TEMP/FANS.
// next.action is stop, move, toggle, select or matched.
```

The helper recognizes only a small set of screens and expects the ordinary D8 setup flag pattern. Targets are beep Off/On, startup Oprt/Stby, temperature FAHRENHEIT/CELSIUS, fan CONTEST/NORMAL and bank A/B. For bank changes it expects one of the two bank labels selected. It does not send commands, enter menus, save or establish that the radio is safe to operate. Treat a stop, unverified input, stale frame, unexpected focus, warning, TX or lost connection as a reason to stop issuing keys. A matched value does not establish that it was saved.

## Service actions

Treat these as implementation details. Some may be internal long-press events shared with the remote queue. Their presence does not guarantee they work in all states. Do not probe them blindly.

| Code | Observed effect | Offset |
|---|---|---|
| 12 | In the alarm-log view, zeros counters and invokes the nonvolatile log writer. Potential log clear | 11A64, 0EC58 |
| 13 | Reloads stored contrast and backlight drive | 18650, 08F18 |
| 15 | Context-dependent mode flag on home and manual-adjustment pages, also special service-screen transitions | 12068, 15378, 13D2C, 140A0 |
| 16 | Queues a pattern when UI state is 10 hex. Likely audible feedback, exact meaning unconfirmed | 18660, 04300 |
| 17 | Sets the alarm-log count variable to ten in state 12 hex | 11A80 |
| 18 | Sets a home-screen flag used by optional log views. In manual tuning it is C minus 50 | 12088, 15414 |
| 19 | Manual tuning C plus 50 | 15444 |
| 1A / 1B | Manual tuning C minus / plus 10 | 15424, 15454 |
| 1C / 1D | Manual tuning L minus / plus 10 | 15480, 154B0 |
| 1E / 1F | Manual tuning L minus / plus 5 | 15490, 154C0 |
| 20 | **Factory reset** on the home screen. Multiple persistent writes | 18680 |
| 22 | **Erase alarm log or operating time**, depending on screen 12 or 1C hex | 184E0, 185F8 |
| 64 | **Enter firmware update UI**, with PK2 or PK3 prompt depending on model | 1895C, 0D8E0, 0D96C |

Manual steps are internal counts, not physical units. The mapping is from the state 0A table at 1D4C0 and shares the C and L setters with 07/08 and 05/06. No general-purpose direct tuner setter was identified. Screen-specific actions may remain undiscovered.

## SPE-dash integration

The [Rust protocol parser](https://github.com/danweecc/SPE-dash/blob/a97f8fcaaf203133d3bb7034906fe2af090d6a94/core/src/protocol.rs) currently reduces an LCD reply to two flags and readable text. This loses every custom character and most cell positions. Preserve the original bytes at the 0x6A match arm, before the buffer is drained. One Rust option is to add a Vec<u8> field to Frame::Lcd and populate it with self.buf[..LCD_FRAME_LEN].to_vec(). Update the match arms and fixtures that construct that variant. Keep the existing flags for compatibility. Forward the byte array to the client. For a web client it can also be sent as hex. The renderer accepts either 371 bytes or the existing 367-byte p slice. If including special antenna suffixes, pass the whole 376- or 378-byte frame.

```html
<canvas id="amp" style="width:100%;image-rendering:pixelated"></canvas>
<script src="spe-lcd.js"></script>
<script>
function showAmp(reply) {
  const screen = SPELCD.decode(reply);
  SPELCD.draw(document.getElementById('amp'), screen, {scale:4});
  return {unit:screen.unit, page:SPELCD.settings(screen), rows:screen.rows};
}
</script>
```

A native Rust UI can use the same pixel loop as pixels(). Upload 240×64 texels and use nearest-neighbor scaling. The JS font is 2048 bytes indexed with 8*code+y. To export it from Node for include_bytes! use the following command.

```sh
node -e "require('fs').writeFileSync('spe-font.bin',require('./spe-lcd.js').font)"
```

Keep a last-good image if decode throws, show it as stale and inhibit setting changes. The renderer expects one isolated response and validates its core header and checksum. There is no transport or polling code in the module. The existing synthetic zero-header Rust tests need proper length, complement, version and checksum bytes if you adopt strict validation in Rust. Do not assume old hardware or other models share this layout.

The [binary font](spe-font.bin) is included here. A Rust renderer can use `const FONT: &[u8; 2048] = include_bytes!("spe-font.bin");`. The JS API also exposes pixels(), which produces 15,360 one-byte foreground values in row-major order.

## Reproduction

Run [the protocol replay](replay.py) and [UI replay](replay_ui.py) from this directory with your own copy of the exact update. The original firmware is not included. The offline decoder needs only Python 3.9+ and accepts one isolated reply, either a raw file or hex. It does not open a port. The replay tool additionally needs Unicorn, tested with 2.1.4.

```powershell
python spe_decode.py --command 81 --hex "AA AA AA 02 FD 02 05 07"
python spe_decode.py --command 80 --file examples/lcd-standby.bin
python spe_decode.py --command 99 --file examples/power-table.txt
python -m pip install unicorn==2.1.4
python -B replay.py "path/to/09_11_21_B_V3.pk2"
python -B replay_ui.py "path/to/09_11_21_B_V3.pk2"
```

The update starts with .PK1 and contains 41 records. Each has a two-byte big-endian page number, 4096 data bytes and a three-byte little-endian additive sum. The first seven pages are 40–46 hex. The application pages are 00–21 hex. The replay tool verifies the file hash and all page sums, maps the application and starts at the dequeued event branch. It stops at UART send entry and decodes the exact length passed to that routine. Only the peripheral read for 81 is stubbed. It does not exercise the USB bridge, interrupt timing, actual nonvolatile storage or a physical display.

SHA-256 of the supplied package

```
d346c94d86a638c0a2a7ed7906d24931a2d2ed5593f7e4e9f8464b3ba630719c
```

The separate UI test stubs the LCD bus, storage writes, delays, LED and PWM output routines in emulator memory. It records the arguments of storage calls and checks the version, BEEP, START, temperature, fan, bank and display save paths plus the custom glyph region. It compares the firmware meter digest to the expectation used by Node. These tests do not modify the input file or send serial commands.

| Code offset | Function |
|---|---|
| 01818 / 08EB8 | Enqueue and filter events |
| 02740 / 029D0 | UART request parser and transmit start |
| 04D98 / 04FC8 | Custom glyph upload and controller initialization |
| 054D0 / 07DF8 | Base LCD record and antenna extension |
| 07ABC / 07B10 | Echo and working serial reply |
| 16F2C / 16FB4 / 17828 | Input bits, STATUS and table export |
| 17FCC / 18984 / 19A18 | Key dispatcher, high-bit dispatcher and UI routing |
| 1A534 / 1A7EC | Menu selection and meter builder |

## Sources and limits

The 103 custom glyphs in the [font file](spe-font.bin) and renderer are data from the SPE firmware. The two captured screens come from SPE-dash. The remaining fixtures are synthetic. No firmware update package is distributed here.

The standby and OTHER SETTINGS samples are from the [SPE-dash test fixtures](https://github.com/danweecc/SPE-dash/blob/a97f8fcaaf203133d3bb7034906fe2af090d6a94/core/src/protocol.rs). Their complete frames pass the sum test. The other examples were built by executing the firmware's MIPS display routines with synthetic state and stubbed peripheral access. The JavaScript meter generator matched all 861 integer pairs 0 ≤ level ≤ peak ≤ 40 from the firmware routine. check.cjs verifies the aggregate digest of these vectors, a separate overrange example and selected parser cases.

Key paths were exercised from 17FCC through the per-screen handler, with storage writes intercepted. Main menu 15C18, bank 14830, temperature/fans 14C28, display 151DC, common navigation 1A534. No live amplifier, EEPROM, RF output or physical panel was used. The example colors and built-in font are approximate. Timing, controller ROM variants, other firmware versions and untested menu pages remain open.

- [SPE-dash protocol notes](../amp-protocol.md) document host behavior, names and earlier observations.
- [SPE-dash parser and captures](https://github.com/danweecc/SPE-dash/blob/a97f8fcaaf203133d3bb7034906fe2af090d6a94/core/src/protocol.rs) supply the two real frames.
- [Toshiba T6963C datasheet, attribute function](https://www.futurlec.com/Datasheet/LED/T6963C.pdf#page=20) describes the compatible reverse-video operation.

For a useful field report, record model, firmware identification, starting screen, radio state, time-stamped request and reply bytes, and observed action. Redact serial numbers and IP addresses before sharing. Particularly useful evidence would identify the input bits in 81, clarify table units or document panel variations on another firmware release.
