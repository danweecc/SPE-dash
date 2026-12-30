# Amplifier serial protocol and firmware reference

For the signals behind the serial LCD response, see the standalone Startup Lab studies of the [LCD bus and status reads](https://github.com/danweecc/SPE-Startup-Lab/blob/main/hardware/LCD.md) and [active-low indicators, keyboard and buzzer](https://github.com/danweecc/SPE-Startup-Lab/blob/main/hardware/PANEL.md). The TX bit reports the processor request. The analogue circuit can affect the physical indicator.

This page documents how SPE-dash talks to the amplifier. The
[Expert 1.3K-FA firmware reference](expert-13k/README.md) describes additional behavior
found in `09_11_21_B_V3`. It includes [example replies](expert-13k/examples/),
[a Python decoder](expert-13k/spe_decode.py), [an LCD renderer](expert-13k/spe-lcd.js)
and [offline tests](expert-13k/README.md#offline-examples). These tools run separately
from the dashboards.

The [SWR and ATU study](swr-atu/README.md) compares 25 firmware profiles.
For TUNE and the L/C keys, see [automatic tuning and termination](swr-atu/ATU-report.md)
and [manual adjustments, SAVE and bypass](swr-atu/Manual-and-bypass.md).
See [ATU hysteresis and EEPROM destinations](swr-atu/hold/README.md) before inferring a saved record from CAT frequency.

> **Avoid command sweeps.** A single byte can erase logs, reset settings or change
> service data. Model and screen context matter. In particular the original 1K-FA
> uses a different protocol.

Sources in the code:

| File | What it covers |
| --- | --- |
| `core/src/protocol.rs` | 1.3K-FA, 1.5K-FA (and Taurus), 2K-FA: frames, key codes, STATUS and LCD parsing |
| `core/src/proto1k.rs` | The original 1K-FA: its older binary protocol |
| `core/src/amp.rs` | The request loop: polling, retries, keys, power on, TUNE LED watch, OPERATE failsafe |
| `core/src/config.rs` | Timings and other settings (`config.json` / `local.json`) |

SPE's own references: *SPE Expert Application Programmer's Guide* Rev 1.1 (15.10.2015) for the
newer models, and *EXPERT 1K-FA Communication Protocol Specifications* for the 1K-FA:
Rev 1.0 (first series) and Rev 2.0 (second series, firmware 07_07_07_M and later).

## Contents

- [Expert 1.3K-FA firmware findings](#expert-13k-fa-firmware-findings)
- [CAT and SET restore order](#cat-and-set-restore-order) · [Model differences](#differences-by-model-and-firmware) · [Study data](eeprom-study/README.md)
- [Link settings](#link-settings)
- [Framing](#framing)
- [Commands we send (1.3K / 1.5K / 2K-FA)](#commands-we-send-13k--15k--2k-fa)
- [Replies we read (1.3K / 1.5K / 2K-FA)](#replies-we-read-13k--15k--2k-fa)
- [The 1K-FA protocol](#the-1k-fa-protocol)
- [Power ON (control lines, no command)](#power-on-control-lines-no-command)
- [The request loop and timing](#the-request-loop-and-timing)
- [How each function is handled](#how-each-function-is-handled)
- [Gaps and open questions](#gaps-and-open-questions)

## Expert 1.3K-FA firmware findings

The table summarizes the normal UART application in one firmware image. The
[restore study](#cat-and-set-restore-order) covers multiple profiles. The wire
protocol sections describe what the SPE-dash client currently sends and consumes. Disassembly
and emulation establish the packet formats. Two [recorded LCD frames](expert-13k/examples/)
also verify the display checksum and layout. Menu writes still need hardware confirmation.

| Request | Firmware behavior | Details |
| --- | --- | --- |
| `80` | One LCD snapshot, occasionally followed by antenna data | [Display layout](expert-13k/README.md#lcd-record) |
| `81` | Eight-byte input report, despite the client name RCU_OFF | [Short replies](expert-13k/README.md#short-replies) |
| `82` / `83` | Restore the configured backlight or switch it off without a key echo | [Command map](expert-13k/README.md#command-map) |
| `90` | STATUS with a 16-bit sum and trailer | [Field offsets](expert-13k/README.md#status) |
| `94` | One-byte form reads the working serial number. Some numbers yield truncated replies | [Serial number](expert-13k/README.md#short-replies) |
| `99` | Per-band power table as plain CSV, ending in LF then S, without an AA header | [Export format](expert-13k/README.md#power-table) |

The firmware exposes no general user-setting writer on this link. For a specific
preference, read the current value and cursor, send one key, then check the next screen.
See [user settings](expert-13k/README.md#user-settings) and the
[temperature example](expert-13k/README.md#worked-example). A key echo only confirms
receipt. Saving can commit several pending values together. The dashboards currently
block SET and CAT.

## CAT and SET restore order

**Set up both banks before saving TUN ANT or RX ANT in either bank.** On the
expandable models, switching back to four ports hides assignments to ANT5 and
ANT6. Re-enabling six ports brought them back in 42/42 trials with no intervening
save. Saving TUN ANT or RX ANT in the *opposite* bank erased them in all 84
trials. Both pages rewrite both assignment tables, even on an unchanged SAVE.

These are [offline firmware observations and test results](eeprom-study/README.md)
from 11 Menu Lab profiles. They describe how menu actions interact. SPE-dash
does not implement this restore procedure. The EEPROM addresses in the study
are internal to the emulator and cannot be used as serial commands.

### Differences by model and firmware

| Tested profile | Assignment layout | Restore implications |
| --- | --- | --- |
| 1.3K-FA, July 2018 | Banks A/B, two slots per band, four ports | Skip CONFIG. RX-only uses Yes/No. This was the only profile where the test cursor reached 4 m. |
| 1.5K-FA, May 2021 | Banks A/B, two slots, four or six ports | RX-only uses Yes/No. Enabling a six-port mode reset the tested choice to No. |
| 1.3K-FA V3, 1.5K-FA V3 and 1.5K-FA Taurus | Banks A/B, two slots, four or six ports | RX choices include RTX, RX Also and RX Only. Enabling a six-port mode reset the tested RX Also choice to RTX. |
| 2K-FA, 2020 and 2026 | Separate INPUT 1/2 grids, three slots per band, six ports | TUN and RX policies are shared. RX-only Yes survived all nine mode round trips. COMBINER blocked access to INPUT 2 on all three profiles. |
| Original 1K-FA | Different protocol, behavioral simulation only | Interpret the eleven SETUP bytes by STATUS context and revision. [Context 03 reports both CAT inputs](../tools/menu-lab/SPE-1K-behavior.md#what-one-status-can-tell-you). No firmware-backed EEPROM results are available. |

Where CONFIG is present, treat REMOTE ANT SWITCH, SO2R MATRIX and COMBINER
as a single choice, including all off. Each of the 102 tested replacements
cleared the previous selection. On expandable profiles **any** of the three
enabled ANT5/6 and prevented entry to RX ANT even though its label remained.
Never toggle a mode just to inspect a hidden page.

### Recommended sequence

1. **Capture the starting state.** Confirm standby and receive. Suspend competing
   automation and key retries. Record firmware, input, bank, band, active antenna,
   both CAT reports and all accessible SET pages. Keep slot order, blanks and
   suffixes. Mark inaccessible values unknown. Reject incompatible targets before
   sending edits.
2. **Preserve access to INPUT 2.** On 2K-FA, defer a target COMBINER ON until the
   second input has been restored and verified. If it is already on, access may
   require a configuration change. Stop if that change is outside the restore
   plan. Read the input number in each page title before proceeding.
3. **Restore CONFIG across both banks.** Check port availability and RX access
   again after each change. Complete this phase in A and B before either bank's
   policy saves. On 2K-FA apply the shared mode subject to step 2.
4. **Restore CAT per input and global preferences.** Follow the actual interface,
   model, cable, CI-V and baud prompts. On six profiles the CI-V address committed
   before the baud choice. [Firmware generation matters](../tools/menu-lab/SPE-EEPROM.md#icom-and-the-21_09_22-change).
   Verify both inputs and recheck related preferences after grouped saves.
5. **Restore TUN ANT, then accessible RX ANT.** Set tunability and PORT first.
   Changing tunability to Yes and back erased local bypass in 50/50 probes.
   RX Only can change the active slot. Re-read both grids after policy saves.
6. **Restore ANTENNA grids.** Check the bank or input, then the help line's
   band and slot. Free conflicting ports within the editor, rebuild each ordered
   row, then apply eligible bypass flags. Verify the whole grid before saving once.
   Reopen both grids and compare untouched bands too.
7. **Finish selection and verify.** Restore observable active-slot preferences
   while accessible. Verify INPUT 2 before final 2K COMBINER ON. Restore compatible
   input, bank and band selections. Re-read affected pages and retry only reachable
   differences in dependency order. Stop on unexpected focus, external input,
   repeated state or lack of progress. Report hidden values separately from matches.

A key echo confirms receipt only. Require a fresh LCD frame after each key.
For example, after ANT selected slot 2 on 160 m, one right arrow reached **80 m
slot 1** on two-slot profiles and **160 m slot 3** on the 2K. See the
[editor examples](eeprom-study/README.md#how-to-interpret-the-antenna-editor).

**Read-only inspection has stricter requirements.** OFF saves pending changes.
DISPLAY can leave edits in RAM. Where SAVE is the only exit, restoring the
original value first can still issue writes. Skip such paths during a zero-write
inspection. See [page-specific DISPLAY results](../tools/menu-lab/SPE-menu-reference.md#what-one-display-event-does)
and [EEPROM comparisons](../tools/menu-lab/SPE-EEPROM.md).

## Link settings

| Model | Baud | Format | Protocol setting |
| --- | --- | --- | --- |
| 1.3K-FA, 1.5K-FA, 1.5K-FA Taurus, 2K-FA | 115200 (`baudRate`, default) | 8N1, no flow control | `ampProtocol: "fa"` |
| 1K-FA (original 1 kW) | 9600 (fixed in code) | 8N1, no flow control | `ampProtocol: "1k"` |

- `ampProtocol` is where the search for an amp starts, not a lock: `"fa"`, `"1k"`, or `"auto"` (not
  known yet, treated as `"fa"` until an amp answers). A settings file without the key counts as `"fa"`.
- While the amp is silent, a status request goes out on the saved protocol every half
  `pollMs.offline` (1 s). After every second one times out (150 ms), one goes out on the other
  protocol, then the speed changes back. So the saved protocol never waits for the other. A STATUS on the
  other one switches and saves it. Only a STATUS counts, because a newer amp ACKs `81`, the 1K-FA's
  status request.
- For 10 s after `power_on` it polls every 250 ms, on the saved protocol only.
- The speed is changed on the open port. Reopening it could pulse DTR, which turns a 1K-FA on.
- The port is opened with a 10 ms read timeout. Right after opening, **DTR and RTS are both
  lowered**, because a held line makes the amp refuse SWITCH OFF (warning `R`).
- If the port can't be opened, it is retried every 3 s.

## Framing

All multi-byte values below are hex.

**Host to amp** (both protocol families):

```
55 55 55  CNT  DATA[CNT]  CHK          CHK = sum(DATA) & 0xFF
```

For a one-byte command `cc` this is always `55 55 55 01 cc cc`.

**Amp to host:**

```
AA AA AA  CNT  DATA...  CHK...
```

The receiver (`Parser` in `protocol.rs`) scans for `AA AA AA` (if there are more than three
`AA` in a row it takes the last three), then dispatches on the CNT byte:

| CNT | Frame | Total length | Check |
| --- | --- | --- | --- |
| `01` | ACK: `AA AA AA 01 cc cc` (echoes the key code) | 6 | the two code bytes must match |
| `43` | STATUS (newer models), 67 bytes of ASCII CSV | 73, plus an optional `, CR LF` trailer | 16-bit sum of the 67 data bytes, sent **low byte then high byte** |
| `1E` | STATUS (1K-FA), 30 binary bytes | 35 | 8-bit sum of the 30 data bytes |
| `6A` | LCD screen (newer models) | 371 | not checked |
| other | unknown | | skipped; resync on the next `AA AA AA` |

A STATUS frame with a bad checksum is counted as a bad frame and the parser resyncs after its
sync bytes. Bad frames are logged as hex only with `"debug": true`.

## Commands we send (1.3K / 1.5K / 2K-FA)

Every command is one data byte: `55 55 55 01 cc cc`.

### Requests

| Code | Name | Sent when | Expected reply |
| --- | --- | --- | --- |
| `90` | STATUS | every poll (see [timing](#the-request-loop-and-timing)) | STATUS frame (CNT `43`) |
| `80` | RCU_ON | only while watching the TUNE LED or checking for an open menu | one LCD frame (CNT `6A`) per request |
| `81` | RCU_OFF | once on connect, **only** if `disableRcuOnConnect` is true (off by default, so KTerm can share the port) | none expected by SPE-dash. See the [1.3K-FA reply](expert-13k/README.md#short-replies) |

The amp sends one LCD frame per RCU_ON and then nothing more until the next RCU_ON (measured
2026-12-03), so the LCD is pulled, never streamed by us.

### Keys

Front-panel keys normally produce an ACK echoing the code. The two backlight
commands use a different handler on `09_11_21_B_V3` and do not produce that echo.

| Code | Key name (API) | Front panel | Sent by the dashboards? |
| --- | --- | --- | --- |
| `01` | `input` | INPUT (1 / 2) | yes |
| `02` | `band_down` | BAND − | yes |
| `03` | `band_up` | BAND + | yes |
| `04` | `antenna` | ANT (cycles) | yes |
| `05` | `l_minus` | L − (ATU) | yes (keys menu) |
| `06` | `l_plus` | L + | yes (keys menu) |
| `07` | `c_minus` | C − | yes (keys menu) |
| `08` | `c_plus` | C + | yes (keys menu) |
| `09` | `tune` | TUNE | yes |
| `0A` | `switch_off` | OFF | yes |
| `0B` | `power` | POWER level L / M / H (cycles) | yes |
| `0C` | `display` | DISPLAY | yes (keys menu); also pressed by the server's OPERATE failsafe |
| `0D` | `operate` | OPERATE (context-sensitive, see warning below) | yes |
| `0E` | `cat` | CAT | **refused by the server** (menus not supported) |
| `0F` | `left` | ◀ | yes (keys menu) |
| `10` | `right` | ▶ | yes (keys menu) |
| `11` | `set` | SET | **refused by the server** (menus not supported) |
| `82` | `backlight_on` | LCD backlight on | yes (keys menu) |
| `83` | `backlight_off` | LCD backlight off | yes (keys menu) |

> [!WARNING]
> **Check the LCD before sending OPERATE.** On the normal operating screen `0D` toggles OPERATE / STANDBY. On DISPLAY SETTINGS, one virtual USB command saved the current LCD levels as the new defaults on all 21 tested 1.3K, 1.5K and Taurus packages. A physical key requires a hold there. The four 2K packages ignored the command on that page. [Emulator evidence and EEPROM effects](../tools/startup-lab/LONG-PRESSES.md)

`power_on` is also accepted from clients, but it isn't a serial command: see
[Power ON](#power-on-control-lines-no-command).

Clients send keys as `POST /api/cmd/<name>` or over the WebSocket as `{"cmd":"<name>"}`.

## Replies we read (1.3K / 1.5K / 2K-FA)

### STATUS (CNT `43`)

67 ASCII bytes (read as Latin-1), comma separated, starting with a comma. A real 1.3K-FA reply
(STANDBY, RX, 40 m, 25 °C):

```
,13K,S,R,A,1,03,1a,0r,L,0000, 0.00, 0.00, 0.0, 0.0, 25,000,000,N,N,
```

The parser finds the model ID among the first four fields (in case a firmware shifts the layout
by one) and needs at least 20 fields. It rejects the frame unless the ID, S/O and R/T fields
are valid. Numbers are read like JavaScript's `parseFloat` (leading spaces and zeros are fine;
`--.--` reads as 0). The two SWR fields read ` inf ` from 31.00 up; we send that on as 99.99, and the
dashboards show ∞. In receive the amp sends ` 0.00`.
The 1.3K-FA firmware (31_07_18) raises warning `S` on its STANDBY screen when the ATU SWR is 1.70 or
more; the dashboards count it only from the user's own threshold up.
The dashboard threshold does not change the amplifier's protection logic.
See [warning cadence and STANDBY by firmware](swr-atu/SWR-report.md).

| # | Example | Meaning | JSON field(s) |
| --- | --- | --- | --- |
| 0 | (empty) | leading comma | |
| 1 | `13K` | Model ID: two digits and a capital letter. `13K`, `15K`, `15T` (1.5K-FA Taurus), `10T` (1K-FA Taurus), `20K`. An unknown ID is accepted and its meter scales guessed from the digits. | `model`, `profile` |
| 2 | `S` | `S` STANDBY / `O` OPERATE | `operate` |
| 3 | `R` | `R` receive / `T` transmit | `tx` |
| 4 | `A` | Memory bank (`A`, `B`, or `x`) | `bank` |
| 5 | `1` | Input (1 or 2) | `input` |
| 6 | `03` | Band code (table below) | `bandCode`, `band` |
| 7 | `1a` | TX antenna digit + ATU letter: `a` ATU on, `b` ATU bypassed, `t` tunable antenna | `txAntenna`, `atu`, `atuText` |
| 8 | `0r` | RX antenna (kept as text, not interpreted) | `rxAntenna` |
| 9 | `L` | Power level `L` / `M` / `H` | `level`, `levelText` |
| 10 | `0000` | Output power, W | `power` |
| 11 | ` 0.00` | SWR at the ATU | `swrAtu` |
| 12 | ` 0.00` | SWR at the antenna | `swrAnt` |
| 13 | ` 0.0` | PA supply voltage, V | `voltage` |
| 14 | ` 0.0` | PA current, A | `current` |
| 15 | ` 25` | Temperature, upper heatsink | `tempUpper` |
| 16 | `000` | Temperature, lower heatsink | `tempLower` |
| 17 | `000` | Temperature, combiner | `tempCombiner` |
| 18 | `N` | Warning letter (table below) | `warning`, `warningText` |
| 19 | `N` | Alarm letter (table below) | `alarm`, `alarmText` |

**Band codes:** `00` 160m, `01` 80m, `02` 60m, `03` 40m, `04` 30m, `05` 20m, `06` 17m,
`07` 15m, `08` 12m, `09` 10m, `10` 6m, `11` 4m. Any other code is shown as-is.

**Warnings:** `M` ALARM AMPLIFIER, `A` NO SELECTED ANTENNA, `S` SWR ANTENNA, `B` NO VALID BAND,
`P` POWER LIMIT EXCEEDED, `O` OVERHEATING, `Y` ATU NOT AVAILABLE, `W` TUNING WITH NO POWER,
`K` ATU BYPASSED, `R` POWER SWITCH HELD BY REMOTE, `T` COMBINER OVERHEATING, `C` COMBINER FAULT,
`N` none. Anything else is shown as `WARNING <letter>`.

**Alarms:** `S` SWR EXCEEDING LIMITS, `A` AMPLIFIER PROTECTION, `D` INPUT OVERDRIVING,
`H` EXCESS OVERHEATING, `C` COMBINER FAULT, `N` none. Anything else is shown as `ALARM <letter>`.

In `09_11_21_B_V3`, warning `2` means an SO2R antenna selection error.
See [diagnostic codes and priority](expert-13k/README.md#diagnostic-codes).

STATUS has **no TUNE flag and no temperature unit**. The TUNE LED comes from the LCD frame; the
unit is guessed (see [Temperature](#temperature)).

### ACK (CNT `01`)

`AA AA AA 01 cc cc`. It completes a pending key only if `cc` is the code that was sent.

### LCD frame (CNT `6A`)

SPE-dash consumes a 371-byte base frame starting with `AA AA AA 6A` and skips
checksum verification. On `09_11_21_B_V3`, these are the zero-based frame offsets.

| Bytes | Meaning |
| --- | --- |
| 3–6 | Length `6A 01` and complement `95 FE` |
| 7–8 | Constant `01` followed by active-low indicators |
| 9–328 | 40 columns × 8 rows. Add `0x20` to printable codes. Custom glyphs include the logo and meter segments |
| 329–368 | Reverse video. Column c uses byte 329 + c, with bit r selecting row r |
| 369–370 | Sum of bytes 7 through 368, modulo 65536, low byte first |

Optional `SO=`, `RS=` or `CB=` suffixes can extend the record to 378 or 376 bytes.
See the [glyph encoding](expert-13k/README.md#character-generator) and
[meter algorithm](expert-13k/README.md#meters). Open the
[LCD workbench](expert-13k/LCD-workbench.html) locally alongside `spe-lcd.js`.

![Decoded standby capture from the 1.3K-FA](expert-13k/figures/STANDBY.png)

We use only three things from it:

| Where | Meaning |
| --- | --- |
| payload byte 4 (frame byte 8), bit `40` **clear** | front-panel TUNE LED on (ATU armed or tuning). From vu2cpl/spe-remote, confirmed on a 1.3K-FA. |
| payload byte 4, bit `20` **clear** | a SET menu page is open. Captured on a 1.3K-FA (2026-12-15): menu pages `D8`, STANDBY screen `F8`, OPERATE screen `E8`. |
| the text | printable runs of 3+ characters, joined with ` / `, for the log only |

## The 1K-FA protocol

Same `55 55 55` / `AA AA AA` framing and the same 8-bit command checksum, but at **9600 baud**
and with these differences:

- **Polling:** we send `81` (RCU_OFF) as the status request. With the console update off,
  RCU_OFF does nothing else and returns a STATUS packet. `90` and `80` are never sent to a 1K-FA.
- **Keys are two bytes:** `55 55 55 02 10 kk CHK`, where `10` is KEY_ON and
  `CHK = (10 + kk) & 0xFF`. Example: OPERATE is `55 55 55 02 10 1C 2C`.
- **Answer to a key:** with the console update off, the 1K-FA answers a key with a STATUS
  packet instead of an ACK; we accept either. Its ACK is `AA AA AA 01 06 06` (NAK `15`,
  unknown command `FF`).
- **No LCD frames:** TUNE comes from a STATUS flag instead.
- **Fixed speed:** both SPE documents give 9600 8N1 for the PC link. The 1200 to 9600 choice in the
  CAT menu (display context `0C`) is the radio's CAT port.
- **No model ID** (we report it as `10K`), no memory bank, no backlight keys, and the power
  level is HALF / FULL instead of L / M / H.

### 1K-FA key codes

| Code | Key name | | Code | Key name |
| --- | --- | --- | --- | --- |
| `18` | `switch_off` | | `2B` | `antenna` |
| `1A` | `power` (MODE: HALF / FULL) | | `2C` | `cat` (refused; used by READ FIRMWARE) |
| `1B` | `display` | | `2D` | `left` |
| `1C` | `operate` | | `2E` | `right` |
| `28` | `input` | | `2F` | `set` (refused) |
| `29` | `band_down` | | `30` / `31` | `l_minus` / `l_plus` |
| `2A` | `band_up` | | `32` / `33` | `c_minus` / `c_plus` |
| | | | `34` | `tune` |

`backlight_on` / `backlight_off` return "not available on the 1K-FA".

### 1K-FA STATUS (CNT `1E`)

`AA AA AA 1E` + 30 data bytes + 1 checksum byte. Offsets below count from the first data byte
(the spec's byte numbers minus 4). Words are little-endian.

| Offset | Meaning | How we use it |
| --- | --- | --- |
| 0 | `80` first series; `A0` / `A1` second series (set to start in STANDBY / OPERATE) | frame check, protocol revision |
| 1 | flags: `80` PA protection (second series: temperature unit, 1 = °C, 0 = °F), `10` FULL, `08` alarm, `04` TX, `02` OPERATE, `01` TUNE | `alarm` (`A` / `X`), `level`, `tx`, `operate`, TUNE LED |
| 2 | display context (which screen is shown) | warnings (`0F`–`1C`), OPERATE failsafe (below) |
| 3–13 | SETUP_0 … SETUP_10 | 9–12: firmware release while the CAT report shows (below); the rest not used |
| 14 | high nibble: band index; low nibble: input − 1 | `band`, `input` |
| 15 | sub-band | not used |
| 16–17 | frequency, kHz | not used |
| 18 | low nibble: antenna 0–3 = ANT 1–4, 4 = none | `txAntenna` |
| 19–20 | STANDBY: SWR × 100 (0 = no signal, 9999 = infinite). OPERATE: PA gain × 10, dB | `swrAnt` / `swrAtu`, `gain` |
| 21 | temperature (one sensor) | `tempUpper` |
| 22–23 | output power × 10, W | `power` |
| 24–25 | reflected power × 10, W | SWR in OPERATE: computed from forward and reflected power |
| 26–27 | supply voltage × 10, V | `voltage` |
| 28–29 | current × 10, A | `current` |

Band index 0–9 maps to 160, 80, 40, 30, 20, 17, 15, 12, 10, 6 m (no 60 m or 4 m).

Display-context warnings, mapped to the newer models' letters so the dashboards treat them the
same: `0F`–`14` supply voltage out of range (`V`), `15`–`16` supply current too high (`I`),
`17` overheating (`O`), `18` input power too high (`D`), `19`–`1A` no valid band (`B`),
`1B` reverse power too high (`S`), `1C` alarm amplifier (`M`). On the second series `0F`, `10`, `19`
and `1A` are debug codes and are ignored, and a protection trip shows only as `1C`.

### 1K-FA firmware release

While the CAT report shows (display context `03`, both revisions), offsets 9–11 hold the release
date as packed decimal (day, month, year) and offset 12 its letter: `05 06 07 43` is `05_06_07_C`.
Other screens reuse these bytes, so they count only in context `03`. READ FIRMWARE:

1. The amp must be in STANDBY, receiving, and on its home screen (context `00`). If the report is
   already open, it is read and left open.
2. Press CAT (`2C`) **once** and ask for STATUS every 130 ms (SPE's limit is 8 requests a second),
   for up to 2 s, until context `03` brings a valid release. The STATUS that answers the key can
   still show the home screen.
3. Wait 1 s for the home screen. The series III manual says the report shows only while the front
   panel's CAT is held down, so it may close by itself. If context `03` stays, press CAT again, at
   most three times (Menu Lab's model steps from the report to the release page to home).
4. Any other context, OPERATE or TX stops it, and no more keys are sent.

`80` at offset 0 is the first series; `A0` / `A1` is the second or third. The byte layout is SPE's.
How a real amp treats a remote CAT key (held or stepped) isn't confirmed: simulation only.

## Power ON (control lines, no command)

Power-on uses serial control lines. The original [1K-FA uses DTR alone](1k-remote-power-on.md) for startup. A user [verified remote power-on and switch-off](1k-remote-power-on.md#hardware-confirmation) on a physical 1K-FA.
For the 1.3K-FA, 1.5K-FA, 1.5K-FA Taurus and 2K-FA, the server follows KTerm's
sequence and releases both lines at the end.

| Time | DTR | RTS |
| --- | --- | --- |
| 0 | on | off |
| 0 (immediately after) | off | on |
| +1 s | on | off |
| +3 s | off | off |

The amp starts answering about 1–3 s later. `power_on` is refused if the amp is already online
or the port isn't open.

### 1K-FA

The original 1K-FA uses **DTR on DE-9 pin 4** with RTS inactive. A three-wire cable
can pass STATUS while leaving POWER ON unavailable. The adapter and any serial
bridge must forward DTR changes. See the [1K-FA remote power-on guide](1k-remote-power-on.md)
for wiring, timing tables, program settings and remote verification.

SPE-dash chooses the pulse from the last valid 1K-FA STATUS. Byte 4 below is the
first data byte, counting from zero at the start of the frame.

| STATUS byte 4 | Generation | SPE-dash action |
| --- | --- | --- |
| `80` | Series I | Assert DTR for 200 ms, then release |
| `A0` or `A1` | Series II/III | Assert DTR and hold it |
| No previous reply | Unknown, using the 1K-FA protocol | Assert DTR and hold it. Release it if a Series I amp answers |

The two Windows programs use different startup sequences.

- **Expert Console** pulses DTR for 200 ms, releases it, waits another 2 s and sends
  RCU_ON (`80`). Holding DTR beyond 500 ms can prevent front-panel shutdown on Series I.
- **Expert Console 2** sends RCU_ON first. If STATUS is absent after the default
  500 ms response timeout, it asserts DTR for a default 6 s before retrying RCU_ON.
  SPE gives 3–4.5 s as the typical hardware startup time. The
  [Shutdown when exit/disconnect option](1k-remote-power-on.md#shutdown-when-exitdisconnect)
  defaults to checked and keeps DTR high after startup. Unchecked, it releases DTR
  after the delay. If the amplifier already answers ON, the checked option asserts
  DTR and the unchecked option leaves it unchanged. Toggling the option alone
  does not change DTR. A confirmed exit always clears DTR without sending OFF.

For Series II/III, SPE's Rev 2.0 guide makes DTR the power switch: raising it turns the amp on,
and about 500 ms without it turns the amp off. SPE-dash therefore keeps DTR asserted, as
Expert Console 2 does by default, and uses normal STATUS polling (`81`). It releases DTR:

- before SWITCH OFF sends the OFF key
- when the port is closed (another port, **Not connected**, or the program ends)
- when the amp has been silent for 30 s, or never answered POWER ON

While DTR is held, the front-panel OFF key doesn't work, and releasing DTR turns the amp off.
The port speed isn't changed during that time, because that can reset the line. An amp that
already answers is left alone: SPE-dash never asserts DTR for it, so it isn't turned off when
SPE-dash closes. The software sequences were checked by disassembly. Behavior on a real
1K-FA remains unverified.

### No answer

If the amp hasn't answered 9 s after `power_on`, the server sends the other type's sequence once and
listens for that type meanwhile. That covers an amp that was swapped, or never seen, while off.

## The request loop and timing

One thread owns the port. **Only one request is outstanding at a time**: a STATUS poll
(answered by STATUS) or a key (answered by its ACK). Queued keys go before STATUS polls. RCU_ON
for the LCD is written only between requests, so an LCD frame never collides with a STATUS
reply or an ACK.

Default timings (all in the settings file):

| Setting | Default | Meaning |
| --- | --- | --- |
| `pollMs.tx` | 150 ms | STATUS interval while transmitting |
| `pollMs.operate` | 300 ms | in OPERATE |
| `pollMs.standby` | 1000 ms | in STANDBY |
| `pollMs.offline` | 2000 ms | while the amp isn't answering (off) |
| `responseTimeoutMs` | 150 ms | wait for a STATUS reply (replies normally take ~32 ms) |
| `maxRetries` | 3 | quick STATUS resends after a missed reply (only while online) |
| `cmdAckTimeoutMs` | 150 ms | wait for a key's ACK |
| `cmdTries` | 1 | keys are **never resent**: they are toggles, and the amp sometimes runs a key but drops only its ACK |
| `afterCmdMs` | 60 ms | STATUS poll after an ACKed key, to read back its effect |
| `offlineAfterMs` | 4000 ms | no STATUS for this long = amp offline |
| `lcdTickMs` | 300 ms | RCU_ON interval while watching the LCD |
| `followTuneLedInStandby` | true | also watch the LCD all the time in STANDBY |

Other fixed timings: the clients get a status message at least every 5 s even with no change;
a lost port is reopened after 3 s; after a port switch, after 300 ms.

While KTerm (or anything else) keeps the amp's LCD stream on, the amp drops a share of requests.
That's why missed STATUS replies are retried and why keys aren't.

## How each function is handled

### STATUS / online and offline

The amp is **online** from the first valid STATUS and goes offline when no STATUS has arrived
for `offlineAfterMs`. A changed STATUS (compared by its raw text) is pushed to the clients at
once.

### Warnings, alarms and trips

Each new warning or alarm in STATUS (fields 18 and 19, or the 1K-FA's flags and display context)
is logged; the same warning isn't logged again within 10 s, because an SWR warning can flicker
on every poll. The latest alarm is kept as `alarmEvent` in every status message
(`{at, kind, code, text, warnings, screen}`, `at` in epoch ms) until a newer one replaces it, so
clients can keep showing an alarm that was only in STATUS for a moment.

**Trip capture.** STATUS going from OPERATE to STANDBY counts as a trip unless a client sent
OPERATE or OFF in the last 5 s, or TUNE in the last 20 s, or the TUNE LED is on, or the amp came
online less than 30 s ago (a CAT ERROR is common at power-on while the radio link settles; that
drop is only logged).

A trip with no alarm is held back from the clients until it is confirmed: at the end of the
capture the amp must still be answering (a STATUS in the last 500 ms). If it goes offline
instead, it was switched off (from Term, KTerm or its front panel, which also passes through
STANDBY), and the previous event is put back. On a trip the
server, for 3 s:

- polls STATUS at `pollMs.tx` instead of `pollMs.standby`;
- asks for LCD frames (newer models) and keeps up to 4 different screen texts (tidied: one space
  between words, runs under 3 characters dropped). The text above the mode line ("Standby"),
  less the usual "EXPERT … / Solid State / Fully Automatic" title, is kept as `message`
  (e.g. `CAT ERROR`);
- adds every warning it sees to the event.

An alarm reported up to 3 s before the drop, or during the capture, becomes the event
(`kind: "alarm"`); otherwise it's `kind: "trip"`. If the TUNE LED comes on during the capture
(a tune started on the front panel), the trip is dropped and the previous event put back. At the
end the server logs one `amp trip:` line with the alarm, warnings and screen text.

Not yet known: how long the amp keeps the alarm letter in STATUS after a trip. The capture is
there to find out (compare the log's `amp ALARM` lines with the screen text).

### CAT ERROR

The amp shows **CAT ERROR** when its CAT link to the radio fails. In the 1.3K-FA firmware
(09_11_21_B_V3) it is bit 3 of an error-flags word. On the moment that flag is set, the firmware
first drops the amp to STANDBY on its **home screen, closing any menu or report page**, and then
writes `CAT ERROR` on row 2, clearing rows 1-3. The flag clears about 4 s after CAT data resumes,
and the screen is redrawn. While the flag stays set the keys keep working (checked in the
emulator), but a CAT link that comes and goes throws the amp out of its menus each time the error
comes back.

The server sets `catError` in every status message while the home screen shows CAT ERROR, until a
home screen without it is seen. It reads the screen for 3 s after each sighting, so the clients learn
when it clears. Settings jobs refuse to start while CAT ERROR shows (`kind: "caterror"`, nothing
pressed). A job that sees CAT ERROR part way through stops with the same kind, and the app and the
web page read again by themselves once `catError` has been false for 3 s.

**Reading the screen after a key.** The amp ACKs a key when it arrives and acts on it later.
Right after power-on (21 Dec 2026, SER10) the CAT key showed on the LCD only after two steady frames
of the old screen. So after a key, the settings device keeps reading for up to 1 s when the screen
hasn't changed. On the home screen only leaving it counts, because its live values change by
themselves. The key is never sent again. Before a job, and after a screen request times out, it throws
away anything still arriving (an LCD frame asked for by the TUNE LED watch could otherwise be taken
as the reply to the job's own request).

### OPERATE / STANDBY

There is one toggle key, `0D` (`1C` on the 1K-FA). The state is read back from STATUS field 2
(`S` / `O`), or the OPERATE flag on the 1K-FA.

**Stuck-in-menu failsafe:** while a SET menu (or a CAT info page) is open, the amp ignores
OPERATE. When a dashboard sends OPERATE from STANDBY:

1. Wait 2.5 s for STATUS to show OPERATE.
2. Still STANDBY? Newer models: request LCD frames for up to 1.5 s and check the menu bit.
   1K-FA: check the display context (`03`, `05`, `07`–`0E` info and setup pages, `1D` alarm
   history; on the second series `06` is a setup page and `05` is "DATA STORED"; `1F` means "WAIT" while switching, so keep waiting).
3. If a menu is open (or no LCD frame came back to check), press **DISPLAY** once, wait 0.8 s,
   then send OPERATE once more.
4. If there's no menu, or OPERATE still fails after DISPLAY, tell the clients
   "OPERATE refused: the amp stayed in STANDBY".

DISPLAY is pressed only when a menu is seen, because outside a menu it just flips the bottom
line of the display. Going to STANDBY is never retried.

### DISPLAY

Key `0C` (`1B`), sent as is from the keys menu, and by the failsafe above.

### OFF

Key `0A` (`18`). For 2.5 s afterwards the server watches STATUS for warning `R` (power held on
by a remote device, such as KTerm or a remote controller on the amp's other port). If it
appears, the clients are told "OFF refused". The server itself holds DTR high only for a
Series II/III 1K-FA that it switched on, and releases it before sending OFF.

### Band, input, antenna, power level

Plain keys (`02`/`03`, `01`, `04`, `0B`) that step the amp's own setting; nothing is set
directly. The new value is read back from STATUS fields 6 (band), 5 (input), 7 (TX antenna and
ATU) and 9 (level).

### ATU fine-tuning (MANUAL TUNE page)

`core/src/amp/finetune.rs`, for firmware `09_11_21_B_V3` on the 1.3K-FA only. From STANDBY: SET, RIGHT to
MANUAL TUNE, SET. LCD row 1 shows the frequency and `SUB-BAND`, rows 2 and 3 show L and C (`Hi` / `Lo` is the
capacitor side), and row 4 what TUNE does: `[TUNE]:TUNING` while receiving, `[TUNE]:SAVE` while transmitting.

| Key | On this page |
| --- | --- |
| `05` / `06`, `1E` / `1F`, `1C` / `1D` | L down / up by 1, 5, 10 steps of 0.05 µH |
| `07` / `08`, `1A` / `1B`, `18` / `19` | C down / up by 1, 10, 50 steps (10-bit relay number, 2.5 pF first) |
| `09` | saves L and C to the sub-band shown, **only while transmitting**; receiving, it starts a tune |
| `0C` | leaves the page; the amp reloads the stored match, so an unsaved L/C is dropped |

`18` to `1F` are sent on this page only; elsewhere they can do other things.

- Every key is checked on the LCD before the next one, and never sent again.
- The new SWR shows in STATUS 0.2 to 0.4 s after a key (measured on a 1.3K-FA).
- The amp's SWR alarms don't run on this page, so the server has its own limits: SWR ATU 5, SWR ANT 3.5,
  30 W, 25 s on the air.
- The sub-band's range must contain the shown frequency, and it must not change during the run:
  see the [hold ranges](swr-atu/hold/).
- With the ATU bypassed the L and C keys do nothing, though TUNE would still write. STATUS then has no
  SWR ATU. The server refuses to start.
- Before TUNE is sent, the old L and C are written to `finetune.json` beside the settings file. Afterwards
  the page is opened again and the stored match read back.

Tried on a real 1.3K-FA (2026-12): searching and saving on 40, 30, 20, 15, 12 and 10 m; saving in the same
transmission and CONTINUE on 40 m. Not yet: REVERT, and the present C steps above 18 MHz.

### FlexRadio drive limit (arrow keys)

With CAT set to FLEX-RADIO, LEFT / RIGHT (`0F` / `10`) in OPERATE change the radio's drive limit in
% for the band and power level in use, and the amp shows `PC:031` on LCD row 5 (column 17; 24 on
the 2K-FA, 3 on 2018 firmware) for 3 s. The first press only shows it. SPE's user manuals ("ALC with Flex-Radio") print
it as `[PC=xxx]`. In STANDBY, or with another CAT, the keys do nothing here. STATUS doesn't have it. After either key the server
reads the LCD for 4.5 s, and 1.5 s more each time the value shows, and sends it as `driveLimit`
(null when not on the screen). Checked by running the firmware in the menu lab's emulator
(1.3K-FA `31_07_18_C_15s`, `09_11_21_B_V3` and `08_06_26_A_V3`, 1.5K-FA `08_06_26_A_V3`, Taurus `08_06_26_A_T`,
2K-FA `13_08_20_A` and `08_06_26_A`); not yet seen on a real amp. The 1K-FA has the feature but sends no LCD frames.

### TUNE and the TUNE LED

TUNE is key `09`. On the newer models STATUS has no tune flag, so the server watches the TUNE LED
in LCD frames by sending RCU_ON every `lcdTickMs`, but only while a tune is possible:

- 4 s after a TUNE key;
- 5 s more each time a frame shows the LED on (armed or tuning);
- 3 s after each STATUS that shows TX in STANDBY;
- always in STANDBY while `followTuneLedInStandby` is set (the default), so a TUNE from the front
  panel or KTerm is seen as soon as it arms.

Each tune is logged from LED on to LED off: who armed it (a dashboard TUNE in the last 5 s, or
the front panel / another program), when the carrier came, and the end: no carrier (timed out or
cancelled), no power (warning `W`), or the last SWR at the ATU and antenna.

The LED goes off when the tune ends, while the carrier may still be on. On the 1K-FA the TUNE
flag in STATUS is used instead.

### Temperature

Newer models report three temperatures (upper, lower, combiner); the 1K-FA reports one. The amp
can show °C or °F (a SET menu option), and only a second-series 1K-FA's STATUS says which. For the others the server guesses from the
first reading after the amp comes online: below 58 is °C, 58 or more is °F. The `tempUnit`
setting (`auto`, `C`, `F`) overrides the guess. Meter limits (amber 60 °C, red 75 °C, full scale
90 °C) are converted when the unit is °F.

The captured 1.3K-FA standby layout shows the unit explicitly at frame bytes
327–328 (`AA 23` for °C, `AA 26` for °F). The example renderer extracts it when
the TEMP heading is present. The STATUS padding is also a [unit hint](expert-13k/README.md#status)
on this version. The application still uses the heuristic above.

### Model profile

The model ID picks the meter scales and power levels sent to the clients with each status:

| ID | Model | L / M / H (W) | Dashboard antenna count | Current scale |
| --- | --- | --- | --- | --- |
| `10K` | 1K-FA (our own ID) | HALF 600 / FULL 1000 | 4 | 50 A |
| `13K` | 1.3K-FA | 500 / 900 / 1300 | 4 | 50 A |
| `15K` | 1.5K-FA | 500 / 1000 / 1500 | 4 | 60 A |
| `15T` | 1.5K-FA Taurus | 500 / 1000 / 1500 | 4 | 60 A |
| `10T` | 1K-FA Taurus | HALF 500 (sent as `L`) / FULL 1000 (sent as `M`) | 4 | 50 A |
| `20K` | 2K-FA | 500 / 1000 / 2000 | 6 | 80 A |

The dashboard count is a profile default. For the available assignment ports,
check the [firmware and active CONFIG mode](#differences-by-model-and-firmware).

## Gaps and open questions

- **Firmware coverage.** The [reference](expert-13k/README.md) covers one image.
  The electrical meaning of the `81` input bits, units of some `99` columns and
  differences across models remain open. The ordinary LCD font is approximate.
- **Direct controls.** STATUS reports band, antenna and power level. No direct
  setters for them were found in the normal dispatcher. The firmware version
  appears on the [system information screen](expert-13k/README.md#keys-and-version).
- **LCD support.** SPE-dash still consumes just the two flags and printable text.
  The example renderer also decodes custom characters and reverse video.
- **RCU_ON.** This command was known from KTerm and vu2cpl/spe-remote. The firmware
  handler returns a snapshot on demand.
- **Unknown letters:** warning and alarm letters not in our tables are shown as
  `WARNING x` / `ALARM x`.
- **1K-FA:** flag bits `40` and `20`, the other SETUP bytes, the sub-band and the frequency aren't
  decoded by the dashboard. [Menu Lab decodes context-specific SETUP fields](../tools/menu-lab/SPE-1K-behavior.md). A NAK (`15`) or unknown-command (`FF`) reply isn't handled specially; the key just
  times out.
- **Old firmware:** SPE guarantees STATUS from firmware 15_05_15. A 2K-FA on 2013 firmware
  answered neither protocol (field report, unresolved). Differences from KTerm that could
  matter there: KTerm sends five `55` sync bytes (we send three) and holds DTR high while
  connected (we hold it low).
- **Power ON:** the DTR/RTS sequence is copied from KTerm and tested on a 1.3K-FA over USB.
- **Tested hardware:** the newer protocol is tested on a 1.3K-FA, with field reports from
  1.5K-FA Taurus and 2K-FA users. The 1K-FA protocol (both series) is tested against a simulator only.
- **1K-FA power ON:** taken from SPE's programs and tested in simulation only. Whether a second-series
  amp starts and stays on with DTR held isn't confirmed on a real one.
