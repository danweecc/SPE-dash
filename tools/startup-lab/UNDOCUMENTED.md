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

## Which functions can change stored data?

| Virtual screen and shortcut | Observed behavior | Risk |
|---|---|---|
| OPERATE main or voltage page, DISPLAY + C+ | Opens power, current or voltage calibration where supported | **Persistent.** Acceptance can mark the unit. Adjustments can alter drive or measurement scaling immediately. |
| STANDBY, DISPLAY + C+ | Arms the band-specific XCTR_MUL input detector editor on smaller models, or service access on three later 2K builds | **Immediate edits.** Returning to the displayed starting number may replace an erased byte with an explicit default. |
| SET → MANUAL TUNE, DISPLAY + C+ | Shows signed timer correction on all 25 packages | **Persistent and independent of the service marker.** Arrow presses wrote 0x80D9. This affects frequency measurement. |
| MANUAL TUNE, POWER or CAT with L± or C± | Coarse steps in working L/C codes | No EEPROM requests in 200 isolated edits. A later tuning save can overwrite the selected memory. |
| ALARMS LOG, technical views | Can expose operating time, MAX carrier history or improper band-switch records | Model-dependent. A forced count can show empty slots as apparent events. Do not interpret them as ten confirmed faults. |
| SYSTEM INFO, build-specific sound shortcuts | Selects a buzzer sequence | No dedicated EEPROM write observed in the tested handler. Identical keys on another page may edit calibration. |
| DISPLAY + INPUT | Restores LCD parameters | **Writes EEPROM** on all 25 builds, even though it concerns the display. |
| OFF + ANT | Depends on the page and revision | **High risk.** Can rewrite calibration, reset operating time or temporarily inhibit frequency processing. |
| STANDBY, OFF + INPUT | Restores factory defaults | **Destructive.** Erased upper ATU memory on 24 packages and selected settings on all 25. |

### Why reset and history clearing cannot undo a service change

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
