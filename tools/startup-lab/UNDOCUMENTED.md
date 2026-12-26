# Undocumented functions and hidden menus

> [!WARNING]
> **On 23 of 25 tested firmware packages, accepting the hidden settings warning with YES and SAVE wrote a persistent flag before the first adjustment.** Some editors can also write calibration immediately, without displaying a warning. Do not try these shortcuts on a working amplifier. Use the recorded screens below or a disposable virtual board.

These observations come from paired PIC32 application tests in Startup Lab. They cover 1.3K-FA, 1.5K-FA, 1.5K Taurus and 2K-FA packages. The [1K-FA Taurus PK5 follow-up](TAURUS1.md) is separate from the 25-build totals. The original 1K-FA uses different firmware. The key combinations below identify virtual contacts in the recorded experiments. They are not operating instructions from SPE.

**If you encounter a hidden page unexpectedly on an amplifier**, avoid further adjustments. Do not assume DISPLAY cancels, OFF discards changes or SAVE is harmless. Record the exact screen, model and firmware version. Consult SPE or a qualified service technician before proceeding. Do not attempt to remove a marker by clearing history or resetting the unit.

**Reading the screenshots.** Each image comes from the emulated 240 × 64 LCD, enlarged 3× by Startup Lab’s display renderer. Select an image to see it at full size. The numbers come from disposable virtual EEPROMs and simulated inputs. **Never use them as calibration targets.** The [capture index](hidden-lcd/README.md) identifies the exact packages and virtual times.

## Find your amplifier

**Start with the exact model and firmware date.** A shared package format or a similar LCD does not establish the same hardware, calibration or EEPROM layout. The results below concern the tested applications. A date range describes the samples we have, not every intervening release.

