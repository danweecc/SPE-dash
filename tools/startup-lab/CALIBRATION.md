# Calibration and hidden settings • Startup Lab 0.11.1

> [!WARNING]
> [Undocumented functions and hidden menus](UNDOCUMENTED.md) can leave persistent service flags or change calibration immediately. Accepting the warning alone can mark the unit. Use recorded screens or disposable virtual copies only.

[Using the inspector](#using-the-inspector) · [Hidden settings](#hidden-settings) · [Build comparison](cal-builds.csv) · [EEPROM to RAM map](cal-fields.csv) · [Actual RAM readers](cal-consumers.csv) · [Flags and banners](cal-gates.csv) · [Reset study](SERVICE.md)

All results here come from local application code and disposable simulated boards. The sample covers 25 packages and 24 distinct CPU1 images. The June standard V3 pk2 and pk3 applications are identical. The 1K-FA is excluded. No real amplifier was connected. The applications contain no measurement of the actual unit's original calibration history.

## Using the inspector

1. Load the correct package and open **Memory → Calibration inspector (read only)**. For the most useful comparison let both applications finish starting, then refresh. The window takes a snapshot on request. It does not press keys, run a loader, alter memory or advance either CPU.
2. **Inspect EEPROM copy** reads a 64 or 256 KiB file against the currently loaded application profile without loading it into the board. This is the way to check a pre-boot image before initialization changes it. Confirm the firmware match yourself. The file is raw data with no guaranteed identity. Offline copies have no live RAM, and some P1 defaults need a hardware selector.
3. **Export new JSON report** creates a new file. It contains the CPU1 and EEPROM hashes, observations, predicted calibration writes and relevant stores still present in the emulator trace. It cannot overwrite an existing file. A report is not a backup. Keep the original image separately.

EE and RAM @ are hexadecimal addresses, Read + is an application offset from 9D000000, Hex shows bytes in storage order. Stored, Boot and RAM are decimal decoded values. Boot predicts what the tested loader would use with the snapshot's inputs. RAM shows the actual variable now. A dash means the value is unavailable or deliberately withheld. A difference can reflect initialization still underway, edits since startup, a different active profile or a field that shares storage. An accepted value only passed the software check. It gives no assurance of correct electrical calibration.

The validator distinguishes four situations.

* **Accepted.** The loader kept the value. FF can mean signed −1, including a valid offset or timer trim. It does not always indicate a missing value.
* **RAM fallback.** A check failed, or a field-specific default sentinel was present. The firmware normally substitutes a working value and leaves the invalid byte on EEPROM. A later service operation can serialize the substituted value.
* **Startup overwrite.** An initialization flag tells the loader to replace the stored calibration, even a valid one, then clear the flag. Once this has happened only a pre-start copy or a retained write record can recover the previous byte.
* **Review.** Extra 2K reads, nonstandard service markers, potential cold compensation wrap, implausible P1 ordering and mismatches warrant inspection. No correction is attempted.

## Hidden settings

**Use only disposable virtual EEPROMs for these sequences.** The software explicitly warns about warranty loss. The emulator implements simultaneous contacts in its scripted matrix. The ordinary point-and-click keys are single presses. The inspector never needs service access.

### Entry, confirmation and exit

In the paired trial the amplifier was in OPERATE receive with PTT released. DISPLAY and C+ were held together for 1,180 simulated ticks. The June standard V3 scanner recognizes 95 hex, emits event 115 hex and dispatches key 15 hex. The meaning depends on the active page. The hold used in the test is not a measured physical minimum. The first operating panel opens the power and current editor. Pressing DISPLAY once before the chord selects the second operating panel on the tested later images.

![Hidden settings LCD warning of warranty loss with NO checked and EXIT WITHOUT CHANGES displayed](hidden-warning.png)

*Startup Lab LCD capture from 08_06_26_A_V3.pk2 with NO selected. Opening the prompt produced [no EEPROM writes](service-steps.csv) in this trial.*

In 23 builds with a blank marker, the prompt itself caused no EEPROM write. From NO, right then SET selected YES, still without writing. Right then SET again selected and executed SAVE. At that point the application wrote one byte, 01, **before any numeric adjustment**. To decline from the initial default, left wrapped to SAVE and SET exited with NO still selected on the four separately tested packages. [Decline trials](cal-no.jsonl).

| Application group | Persistent byte | Cold start after YES and SAVE |
|---|---|---|
| Prompted 1.3K, standard 1.5K and Taurus | 00B1 | Star on standby banner, edit gate off |
| Both 2020 2K builds | 00AD | Same |
| June 2026 2K | 00B0 | Same |
| 2015 1.3K and 2011 2K | No equivalent marker observed | Direct editor entry, volatile gate only in this test |

The marked and unmarked June V3 titles are visible in the firmware as EXPERT 1.3K-FA * versus EXPERT 1.3K-FA, and equivalent 1.5K titles. The June System Info path at +DB78 also chooses **Calibration Invalidated** when the marker is non-FF. A star indicates a software state. It does not establish that anyone changed a particular coefficient, when they entered, who did it, or whether the physical calibration is bad. No timestamp, edit counter or per-field audit trail was established by this experiment.

At June standard V3 +A04C the loader reads 00B1 into RAM 0413. The YES selection uses RAM 03A3. The live gate at 03AA is independent. +12554 commits acceptance and +12558 enables editing. OPERATE back to standby cleared that gate (+DD28). A new simulated pair booted from the accepted EEPROM with gate zero, the star present, and no second prompt on re-entry. This sequence held across all 23 prompted packages. Both legacy builds raised and cleared their own gates without the warning. See [all acceptance trials](cal-accept.jsonl), [legacy gates](cal-legacy.jsonl) and [RAM addresses](cal-gates.csv).

In the four additional [zero-marker trials](cal-zero.jsonl), 00 also produced the star and direct entry. It is not a reliable representation of NO. The inspector reports it as nonstandard. A normal factory reset preserved the marker. The separate alarm-log maintenance branch in the earlier [reset study](SERVICE.md) also writes calibration and changes the marker. A blank marker therefore cannot prove the editor was never used. No inference about legal warranty coverage is intended.

### What clears the service marker

**The hidden ALARMS LOG maintenance action clears the marker and writes working calibration values to EEPROM.** The displayed CLEAR HISTORY action preserves the marker. I found no dedicated marker-only command. The inspector has no erase function.

The table describes disposable virtual boards. The key sequence is destructive. No physical equipment was used. The experiments started with an empty history, the appropriate marker set to 01, two valid calibration sentinels and both initialization flags clear. They followed the front-panel menu from STANDBY through SET → ALARMS LOG → SET, with no forced page, direct call into the handler or change to firmware. The emulator drove simultaneous matrix contacts. These simulated hold intervals demonstrate a recognized input and do not establish minimum physical hold times.

| Operation in ALARMS LOG | Virtual input | Observed result |
|---|---|---|
| Displayed CLEAR HISTORY | TUNE and OPERATE together for 800 ticks | Writes log-related storage. Marker remains 01. No stores to 805F–80A5. |
| Hidden maintenance | ANT and OFF together for 1,250 ticks | Shows ERASING EEPROM LOG or ERASING LOG EEPROM. Writes calibration, changes the marker from 01 to FF and proceeds to STORING DATA. |

On all 23 packages with a marker, a fresh CPU pair started with the resulting EEPROM after the hidden operation. The star disappeared from the standby banner. OPERATE followed by DISPLAY+C+ presented the warning again. The test stopped there. Merely showing the prompt did not re-mark the unit. The ordinary branch was checked directly after the action. It did not touch the marker. Neither action wrote the upper ATU banks in these trials. The 2011 2K and 2015 1.3K entered directly and are outside this comparison.

Across the 23 tested images the hidden action made 172–227 byte stores, including 60–69 to calibration. The displayed command made 141–199 stores. These counts include writes of unchanged values.

**Why it matters.** On 08_06_26_A_V3.pk2 the hidden operation made 227 byte stores before reboot, including 69 to calibration tables. The two seeded values at 805F and 8080 remained 117 and 101 even though both were written. Initially erased 8060 and 80A3 became decimal 56 and 95. A marker reset therefore can make fallback values permanent. It does not recover original factory values, remove only an asterisk or establish warranty status. The fresh-boot comparison excludes subsequent startup writes from the action counts.

The June CPU1 code loads the marker address 00B1 at +ED78 for a save from the RAM mirror, +12548 for acceptance and +18EB4 for the FF write. The latter follows the calibration writeback call at +18EAC. Across 23 builds the direct constant search found the same three roles. Indirect or computed addresses are outside that search.

[Per-build marker and write comparison](cal-clearing.csv) · [Hidden key and reboot traces](cal-log.jsonl) · [Displayed command traces](cal-ordinary.jsonl) · [Direct marker references](cal-marker.jsonl)

### What the controls change

The table lists positive adjustments actually exercised. Changes are stored immediately. There is no general discard-on-exit protection. In the first editor DISPLAY toggles between the power and current fields. OPERATE returned to standby. See [individual key writes and LCD captures](service-steps.csv).

| Field | Smaller models | 2K-FA |
|---|---|---|
| POWER_IN SETUP | L+ | C+ |
| RF multiplier | Right | Right |
| I_PA offset | L+ | L+ |
| I_PA multiplier | Right | BAND+ |
| PSU selection code on second operating panel | L+ | Relay selection |
| V_PA multiplier on second operating panel | Right | BAND+ on later 2K |

The older 2011 2K has fixed voltage scaling. On later 2K the previous mixed sequence showed a voltage field but no store after an earlier C+ change. The shorter sequence did store. Timing and state differed. Read back storage rather than trusting the visible field.

### A separate hidden editor on MANUAL TUNE

**The same key chord does something different here.** From standby use SET, select MANUAL TUNE and enter it with SET. The virtual DISPLAY+C+ hold revealed a signed field beside the frequency. With 03 deliberately seeded at 80D9 the June display included:

~~~text
MANUAL TUNE ON BANK "A"
CAT:   0.000 MHz[+003]     SUB-BAND: 77
~~~

All 25 builds displayed [+003] without an acceptance prompt or marker write. Right wrote 04 to 80D9 immediately, then left wrote 03 back. Those were the only two writes in the chord, arrow and final DISPLAY observations. **The bracketed value is timer trim, not an L/C setting or a frequency memory.** The firmware uses a different volatile flag. June V3 sets RAM 03A7 at +159D4 and the editor at +108F0 limits the field to −20…20. The inspector shows this flag separately from the PA gate. See [manual editor traces](cal-manual.jsonl).

After the final DISPLAY, 18 builds showed standby. All four 2K builds, both 2015 and 2018 1.3K images and the July 2019 1.5K still showed MANUAL TUNE at the 480-tick observation. This is an observation window, not proof that DISPLAY can never exit. The previous arrow writes were already committed. Never assume that leaving a service screen reverses an edit.

## Calibration data flow

The [field map](cal-fields.csv) gives each loader call site, RAM destination and fallback for the tested profile. Band numbers are zero-based firmware indices. The isolated runs allow all 11 slots where the loader accepts that count. Actual band availability depends on the hardware configuration. The [consumer table](cal-consumers.csv) separates executed RAM reads from static reference candidates. The latter can include stores or unrelated constants. [Live paired results](cal-live.jsonl) contain ADC-driven LCD strings, selection codes and observed CPU1 reader addresses.

| Field | Smaller units | 2K | Validation and use |
|---|---|---|---|
| P0 drive code | 805F / 806A / 8075 | 805F / 8069 / 8073 | LOW / MID / MAX bases plus band. 0–250 retained. Larger bytes select the application table. Working values are interleaved in RAM by band and level. |
| Forward detector correction | 8080 / 808B / 8096 | 807D / 8087 / 8091 | 0–200 retained. Higher values use band and level defaults. June +16870 reads the multiplier and applies it to an RF quantity before temperature correction. |
| Current offset | 80A1 | 809B | Signed −99…99. Applied in the LCD meter path. |
| Current gain | 80A2 | 809C | 50–150 percent. Values outside the range select a build-specific default. |
| P1 supply selection | 80A3–80A5 | Not these addresses | 0–254 retained, FF uses a default. Three numeric bytes may be individually accepted even in an implausible order. |
| LOW reduction | 80A6 plus band on 20 images | No equivalent assigned here | Compared with the loaded LOW code. Larger values become zero in RAM. The user reset erases this field, unlike the core P0 tables. |
| Timer trim | 80D9 | 80D9 | Signed −20…20. Alters the CPU1 Compare interval. |
| Voltage gain | 80DD–80DE | Same except 2011 | Little-endian 800–1200 per mille. Two distinct byte stores on adjustment. |

### Startup and later writeback

On 24 images nonzero 80E0 caused an offset write and then a zero to 80E0. Nonzero 80DF similarly wrote +1 to 80D9 and then cleared 80DF. The two tests act independently in the code. We replayed flags 0, 1, 2, 127 and 255 with a valid +17 in both destinations. The 2011 2K performed neither initialization. The [build matrix](cal-builds.csv) separates out-of-range fallback from initialization. Later 2K uses −2 for invalid offset but writes −3 on initialization. FF is a valid −1 when the flag is clear. In the trace data the signed default is derived from rejected inputs, separately from the raw FF result.

In ordinary use the loader can leave rejected values on EEPROM for the next startup. In the 23-image alarm-log maintenance test the working P0 and detector tables were written back, plus P1 on applicable images. Defaults then become stored numbers. A service edit can also store immediately. These are different from initialization, display defaults and the full user reset. The [reset matrix](service-reset.csv) enumerates the distinct write sets.

### Variation and overlap

The three later 2K images make six extra reads at index 10, sharing 8069, 8073, 807D, 8087, 8091 and 809B with other fields. One EEPROM address can feed two RAM destinations. The extra June 2K RF LOW and MID values were 128 and 191 after paired startup compared to zero in the isolated fixture. The inspector does not predict these extra results. They are not six new writable settings. This does not establish that a normal operating band consumes them.

The P1 MAX fallback is also conditional. On June standard V3 the flag at RAM 03BA selects 230 when zero and 245 otherwise with an erased 80A5. Earlier builds can test an identity value directly. The [selector sweep](cal-builds.csv) lists the observed decimal cases from testing all 256 values of the relevant RAM selector. The experiment supplied the selector directly and does not establish that every value represents shipped hardware. P1 is a command byte, not a supply voltage or a transistor bias calibration.

### From sensor and table to output

In a seeded 40 m trial all monitored calibration destinations loaded the selected test values. In June standard V3 the nominal P0 values 60 / 90 / 120 yielded observed commands 56 / 80 / 100. The P1 bytes 85 / 160 / 220 appeared unchanged. On June 2K the sampled MID and MAX P0 values were 90 and 105 with relay codes 1 and 0. Only nine packages exercised all three power levels in this particular trial. Sixteen returned to MID after MAX. The [earlier PA matrix](RAILS.md) covers the broader level and relay study.

**Cold compensation.** A separate replay used the observed MAX branch, isolated from the rest of the protection system, with temperature inputs 0–150 and two test codes. In June V3 at 20 the branch subtracts 20. At 30 it subtracts nine, and from 35 the code is unchanged. For a small but loader-accepted synthetic value, subtraction can wrap in eight-bit arithmetic. The validator flags that combination for review. The [branch observations](cal-drive.jsonl) include the SPI writer and actual simulated register values for each distinct branch result. The oldest 2K trial exercised the direct read path only. This is an internal arithmetic observation. No physical output level or damage threshold can be inferred.

**Current and voltage.** The earlier [converter study](PROTECTION.md) explains the AN2 base conversion and Taurus zero point. The current threshold acts upstream of the display correction. June LCD reads gain at +62C4 and signed offset at +62DC. June STATUS uses gain without that offset. The paired runs recorded gain and offset reads on all 25, and the voltage trim on 24. For AN1 = 500, the base is 391 and a 1010 trim produces 394. These are internal units. No mapping from the command code to an actual supply voltage was established.

**Timer.** On all 25, the signed trim feeds the CPU1 timer interrupt. The isolated replay checked all 41 accepted values. Each yielded 18000 + trim counts immediately before the CP0 Compare update. That is one count per step, about 55.6 ppm of the interval. June +29C0 reads the field and +1C4F0 adds the interval to Compare. This is not a measurement of physical oscillator accuracy. See [timer results](cal-timer.jsonl).

## Verification and reproduction

The original MIPS setup loaders were run with EEPROM transport replaced by a private dictionary. The byte sweep supplied every value 0–255 to the main byte fields together, not every possible combination. Voltage used boundary vectors including 799, 800, 1200 and 1201. Separate replays checked LOW reductions, initialization and selectors. The paired stress test then compared the inspector with two running applications on each image, using deliberately out-of-range inputs and alternating startup flags. All 2,031 comparable values and predicted trim writes agreed. Both CPU RAM snapshots, instruction pointers, EEPROM, write count, link history length and virtual time remained unchanged by inspection. [Paired validation](cal-check.jsonl).

With the external, configured Menu Lab library, run these commands from the kit. No firmware is bundled.

~~~text
python cal_trace.py PATH_TO_MENU_LAB
python cal_pair.py PATH_TO_MENU_LAB accept
python cal_pair.py PATH_TO_MENU_LAB legacy
python cal_pair.py PATH_TO_MENU_LAB no
python cal_pair.py PATH_TO_MENU_LAB zero
python cal_live.py PATH_TO_MENU_LAB
python cal_drive.py PATH_TO_MENU_LAB
python cal_timer.py PATH_TO_MENU_LAB
python cal_manual.py PATH_TO_MENU_LAB
python cal_check.py PATH_TO_MENU_LAB
python cal_marker.py PATH_TO_MENU_LAB
python cal_log.py PATH_TO_MENU_LAB
python cal_log.py PATH_TO_MENU_LAB ordinary
python cal_clearing.py
python cal_summary.py
python test_calibration.py
~~~

The last three commands operate on included data without a firmware library. The same calibration matrix drives the inspector and the offline validation. The paired runs provide the independent check. All findings are scoped to the tested firmware and synthetic inputs. The legacy per-input radio settings, unrelated memory, alternate board populations, external analogue calibration and every possible service sequence are outside the validation claim.
