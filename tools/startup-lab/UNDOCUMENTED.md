# Undocumented functions and hidden menus

> [!WARNING]
> **On 23 of 25 tested firmware packages, accepting the hidden settings warning with YES and SAVE wrote a persistent flag before the first adjustment.** Some editors can also write calibration immediately, without displaying a warning. Do not try these shortcuts on a working amplifier. Use the recorded screens below or a disposable virtual board.

These observations come from paired PIC32 application tests in Startup Lab. They cover 1.3K-FA, 1.5K-FA, Taurus and 2K-FA packages. The 1K-FA uses different firmware and is outside this study. The key combinations below identify virtual contacts in the recorded experiments. They are not operating instructions from SPE.

**If you encounter a hidden page unexpectedly on an amplifier**, avoid further adjustments. Do not assume DISPLAY cancels, OFF discards changes or SAVE is harmless. Record the exact screen, model and firmware version. Consult SPE or a qualified service technician before proceeding. Do not attempt to remove a marker by clearing history or resetting the unit.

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

A standby title such as **EXPERT 1.3K-FA *** can indicate a stored service marker. The June standard V3 SYSTEM INFO screen can also show **Calibration Invalidated**. On a subsequent visit the warning may be skipped. The marker records a state, with no demonstrated timestamp, operator identity or list of changed values.

| Tested application group | Packages | EEPROM marker |
|---|---:|---|
| Prompted 1.3K, standard 1.5K and Taurus | 20 | 0x00B1 |
| August 2020 2K, A and D | 2 | 0x00AD |
| June 2026 2K | 1 | 0x00B0 |
| October 2015 1.3K and May 2011 2K | 2 | Direct main editor access. No equivalent persistent marker observed. |

**A star does not prove that a coefficient changed. A missing star does not prove that calibration is original.** In four additional virtual trials even 0x00 produced the marked state. On three later 2K builds, a standby shortcut armed the editor in RAM and subsequent adjustments wrote calibration while leaving the marker unchanged. See the [per-build gates](cal-gates.csv), [cold-start observations](CALIBRATION.md#entry-confirmation-and-exit) and [2K trials](keys-two.jsonl).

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

The virtual warning trial held **DISPLAY + C+** for 1,180 simulator ticks. This was a successful test interval, not a measured minimum for a physical switch. See the [recorded trial sequence](cal_pair.py).

**At the warning, starting from the initial NO selection**

* **Decline** with LEFT → SET only if the screen still shows NO and LEFT highlights SAVE with EXIT WITHOUT CHANGES. This exit was verified on [four packages](cal-no.jsonl) only, namely July 2018 1.3K and June 2026 1.3K V3, Taurus and 2K. If the screen differs, stop the virtual trial and discard the copy.
* **Acceptance test on a disposable copy only.** RIGHT → SET selects YES. RIGHT → SET again confirms SAVE. **That last SET writes the marker**, even if you leave every number untouched. The two oldest direct-entry builds and already marked boards can skip this prompt. Never send this sequence blindly.

### Other meanings of DISPLAY + C+

| Starting condition | Virtual sequence | Result and risk |
|---|---|---|
| STANDBY, 21 smaller packages including Taurus | **DISPLAY + C+** → assert simulated PTT 1 | The standby meter shows XCTR_MUL. LEFT or RIGHT writes the band-specific coefficient. Release simulated PTT after observing the screen. |
| STANDBY, August 2020 A/D or June 2026 2K | **DISPLAY + C+** → OPERATE | Opens POWER_IN SETUP through a RAM flag. **Edits can persist without the warning or a marker change.** The 2011 2K lacked this shortcut. |
| STANDBY, same three later 2K builds | OPERATE → DISPLAY → DISPLAY → verify MEASUREMENTS REPORT → **DISPLAY + C+** | Changes a service flag and output mask. No EEPROM write in the report trial. Electrical consequences remain unknown. |
| STANDBY, all 25 packages | SET → MANUAL TUNE → **DISPLAY + C+** | Reveals a signed timer trim such as [+003]. Both arrows write immediately. DISPLAY exited the tested editor. |
| MANUAL TUNE, active ATU with a usable working network | Hold POWER with C± or L±, or CAT with C± or L± | POWER changes C by 50 or L by 10. CAT changes C by 10 or L by 5. These are working codes. BYPASS can prevent the change. |

### Technical log and sound controls

1. Check **log_detail** for the exact filename in the [build table](keys-builds.csv). On the 13 rows marked **POWER + C- first**, hold **POWER + C−** in STANDBY to arm a temporary flag. Ten builds allow direct access. The 2011 2K and 2015 1.3K lack the extensions.
2. From STANDBY use SET → ALARMS LOG. DISPLAY toggles technical details. From the ordinary log view CAT toggles CARRIERS IN MAX on 20 builds. OPERATE toggles a band-switch counter on 18. Turn off a previous heading if it obscures another. Check **log_CAT** and **log_OPERATE** for the actual labels.
3. On extended log pages **DISPLAY + L+** forces the displayed count to ten in RAM. The extra entries can be empty. **Avoid the reset combinations below.**
4. For sound selection start separately in STANDBY and use CAT → CAT. Confirm SYSTEM INFO or its marked title before interpreting any shortcut. The **system_info_audio** column lists the recognized pairs for each build. June standard V3 uses **DISPLAY + L−**. Other builds use **DISPLAY + C+**, **OFF + C−**, both alternatives or neither. The LCD can remain unchanged.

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
