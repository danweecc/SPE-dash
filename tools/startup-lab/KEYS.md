# SPE front-panel shortcuts and hidden settings

> [!WARNING]
> [Undocumented functions and hidden menus](UNDOCUMENTED.md) can leave persistent service flags or change calibration immediately. Accepting the warning alone can mark the unit. Use recorded screens or disposable virtual copies only.

Startup Lab 0.12.0 · offline study of 25 application packages

[One row per build](keys-builds.csv) · [Search by key, page or EEPROM address](keys-index.csv) · [All page probes](keys-pages.csv) · [Raw codes](keys-scanner.csv)

**Use disposable virtual boards only.** Several combinations erase records or enable immediate calibration writes. There is no universal confirmation screen or undo. None of these tests involved an amplifier, a connected serial port or RF. The 1K-FA behavioral model is excluded. The June V3 standard pk2 and pk3 packages count separately even though the application bytes match.

## How to read the evidence

Filter the index by exact filename first. All addresses, firmware offsets, raw codes, page numbers and events are hexadecimal. An event of 115 means the scanner delivered key 15 with the keyboard bit set. A page of 15 is independently assigned. An empty page means no distinct action identified. “None” in the direct-write column covers the chord itself. Read the follow-up column before pressing any further virtual keys. Equal-value stores count as writes. The service tables use band and power selections from the trials.

The scanner has **17 distinct two-key outputs on 23 packages**, 16 on 14_10_15_A_15s.pk2 and 15 on 17_05_11_A.pk1. This includes the advertised history clear. No extra output required three or more contacts. An unrecognized combination is unsafe to treat as an inert key. Multiple closures in a row can cancel that row and leave another key, including OFF, visible to the scanner. Staggered presses can also deliver individual keys.

For single-key actions, see [DISPLAY, OPERATE and SET holds](LONG-PRESSES.md). OPERATE in DISPLAY SETTINGS can replace the two LCD defaults recalled by DISPLAY + INPUT.

[Keys held at startup](POWER-UP-KEYS.md) can reach these same handlers after the contacts have been released.

### All 17 pairs

| Virtual contacts | Event | Screen and effect | EEPROM consequence |
|---|---|---|---|
| TUNE + OPERATE | 112 | ALARMS LOG, ordinary CLEAR HISTORY | Writes history and build-dependent housekeeping. See below. |
| DISPLAY + INPUT | 113 | Global LCD restore after normal key admission | Writes 7FFF and 8000 on every build |
| DISPLAY + C− | 114 | Recognized everywhere in the sample. No dedicated action found | No distinct writer |
| DISPLAY + C+ | 115 | STANDBY, OPERATE, MANUAL TUNE and some SYSTEM INFO pages | Entry alone had no direct store. Multiple subsequent editors write immediately |
| DISPLAY + L− | 116 | SYSTEM INFO on 13 builds, selects buzzer sequence | None observed |
| DISPLAY + L+ | 117 | ALARMS LOG on 23 builds, forces history count to ten | RAM only on entry |
| POWER + C− / C+ | 118 / 119 | MANUAL TUNE C −50 / +50. Minus also arms log controls in STANDBY on 13 builds | Working values only |
| CAT + C− / C+ | 11A / 11B | MANUAL TUNE C −10 / +10 | Working values only |
| POWER + L− / L+ | 11C / 11D | MANUAL TUNE L −10 / +10 | Working values only |
| CAT + L− / L+ | 11E / 11F | MANUAL TUNE L −5 / +5 | Working values only |
| OFF + INPUT | 120 | STANDBY, factory defaults | Destructive on all 25, including the upper ATU region on 24 |
| OFF + C− | 121 | July 2018 STANDBY reset or selected SYSTEM INFO sound on other builds | July 2018 writes FF to 805F–807F. No writes from the sound selector |
| OFF + ANT | 122 | ALARMS LOG, operating-time reset, or two older voltage pages | Depends critically on page, detailed below |

June V3 at +493C decodes the contacts. At +4C9C the upper two bits select countdowns. The 52 history chord uses 500, the 93–97 and A0–A2 family uses 1,000, and D8–DF uses 10 with repeat. These are firmware counts. Scripted holds were 800–1,250 virtual ticks for long operations and 250 for coarse steps. A sustained coarse key may repeat. These are not measured wall-clock timings. The additional display/operate/set timing flags alter individual keys without adding chord IDs.

## Calibration has several entry paths

