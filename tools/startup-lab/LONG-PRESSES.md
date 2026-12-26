# DISPLAY, OPERATE and SET long presses

[Illustrated shortcuts](UNDOCUMENTED.md#long-presses) · [Per-build results](holds.csv) · [Paired CPU traces](hold-results.jsonl) · [Alarm log](ALARM-LOG.md)

> [!WARNING]
> A single remote OPERATE on DISPLAY SETTINGS can overwrite both stored LCD defaults. The page does not advertise the function or ask for confirmation. Use the recorded results or disposable virtual boards only. Never send OPERATE to identify the current screen.

## What changed our understanding

**The “factory” LCD levels are programmable** in every sampled 1.3K-FA, 1.5K-FA and Taurus package. In standby we used SET → DISPLAY SETTINGS. Tapping the simulated OPERATE contact for 125 ticks produced no event. With the contact held for 1,250 ticks, the application received one OPERATE event 510–550 ticks after closure. It saved both current levels, displayed **STORING DATA!** and returned to the editor. The write happened while the key was down, before release. There was no service marker write in these trials.

![June 2026 1.3K during the hold](hidden-lcd/07-action-lcd.png)

| EEPROM address | Meaning on the 21 smaller-model packages | What writes it |
|---|---|---|
| `0x7FFF` | Active backlight | L− / L+ in this editor, or recall |
| `0x8000` | Active contrast | C− / C+ in this editor, or recall |
| `0x8001` | Saved contrast | OPERATE in this editor |
| `0x8002` | Saved backlight | OPERATE in this editor |

**The byte order reverses.** The dual-CPU fixture started with active levels 14 and 98 and saved values 99 and 27, in address order, all decimal. L+ then C+ changed the active pair to 15 and 99. A held OPERATE wrote 99 over 99 and 15 over 27. A byte comparison alone would miss the first write. The separate virtual USB test sent one `0D` in the same editor with no slider adjustments. It wrote 98 and 14. Software must check the page even if the operator has made no edits.

In Menu Lab we saved backlight 9 and contrast 111, created a fresh CPU with the same virtual EEPROM and changed the active pair to 8 and 110. INPUT restored 9 and 111. We repeated the test independently with DISPLAY + INPUT and got the same result. In the June 1.3K paired run, L− and C− followed by INPUT also recalled the just-saved 15 and 99. **The old defaults cannot be recovered by pressing INPUT after the overwrite.** Preserve all four original bytes separately when evaluating backup coverage.

The four 2K-FA builds admitted OPERATE without delay and ignored it in this editor. Neither panel nor virtual USB wrote the pair. Recall used fixed backlight 16 and contrast 113 on both August 2020 builds and June 2026, or 16 and 108 on May 2011. Do not infer a matching EEPROM layout from the similar display.

## Other timing rules

| Screen and path in the emulator | Packages | Result |
|---|---:|---|
| Standby → DISPLAY → OPERATE → SET, each held separately | 25 | Each key delivered one ordinary event. No extra event on release or EEPROM write. SET here was tested on the ordinary operating display. |
| Standby → SET, then DISPLAY on SETUP OPTIONS | 7 | Short DISPLAY stayed in setup. Holding DISPLAY returned to standby. On the other 18 the short press already exited, so the following hold was in standby. |
| SET → ALARMS LOG → DISPLAY | 25 | All require sustained physical contact. The [technical view](ALARM-LOG.md) exists on 23 with the appropriate access conditions. The 2015 1.3K and 2011 2K exit instead. |
| SET → CAT → ICOM → SET CIV ADDRESS on input 1 | 13 | OPERATE required a hold but produced no visible action or write. Menu Lab also found this delay flag still set on the following baud page and no OPERATE write there. **SET to advance can itself write the CI-V address.** |
| Standby → OPERATE → DISPLAY → V PA | 1 | Only `14_10_15_A_15s.pk2` set the SET delay bit here. A tap produced no event. At tick 1,010 the held key delivered SET. The page stayed on V PA and there was no write. |

The seven builds delaying DISPLAY from SETUP OPTIONS are all four 2K packages, `14_10_15_A_15s.pk2`, `31_07_18_C_15s.pk2` and `29_07_19_A.pk3`. Child pages can inherit the flag. A delay does not guarantee that DISPLAY cancels an edit. The longer DISPLAY countdown (1,000) applies to July 2018 and the three later 2K packages. All other delayed DISPLAY cases use 500.

The virtual USB log trials also used one DISPLAY command (`0C`) after entering ALARMS LOG. On the 13 gated packages we first armed access using the virtual POWER + C− contacts in standby. A single command showed **OP Time** on all 23 supported packages and exited on the other two. No writes occurred during the command. This experiment does not establish a serial equivalent for arming the log.

## How the firmware distinguishes these holds

The contact scanner changes the upper bits of the raw key. A countdown precedes delivery. Only the low six bits plus the keyboard event bit reach the handler. These three keys have no distinct second long-press event in the tested paths. The virtual serial receiver delivers the decoded event directly. Repeating a serial command can cause multiple actions.

| Key | Ordinary raw | Delayed raw | Delivered event |
|---|---|---|---|
| DISPLAY | `0C` | `4C` or `8C` | `10C` |
| OPERATE | `0D` | `4D` | `10D` |
| SET | `11` | `91` | `111` |

On the smaller models flag bits 0, 1 and 2 delay DISPLAY, OPERATE and SET respectively. On 2K any nonzero tested flag delays DISPLAY alone. Of 21 scanners supporting delayed SET, only one application had an identified direct store enabling that bit. In the 2015 image, +AF28 sets it and the V PA jump table at +16540 sends SET to the common exit at +F254.

For `08_06_26_A_V3.pk2` the flag is CPU1 RAM `02B5`. +E748 (LCD editor) and +FD58 (CI-V address) OR in 2. +11F68 (log) writes 1. +4B88 reads the flag and +4D28 strips the timing bits. The LCD editor writes the defaults at +15850 through +15864. The CI-V handler at +10114 has no OPERATE action. Offsets are relative to `0x9D000000`.

## Reproduce offline

Run from this directory using the Startup Lab dependencies and a Menu Lab folder containing your own matching firmware. No serial device, RF, amplifier or bootloader is involved.

```text
python hold_scan.py ../menu-lab holds-local.csv
python hold_trials.py ../menu-lab trials --workers 6
python hold_trials.py --verify
python alarm_trials.py --verify
```

* [Scanner and persistence test](hold_scan.py) runs each application's scanner for three contacts and all eight low-bit flag combinations (600 calls). The CSV records direct GP-relative byte stores and the measured flags on selected pages. The two `lcd_8001_refs_hex` entries identify the address loads for recall and storage. Raw columns give DISPLAY, OPERATE and SET in that order. Forced flag combinations test scanner capability. Only observed page settings establish use. A dash means the probe did not encounter that field.
* [Dual-CPU trials](hold_trials.py) start from fresh boards, monitor the event dispatcher and log EEPROM transactions, including equal-value writes. The JSON lines give the package, experiment and ordered steps. Each step includes decimal contact ID, hold ticks (zero for virtual USB), pre-press flag, event time relative to the press with hexadecimal event code, writes as address / old / new and final LCD text. The display run also saves the LCD before and 900 ticks into the hold. The GUI retains ordinary short OPERATE and SET taps. Scripts must request an explicit hold to reproduce the write.
* The verification switches check the committed records without firmware. The 25 packages include separate June standard pk2 and pk3 files with identical application bytes. The 1K-FA is excluded. Times are simulator ticks. This study covers the application key scanner and the listed states. It cannot exclude unrelated startup checks, indirect writes or other hardware-specific paths.