[1.3K-FA](#13k-fa) · [1.5K-FA](#15k-fa) · [1.5K Taurus](#15k-fa-taurus) / [1K Taurus](TAURUS1.md) · [2K-FA](#2k-fa) · [1K-FA](#1k-fa) · [Startup faults](#startup-faults-and-recovery)

> [!IMPORTANT]
> **Look for a small `*` after the model name in standby.** It can appear as soon as someone accepts the hidden calibration warning, before any adjustment. It is a persistent service marker. It does not identify a user, a time or a particular adjustment. See [what the star means](#what-the-star-means) before drawing conclusions.

### 1.3K-FA

13 pk2 packages. DISPLAY + C+ in standby can arm the XCTR_MUL detector field. In OPERATE the same contacts lead toward calibration. The LCD defaults are programmable. ANT wrote 24 bytes at 8100–8117 in the startup tests.

* **October 2015** enters the main editor directly. No equivalent service marker or technical log view was found. SET has a delay on V PA but no resulting function was identified.
* **July 2018** uses the warning and marker at 00B1. C− + OFF can erase 805F–807F. The operating-time reset is on BANK. The technical log is available directly.
* **September 2020 to March 2021** use 00B1 and direct technical log access. The September build could wait for EEPROM communication, whereas December and March reached Wrong Firmware with the EEPROM missing.
* **November 2021 B and C through June 2026** use 00B1. POWER + C− in standby arms technical log access. The sampled applications hit an arithmetic trap during the missing-EEPROM experiment.

### 1.5K-FA

Seven standard pk3 packages. All seven have the warning and marker at 00B1, the standby XCTR_MUL path and programmable LCD defaults. ANT wrote 22 bytes at 8100–8115. The factory reset leaves five additional locations untouched compared with the corresponding erased-identity fixture. See [model selection](POWER-UP-KEYS.md#reset-ranges-and-model-identity).

* **July 2019, May and July 2021** have direct technical log access. With no EEPROM the three respectively trapped, waited for communication or reached Wrong Firmware.
* **September and October 2021, January 2024 and June 2026** require the POWER + C− log gate and trapped in the missing-EEPROM test.
* The May and July 2021 SYSTEM INFO sound selector uses OFF + C−. Screen context is essential. The same combination has a destructive purpose on the July 2018 1.3K.

### 1.5K-FA Taurus

One June 2026 pk4 package. The LCD says **EXPERT 1.5K TAURUS**. The star sits immediately after TAURUS. This build uses marker 00B1, standby XCTR_MUL, programmable display defaults, the POWER + C− log gate and a 22-byte ANT write. Standard identity 41 decimal produced Wrong Firmware in this application. The correctly identified virtual board used 61. These are test fixtures, never instructions to change an identity.

### 2K-FA

Four pk1 packages in the original study. See the [2016 and 2017 follow-up](EARLY2K.md) for two additional builds. **October 2017 writes the persistent marker immediately on entry to the main editor without a warning.** In the original four, LCD defaults are fixed. The normal OFF + INPUT reset includes the upper tuning region on the later three packages.

* **May 2011** has direct main-editor access without an observed persistent marker, no technical log view and no matching voltage editor. The reset touched 59 bytes. ANT wrote 8001–8014. Both C− + OFF and ANT + OFF decoded as OFF.
* **March 2016 and October 2017** both open POWER_IN SETUP directly. October immediately writes 01 at 00AD. Its extended log operation also writes calibration. See [restart and protection tests](EARLY2K.md#service-and-alarm-memory).
* **August 2020 A and D** use 00AD. **June 2026** uses 00B0. These three show a warning on the normal calibration route. A different standby route can expose POWER_IN SETUP on the next OPERATE without setting the marker. Technical log access is direct. The operating-time reset is on FAN NOISE. ANT wrote 8100–8115.
* All four reached the power-meter page when the emulator withheld EEPROM acknowledgements. A functioning display is no indication that valid calibration was loaded.

### 1K-FA

For the newer model see [1K-FA Taurus hidden functions and LCD captures](TAURUS1.md). The original 1K uses a separate generation. Menu Lab models documented behaviour. No 1K executable was available to verify these key paths, the star, the addresses or startup recovery. Do not transfer the other models' procedures to it.

## Startup faults and recovery

**No fault-only recovery menu was identified.** An identity mismatch can prevent SET from opening setup while ANT and factory reset still write EEPROM. In 20 Wrong Firmware cases the reset erased the tuning area and the same fault returned after a virtual restart. With the SPI link disconnected, all 25 still supplied a valid LCD reply and allowed SET. A responsive display cannot certify that both CPUs are communicating.

[Fault outcomes by model, key comparisons and recovery tests](STARTUP-FAULTS.md) · [Boot write ranges](boot-summary.csv) · [Shortcut index by firmware](keys-index.csv)

[Service marker](#what-the-star-means) · [Calibration](#power-current-and-voltage-calibration) · [Detector and timer](#detector-and-timer-shortcuts) · [Long presses](#long-presses) · [Log and sound](#technical-log-and-sound-controls) · [Reset and maintenance](#destructive-and-page-dependent-combinations)

## Held keys during startup

> [!CAUTION]
> **Start with all contacts released.** Keys held at application reset can queue destructive actions while the splash screen is still visible. Releasing them before standby may be too late. Some combinations arm calibration without changing the standby screen.

The [power-up investigation](POWER-UP-KEYS.md) covers every stable key combination across 25 packages, including factory reset, the July 2018 calibration erase, antenna writes and remote versus local shutdown. It includes [actual LCD captures of the armed functions](POWER-UP-KEYS.md#calibration-can-be-armed-invisibly) and [key-by-key write records](boot-cases.csv).

## Recognizing the service warning

The same key combination can have different effects depending on the active screen. In the June 2026 1.3K V3 trial, DISPLAY + C+ on the main OPERATE screen showed this prompt.

![Hidden settings LCD warning of warranty loss with NO checked and EXIT WITHOUT CHANGES displayed](hidden-warning.png)

*Startup Lab LCD capture from 08_06_26_A_V3.pk2 with NO selected. Opening the prompt produced [no EEPROM writes](service-steps.csv) in this trial.*

| What happened in the virtual trial | Persistent effect |
|---|---|
| Displayed the prompt with a blank marker | No EEPROM write observed |
| Selected YES but had not confirmed SAVE | No EEPROM write observed |
| Confirmed SAVE with YES selected | Wrote 0x01 to the service marker and opened the editor |
| Changed a calibration number | The adjustment itself could write EEPROM |
| Restarted with the same virtual memory | The marker survived. The active editing session ended. |

The example editor displayed **POWER_IN SETUP: 053** and **MUL: 0.98**. Those numbers describe a synthetic test fixture. Never copy them to another unit. The firmware explicitly warns about warranty loss. Only SPE can clarify how its terms apply to a particular amplifier.

## What the star means

**Read the top-right end of the model line.** In the main calibration entry trials the sequence was OPERATE → DISPLAY + C+ → select YES → confirm SAVE. On 23 packages confirmation wrote 01 before the first edit. Opening the prompt, selecting YES without SAVE or viewing ordinary setup did not establish acceptance. The editor session ends at restart. The marker can remain and a later entry can skip the prompt.

| 1.3K-FA | Standard 1.5K-FA |
|---|---|
| ![Star on June 1.3K](hidden-lcd/07-star.png) | ![Star on June 1.5K](hidden-lcd/08b-star.png) |
| **1.5K-FA Taurus** | **2K-FA** |
| ![Star after TAURUS](hidden-lcd/06-star.png) | ![Star on June 2K](hidden-lcd/05-star.png) |

**[92 independent cold starts](fault-star.csv)** tested four marker values on each of the 23 applicable packages. FF gave no star. 01, 00 and 02 all gave a star. The applications did not rewrite those marker bytes during these boots. A nonstandard or damaged byte can therefore produce the same indication as normal acceptance. A star is not a reliable access history. It does not establish the warranty status of a particular unit. Record the screen and consult SPE about its significance. Do not use reset or log clearing to investigate it.

| Tested application group | Packages | EEPROM marker |
|---|---:|---|
| Prompted 1.3K, standard 1.5K and Taurus | 20 | 0x00B1 |
| August 2020 2K, A and D | 2 | 0x00AD |
| June 2026 2K | 1 | 0x00B0 |
| October 2015 1.3K and May 2011 2K | 2 | Direct main editor access. No equivalent persistent marker observed. |

**A star does not prove that a coefficient changed. A missing star does not prove that calibration is original.** On three later 2K builds, a standby shortcut armed the editor in RAM and subsequent adjustments wrote calibration while leaving the marker unchanged. See the [per-build gates](cal-gates.csv), [cold-start observations](CALIBRATION.md#entry-confirmation-and-exit) and [2K trials](keys-two.jsonl).

### Where the warning appears

The June 2026 1.3K changes the SYSTEM INFO heading. The 2K keeps its heading and puts the warning in the body. Both show a star on the standby screen. These captures used a pre-marked virtual EEPROM.

| 1.3K V3 · Warning in the title | 2K · Warning below the model |
|---|---|
| ![1.3K V3 · Warning in the title](hidden-lcd/07-marked-info.png) | ![2K · Warning below the model](hidden-lcd/05-marked-info.png) |

<details>
<summary>Compare older firmware, standard 1.5K and Taurus</summary>

| 1.3K · July 2018 | 1.3K V3 · November 2021 C |
|---|---|
| ![1.3K · July 2018](hidden-lcd/09-marked-info.png) | ![1.3K V3 · November 2021 C](hidden-lcd/15-marked-info.png) |

| 1.5K V3 · June 2026 | Taurus · June 2026 |
|---|---|
| ![1.5K V3 · June 2026](hidden-lcd/08b-star.png) | ![Taurus · June 2026](hidden-lcd/06-star.png) |

| 1.5K V3 · SYSTEM INFO page | Taurus · SYSTEM INFO page |
|---|---|
| ![1.5K V3 · SYSTEM INFO page](hidden-lcd/08b-marked-info.png) | ![Taurus · SYSTEM INFO page](hidden-lcd/06-marked-info.png) |

</details>

## Key sequences and access conditions

> [!CAUTION]
> These are **offline emulator trials**. Start each case with a fresh virtual board and PTT released unless the row specifies otherwise. A previously accepted warning or an armed service mode can take you straight into an editor. Stop at the warning if you only want to recognize it.

Read **→** as release the previous key, wait for the screen to settle, then continue. **+** between two key names means hold both virtual contacts together. **C+** and **L+** are individual panel keys. A menu name means select that label with the arrows and press SET. Use labels because menu positions vary. The [paired test scripts](keys_trials.py) apply simultaneous contacts directly to the simulated key matrix. Two successive clicks do not reproduce a simultaneous press.

### Power, current and voltage calibration

| Starting condition | Virtual key sequence | Expected result |
|---|---|---|
| Fresh STANDBY, receive only | OPERATE → **DISPLAY + C+** | Main power and current setup. With an erased marker on a prompted build, the warranty warning appears first. |
| Fresh STANDBY, receive only | OPERATE → DISPLAY once → confirm the voltage page → **DISPLAY + C+** | Voltage setup where supported. The 2011 2K voltage page has no matching editor. |
| Main editor already active on a smaller unit | DISPLAY | Changes to the current offset and multiplier view. L± or arrow keys in these editors may write immediately. |
| Active editor in the tested trials | OPERATE | Returns to standby and closes live editing. Earlier writes and the acceptance marker survive. |

#### What changes on the meter screen

Look immediately above the status strip. DISPLAY changes the power adjustment row to the current adjustment row. On the 2K the multiplier precedes the offset. The smaller model shows the offset first. The 2K voltage example has no PSU code next to the multiplier.

| 1.3K V3 · Input power | 2K · Input power |
|---|---|
| ![1.3K V3 · Input power](hidden-lcd/07-power.png) | ![2K · Input power](hidden-lcd/05-power.png) |

| 1.3K V3 · Current | 2K · Current |
|---|---|
| ![1.3K V3 · Current](hidden-lcd/07-current.png) | ![2K · Current](hidden-lcd/05-current.png) |

| 1.3K V3 · Voltage | 2K · Voltage |
|---|---|
| ![1.3K V3 · Voltage](hidden-lcd/07-volts.png) | ![2K · Voltage](hidden-lcd/05-volts.png) |

<details>
<summary>Compare June 2026 standard 1.5K and Taurus</summary>

| 1.5K V3 · Input power | Taurus · Input power |
|---|---|
| ![1.5K V3 · Input power](hidden-lcd/08b-power.png) | ![Taurus · Input power](hidden-lcd/06-power.png) |

| 1.5K V3 · Current | Taurus · Current |
|---|---|
| ![1.5K V3 · Current](hidden-lcd/08b-current.png) | ![Taurus · Current](hidden-lcd/06-current.png) |

| 1.5K V3 · Voltage | Taurus · Voltage |
|---|---|
| ![1.5K V3 · Voltage](hidden-lcd/08b-volts.png) | ![Taurus · Voltage](hidden-lcd/06-volts.png) |

</details>

<details>
<summary>Compare legacy editors and the 2011 voltage page</summary>

The 2015 1.3K and 2011 2K main editors opened without a warning. The 2011 2K voltage page stayed a meter display in this trial.

| 1.3K · October 2015 | 2K · May 2011 |
|---|---|
| ![1.3K · October 2015](hidden-lcd/11-power.png) | ![2K · May 2011](hidden-lcd/24-power.png) |

| 2015 · Voltage editor | 2011 · No voltage editor |
|---|---|
| ![2015 · Voltage editor](hidden-lcd/11-volts.png) | ![2011 · No voltage editor](hidden-lcd/24-volts.png) |

| 1.5K · May 2021 | 1.3K V3 · November 2021 C |
|---|---|
| ![1.5K · May 2021](hidden-lcd/03b-power.png) | ![1.3K V3 · November 2021 C](hidden-lcd/15-power.png) |

</details>

The virtual warning trial held **DISPLAY + C+** for 1,180 simulator ticks. This was a successful test interval, not a measured minimum for a physical switch. See the [recorded trial sequence](cal_pair.py).

**At the warning, starting from the initial NO selection**

* **Decline** with LEFT → SET only if the screen still shows NO and LEFT highlights SAVE with EXIT WITHOUT CHANGES. This exit was verified on [four packages](cal-no.jsonl) only, namely July 2018 1.3K and June 2026 1.3K V3, Taurus and 2K. If the screen differs, stop the virtual trial and discard the copy.
* **Acceptance test on a disposable copy only.** RIGHT → SET selects YES. RIGHT → SET again confirms SAVE. **That last SET writes the marker**, even if you leave every number untouched. The two oldest direct-entry builds and already marked boards can skip this prompt. Never send this sequence blindly.

The initial NO prompt above was pixel-identical on the June 2026 1.3K V3, Taurus and 2K trials. The following frames stop **before** the final SET. The change from CHANGE to CONFIRM on the bottom line is the cue to stop.

| YES selected · Warning still on screen | SAVE highlighted · Next SET commits |
|---|---|
| ![YES selected · Warning still on screen](hidden-lcd/07-yes.png) | ![SAVE highlighted · Next SET commits](hidden-lcd/07-save.png) |

### Detector and timer shortcuts

| Starting condition | Virtual sequence | Result and risk |
|---|---|---|
| STANDBY, 21 smaller packages including Taurus | **DISPLAY + C+** → assert simulated PTT 1 | The standby meter shows XCTR_MUL. LEFT or RIGHT writes the band-specific coefficient. Release simulated PTT after observing the screen. |
| STANDBY, August 2020 A/D or June 2026 2K | **DISPLAY + C+** → OPERATE | Opens POWER_IN SETUP through a RAM flag. **Edits can persist without the warning or a marker change.** The 2011 2K lacked this shortcut. |
| STANDBY, same three later 2K builds | OPERATE → DISPLAY → DISPLAY → verify MEASUREMENTS REPORT → **DISPLAY + C+** | Changes a service flag and output mask. No EEPROM write in the report trial. Electrical consequences remain unknown. |
| STANDBY, all 25 packages | SET → MANUAL TUNE → **DISPLAY + C+** | Reveals a signed timer trim such as [+003]. Both arrows write immediately. DISPLAY exited the tested editor. |
| MANUAL TUNE, active ATU with a usable working network | Hold POWER with C± or L±, or CAT with C± or L± | POWER changes C by 50 or L by 10. CAT changes C by 10 or L by 5. These are working codes. BYPASS can prevent the change. |

#### Standby detector and direct service entry

The smaller units display XCTR_MUL on the RTX meter. On the later 2K the same standby combination can instead arm POWER_IN SETUP for the next OPERATE. The separate 2K report retains its ordinary title after the shortcut. The August 2020 D and June 2026 report captures matched pixel for pixel.

| 1.3K V3 · Input detector | Taurus · Input detector |
|---|---|
| ![1.3K V3 · Input detector](hidden-lcd/07-xctr.png) | ![Taurus · Input detector](hidden-lcd/06-xctr.png) |

| 2K · Direct editor after standby shortcut | 2K · MEASUREMENTS REPORT after shortcut |
|---|---|
| ![2K · Direct editor after standby shortcut](hidden-lcd/05-direct.png) | ![2K · MEASUREMENTS REPORT after shortcut](hidden-lcd/05-report.png) |

#### Manual tuning and the hidden timer field

Look next to MHz for the bracketed value. The June 1.3K V3 displays the active bank and sub-band 77 in this fixture. The 2K omits the bank and displays 57. Older firmware can also change what TUNE does. The May 2011 2K screen explicitly says **[TUNE]:SAVE**.

| 1.3K V3 · Before the shortcut | 1.3K V3 · Timer trim visible |
|---|---|
| ![1.3K V3 · Before the shortcut](hidden-lcd/07-manual.png) | ![1.3K V3 · Timer trim visible](hidden-lcd/07-trim.png) |

| 2K · May 2011 | 2K · June 2026 |
|---|---|
| ![2K · May 2011](hidden-lcd/24-trim.png) | ![2K · June 2026](hidden-lcd/05-trim.png) |

<details>
<summary>Compare 1.5K and Taurus, and see a coarse capacitor change</summary>

| 1.5K V3 · June 2026 | Taurus · June 2026 |
|---|---|
| ![1.5K V3 · June 2026](hidden-lcd/08b-trim.png) | ![Taurus · June 2026](hidden-lcd/06-trim.png) |

On a separate virtual board with an active tuning memory, POWER + C+ changed the working capacitance from 1320.0 to 1445.0 pF. The 50-code step is not 50 pF. Neither screen indicates a save.

| 1.3K V3 · Before coarse step | 1.3K V3 · After coarse step |
|---|---|
| ![1.3K V3 · Before coarse step](hidden-lcd/07-lc.png) | ![1.3K V3 · After coarse step](hidden-lcd/07-coarse.png) |

</details>

### Long presses

> [!WARNING]
> **OPERATE can replace the values labelled FACTORY DEFAULTS.** On DISPLAY SETTINGS, all 21 tested 1.3K-FA, 1.5K-FA and Taurus packages saved the current contrast and backlight without confirmation. A single remote OPERATE command also did this. Never use OPERATE as a generic escape key.

On a **disposable virtual board**, open SET → DISPLAY SETTINGS in standby. The June 2026 1.3K screen lists INPUT and SET. There is no OPERATE legend. A short panel tap did nothing. Holding OPERATE displayed the message below and returned to the editor.

![June 1.3K display settings before holding OPERATE](hidden-lcd/07-idle-lcd.png)

![June 1.3K storing the two LCD defaults](hidden-lcd/07-action-lcd.png)

On all four 2K-FA packages the editor ignored OPERATE. The June 2026 2K screen at the same time in the hold illustrates why the appearance of the page alone cannot identify this function.

![June 2K display settings during the same hold](hidden-lcd/05-action-lcd.png)

The two stores affect future LCD resets through INPUT and DISPLAY + INPUT. No service marker write appeared in those OPERATE trials. Changing the sliders already writes the active settings. Keep an independent record of both pairs of values before any experiment.

See the [25-build long-press study](LONG-PRESSES.md) for the EEPROM addresses, additional DISPLAY delays in SET, the ICOM screens and the 2015 voltage-page SET exception.

### Technical log and sound controls

1. Check **log_detail** for the exact filename in the [build table](keys-builds.csv). On the 13 rows marked **POWER + C- first**, hold **POWER + C−** in STANDBY to arm a temporary flag. Ten builds allow direct access. The 2011 2K and 2015 1.3K lack the extensions.
2. From STANDBY use SET → ALARMS LOG. Press DISPLAY to toggle technical details. Startup Lab 0.14.1 automatically holds the key for the required interval. From the ordinary log view CAT toggles CARRIERS IN MAX on 20 builds. OPERATE toggles a band-switch counter on 18. Turn off a previous heading if it obscures another. Check **log_CAT** and **log_OPERATE** for the actual labels.
3. On extended log pages **DISPLAY + L+** forces the displayed count to ten in RAM. The extra entries can be empty. **Avoid the reset combinations below.**
4. For sound selection start separately in STANDBY and use CAT → CAT. Confirm SYSTEM INFO or its marked title before interpreting any shortcut. The **system_info_audio** column lists the recognized pairs for each build. June standard V3 uses **DISPLAY + L−**. Other builds use **DISPLAY + C+**, **OFF + C−**, both alternatives or neither. The LCD can remain unchanged.

#### What the log headings mean

The counter headings can appear even when the fault buffer is empty. The September 2020 1.3K labels hot switching in OPERATE. The June 2026 build names improper switching with CAT NONE.

| 1.3K V3 · Ordinary log | 1.3K V3 · CAT counter |
|---|---|
| ![1.3K V3 · Ordinary log](hidden-lcd/07-log.png) | ![1.3K V3 · CAT counter](hidden-lcd/07-carrier.png) |

| 1.3K · September 2020 D | 1.3K V3 · June 2026 |
|---|---|
| ![1.3K · September 2020 D](hidden-lcd/12-switch.png) | ![1.3K V3 · June 2026](hidden-lcd/07-switch.png) |

**Empty slots can look like faults.** Both boards below started with empty logs. DISPLAY + L+ forced ten slots into view. Neither the record count nor GENERAL FAILURE here establishes that a real fault occurred.

| 1.3K V3 · Forced empty slots | 2K · Forced empty slots |
|---|---|
| ![1.3K V3 · Forced empty slots](hidden-lcd/07-forced.png) | ![2K · Forced empty slots](hidden-lcd/05-forced.png) |

#### Technical records

**Startup Lab 0.14.1 reproduces the technical screen on all 23 builds that support it.** The earlier test released DISPLAY too soon. The firmware changes its key timing on the alarm page. See the [timing analysis and panel instructions](ALARM-LOG.md).

These paired PIC32 captures use a virtual drive fault. The firmware recorded INPUT OVERDRIVING itself. No history count was forced. Each trial started with a zero operating-time counter.

| June 2026 1.3K V3 · Ordinary entry | Same record after DISPLAY |
|---|---|
| ![Input overdriving in the ordinary log](hidden-lcd/07-paired-log.png) | ![Technical view with OP Time and encoded record](hidden-lcd/07-paired-long.png) |

| September 2020 1.3K D · Temperature field | June 2026 2K · No temperature field |
|---|---|
| ![1.3K AFTER format](hidden-lcd/12-paired-long.png) | ![2K AFTER format](hidden-lcd/05-paired-long.png) |

<details>
<summary>Earlier Menu Lab packet comparisons and the sound selector</summary>

These earlier Menu Lab captures use synthetic slots and zeroed data. Their field layouts can be compared with the paired examples above. The values come from different test inputs.

| 1.3K · September 2020 · AFTER format | 1.3K V3 · June 2026 · Time ranges |
|---|---|
| ![1.3K · September 2020 · AFTER format](hidden-lcd/12-packet.png) | ![1.3K V3 · June 2026 · Time ranges](hidden-lcd/07-packet.png) |


| 2K · June 2026 · AFTER format | 1.3K V3 · SYSTEM INFO after sound shortcut |
|---|---|
| ![2K · June 2026 · AFTER format](hidden-lcd/05-packet.png) | ![1.3K V3 · SYSTEM INFO after sound shortcut](hidden-lcd/07-sound.png) |

The 2K example omits the T field shown on the smaller models. The June 1.3K SYSTEM INFO frame was identical before and after DISPLAY + L−. There is no separate sound-selection screen in this trial.

</details>

### Destructive and page-dependent combinations

> [!WARNING]
> These combinations identify the causes of recorded changes. There may be no confirmation. The temporary log-detail flag is **not required** for the hidden maintenance operation in the [paired maintenance tests](cal_log.py).

| Screen required | Virtual contacts | Observed effect |
|---|---|---|
| ALARMS LOG | TUNE + OPERATE | Ordinary CLEAR HISTORY. Preserves the tested marker but writes history and housekeeping. |
| Extended ALARMS LOG | OFF + ANT | **Rewrites calibration**, clears history fields and removes the service marker on 23 builds. |
| SET → CONFIG on 19 builds, SET → BANK on July 2018 1.3K, or SET → FAN NOISE on the three later 2K builds | OFF + ANT | Clears operating time. Confirm the **time_reset_menu** column for that firmware. |
| OPERATE → DISPLAY voltage page on July 2018 1.3K or July 2019 1.5K | OFF + ANT | Toggles a volatile frequency-processing inhibit. No persistent write observed. |
| STANDBY | OFF + INPUT | Factory reset. Can erase tuning memories. |
| STANDBY on July 2018 1.3K only | OFF + C− | Resets 33 power calibration cells despite the familiar factory-defaults message. |
| Normal key input accepted, including outside display setup | DISPLAY + INPUT | Writes the active LCD parameters to EEPROM. |


#### Maintenance and reset messages

**Do not wait for a confirmation dialog.** These LCD messages appeared while the virtual operation was underway. The hidden log action progressed from ERASING EEPROM LOG to STORING DATA. The latter message gives no indication of which calibration fields were written.

| 1.3K V3 · Hidden log maintenance | 1.3K V3 · Later in the same operation |
|---|---|
| ![1.3K V3 · Hidden log maintenance](hidden-lcd/07-maintenance.png) | ![1.3K V3 · Later in the same operation](hidden-lcd/07-maintenance-end.png) |

The two reset operations below have the same headline. The June factory reset erased tuning memories. The July 2018 alternate reset targeted 33 power cells. The words on the screen cannot identify the write range.

| June 2026 · OFF + INPUT | July 2018 · OFF + C− |
|---|---|
| ![June 2026 · OFF + INPUT](hidden-lcd/07-reset.png) | ![July 2018 · OFF + C−](hidden-lcd/09-alternate.png) |

<details>
<summary>Operating-time reset locations and controls without a dedicated screen</summary>

The three operating-time shortcuts start on different ordinary settings pages. The screenshots show the pages **before** the action. The fourth image shows the voltage page where OFF + ANT instead toggled a frequency-processing flag.

| 1.3K V3 · CONFIG | July 2018 1.3K · BANK |
|---|---|
| ![1.3K V3 · CONFIG](hidden-lcd/07-time.png) | ![July 2018 1.3K · BANK](hidden-lcd/09-time.png) |

| June 2026 2K · FAN NOISE | July 2018 1.3K · Voltage page |
|---|---|
| ![June 2026 2K · FAN NOISE](hidden-lcd/05-time.png) | ![July 2018 1.3K · Voltage page](hidden-lcd/09-inhibit.png) |

The July 2018 voltage frame matched its pre-toggle image exactly. The June 1.3K LCD restore also left the captured pixels unchanged. An unchanged screen cannot establish that no write occurred.

| After DISPLAY + INPUT in standby | Ordinary history clear on an empty log |
|---|---|
| ![After DISPLAY + INPUT in standby](hidden-lcd/07-lcd.png) | ![Ordinary history clear on an empty log](hidden-lcd/07-ordinary.png) |

</details>

## Why reset and history clearing cannot undo a service change

* **Factory defaults** preserved the tested calibration and service marker. They can erase antenna assignments and tuning memories without restoring factory calibration.
* **Ordinary CLEAR HISTORY** wrote history and housekeeping data. It preserved the service marker on all 23 marked builds.
* **Hidden ALARMS LOG maintenance** cleared the marker on those 23 builds and also wrote working calibration back to EEPROM. This can convert fallback values into stored settings. No marker-only operation was identified. A disappearing star cannot establish that the original calibration has been restored.

Compare [ordinary and hidden write sets](cal-clearing.csv) and [reset ranges](service-reset.csv). Restoring a displayed value cannot reliably reconstruct the original EEPROM bytes or all dependent settings.

## Inspect without entering the editor

1. Look up the exact filename in the [build table](keys-builds.csv). Use the [screen and shortcut index](keys-index.csv) to distinguish the initial action from follow-up writes.
2. Read the [recorded LCD screens](service-steps.csv). Compare the write count, touched addresses and changed addresses. A store of the existing value still counts as a write.
3. In Startup Lab use **Memory → Calibration inspector (read only)**. For an existing private image choose **Inspect EEPROM copy** with the matching profile. This avoids booting the image and any startup writeback. The inspector does not read a connected amplifier.
4. For a virtual experiment, keep an untouched baseline and compare a disposable copy before and after the action and again after restart. Check the marker and individual calibration fields separately. Keep unit-specific data private.

[Complete key map](KEYS.md) · [Service and reset study](SERVICE.md) · [Calibration data flow](CALIBRATION.md) · [Recovery limitations](RECOVERY.md) · [Startup Lab guide](GUIDE.md)