**STANDBY on all 21 smaller packages including Taurus.** DISPLAY + C+ arms a separate input detector adjustment. With virtual PTT 1 asserted, the standby power meter showed XCTR_MUL. RIGHT then LEFT each wrote 0032 in the 40 m fixture. June +12618 arms the flag. +E260 reads the current band index, clamps the scaled value to 50–200 and stores to 0030 plus that index at +E33C. These are band-specific values. Returning the LCD to its original number may still replace an erased FF with an explicit default. June SET, CAT and OPERATE paths clear this standby flag. [Paired PTT trials](keys-extra.jsonl)

**STANDBY on 13_08_20_A.pk1, 13_08_20_D.pk1 and 08_06_26_A.pk1.** The same chord sets the shared service flag. In a fresh virtual run the next OPERATE displayed POWER_IN SETUP without the warning. C+ wrote 79 decimal at 806B and RIGHT wrote 103 decimal at 8089. Neither changed the marker. In the D build +E128 sets the flag read by the editors. The 2011 build lacks this standby action. **An erased marker cannot certify original calibration.** [Three paired runs](keys-two.jsonl)

**OPERATE main and voltage pages.** Enter OPERATE from a fresh STANDBY. For voltage, first use DISPLAY. DISPLAY + C+ brings up the warning on 23 builds with an erased marker. RIGHT, SET, RIGHT, SET selects YES and commits SAVE. Only the last action writes 01 to the acceptance byte. It is 00B1 on smaller prompted builds, 00AD on both August 2020 2K builds and 00B0 on June 2026 2K. The 2015 and 2011 main screens open directly. The 2011 voltage screen has no matching editor.

* On smaller units the main editor uses L± for POWER_IN and arrows for MUL. DISPLAY switches to current offset and current multiplier. The voltage editor uses L± for the selected supply code and arrows for voltage scaling. June standard example addresses are 8061, 8082, 80A1, 80A2, 80A4 and 80DD–80DE.
* On 2K the main test used C+, RIGHT, L+ and BAND+ for 806B, 8089, 809B and 809C respectively. The later voltage panel used BAND+ for 80DD–80DE in the short trial. The long mixed sequence did not reproduce that store. Consult the [editor table](service-access.csv) and [sequence caveat](SERVICE.md). OPERATE left the tested editors.
* On the three later 2K builds, OPERATE then DISPLAY twice opens MEASUREMENTS REPORT. DISPLAY + C+ sets the same service flag, timestamps it and updates an output mask (D +10BEC). RIGHT, C+, L+, BAND+, DISPLAY and OPERATE produced no EEPROM stores in the [paired report trial](keys-report.jsonl). The electrical effect is unknown.

**SET → MANUAL TUNE.** DISPLAY + C+ reveals the bracketed signed timer correction on all 25. RIGHT and LEFT changed 03 to 04 and back in 80D9. DISPLAY exited. This is independent of the PA marker and the L/C data. [Timer evidence](cal-manual.jsonl) · [Calibration field map](cal-fields.csv)

The eight coarse L/C commands in the table change relay codes, not pF or relay population counts. All 200 individual synthetic edits started at L=64 and C=512, produced the expected delta and made zero EEPROM requests. A separate valid tuning save can overwrite the selected record. On erased paired boards the same keys encountered ATU BYPASS and made no writes. These two tests exercise different conditions. [Working-code replay](keys-events.jsonl) · [Paired bypass controls](keys-manual.jsonl)

## Log screens and servicing

Use SET → ALARMS LOG. On the 13 builds marked “POWER + C- first” in the build table, first hold that pair in STANDBY. It arms a volatile gate, with no observed store. On ten others the detail controls work directly. The 2011 and 2015 log handlers lack these extensions.

* DISPLAY toggles the technical view with OP Time and encoded records. CAT toggles CARRIERS in MAX on 20 builds. OPERATE selects HOT BAND SWITCHES IN OP on three or CAT NONE IMPROPER BAND SWITCHES on fifteen. Inspect the normal view and turn off the previous header to see each label. Some headers take precedence. The event tests compare armed and unarmed runs.
* DISPLAY + L+ sets the in-memory count to ten, including on a previously empty log. The test could display GENERAL FAILURE or NO ALARM for erased slots. This does not establish that ten faults occurred or recover erased history. No entry write was seen. Later serialization of an altered count was not exhaustively tested.
* TUNE + OPERATE clears ordinary history. The 2011 and 2015 trials wrote 0003–002B. On later builds this can include many more locations. The acceptance marker survived the ordinary trials.
* OFF + ANT on the 23 extended log pages writes FF over the marker, clears history fields and serializes runtime calibration. Erased or invalid fields can become explicit defaults. June V3 includes 805F–80A0 and 80A3–80A5. Compare exact [ordinary and hidden write sets](cal-clearing.csv), [legacy trials](keys-classic.jsonl) and [cold restart evidence](CALIBRATION.md). No upper ATU bank write was observed here.

## Three other meanings of reset

1. OFF + INPUT from STANDBY writes FF over the [per-build reset ranges](service-reset.csv). It erased 10000–1FFFF on every build from 2015. The 2011 app erased only 59 low cells. The tested calibration and acceptance bytes survived. The alternate July 2018 OFF + C− reset shows the same message but targets only 33 power cells. [Patterned reset](service-verify.jsonl) · [Alternate trials](service-alt.jsonl)
2. OFF + ANT clears operating time on SET → CONFIG (OTHER SETTINGS) on 19 builds, SET → BANK (STORAGE MANAGEMENT) on July 2018 and SET → FAN NOISE (POWER-SUPPLY FAN) on the three later 2K packages. The 2K CONFIG page was a negative control. The first and third groups write 00 at 0048–004B. July 2018 uses FF there. July 2018, July 2019, September and December 2020 pk2 and March 2021 also wrote FF at 00C0–00C3. [CONFIG tests](keys-config.jsonl) · [BANK and FAN tests](keys-time.jsonl)
3. DISPLAY + INPUT writes the two active LCD values even outside display setup. In a controlled post-boot test 8001 and 8002 were set to decimal 99 and 27. All 21 smaller builds wrote 27 and 99 at 7FFF and 8000. The later 2K builds wrote fixed 16 and 113, the 2011 unit 16 and 108. June standard +8F18 substitutes 108 and 16 for FF. [First event in each log trial](keys-log.jsonl)

## Other volatile actions

**OFF + ANT on the OPERATE voltage page** toggles a counter-processing inhibit on 31_07_18_C_15s.pk2 and 29_07_19_A.pk3. July 2018 +14008 toggles RAM 038C. At +129D4 a nonzero value skips frequency-window processing called from +2AA0. July 2019 +15F80 toggles the byte tested at +1477C and +16E14. No EEPROM call was seen. The implications for live RF tracking and CAT have not been tested.

**SYSTEM INFO**, normally CAT twice from standby, has build-specific sound selectors. The title can instead read Calibration Invalidated. The build table lists DISPLAY + L−, DISPLAY + C+, OFF + C− or their applicable combination. June standard +18F68 requires page 11 and +4484 points the buzzer player at a pattern. The handler can leave the LCD unchanged. Sound assignments are inferred from the pointer and sequencer, with no claim about the audible tune. No distinct EEPROM call appeared.

## Coverage and reproduction

The 3,276,800 scanner inputs exhaust simultaneous subsets of the 17 wired keys with default timing flags. The scanner CSV counts all masks yielding each code, including aliases. The last column is a build total repeated per row. The event comparison forced each firmware page index, including unused entries, with synthetic Menu Lab RAM. It compared each event 112–122 to unassigned 123 on that same page. All 12,512 runs reached the dispatcher boundary. Some probes intentionally tested codes absent from older scanners. RAM comparisons cover the low 8 KiB excluding the key byte. EEPROM transport was simulated, with FF reads and byte and page writes logged. Recorded page differences do not prove reachability, and a common side effect can disappear in a differential test. The paired board runs supply the actual observed writes. No exhaustive claim is made for bootloader keys, timed sequences, ghosting, undocumented hardware revisions or every nested state.

[Resolved branch and jump tables](keys-dispatch.json) · [Paired LCD and key histories](keys-log.jsonl). In paired records keys 1–17 are INPUT, BAND−, BAND+, ANT, L−, L+, C−, C+, TUNE, OFF, POWER, DISPLAY, OPERATE, CAT, LEFT, RIGHT, SET. Arrays represent simultaneous contacts. Zero waits. Writes are address, old byte, new byte with values in decimal. In the event replay ! is 118, ? is 117, ~ is 115, @ is 121, * is 116 and # is 122. The ATU arrays contain key, RAM address, instruction delta, measured delta and writer calls.

From the extracted lab with Python, Unicorn, Capstone and a separate Menu Lab directory containing the exact packages, replace MENU_LAB with its path. Run in a working copy because evidence files are regenerated. The final summary alone needs only the included records and Python.

```text
python keys_scan.py MENU_LAB
python keys_map.py MENU_LAB
python keys_pages.py MENU_LAB
python keys_events.py MENU_LAB
python keys_trials.py MENU_LAB manual log config extra time classic two report
python keys_summary.py
```
