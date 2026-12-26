# Keys held during application startup

[Undocumented functions](UNDOCUMENTED.md) · [Boot timeline and EEPROM summary](boot-summary.csv) · [All paired runs](boot-cases.csv) · [Timing and power controls](boot-controls.csv) · [Every two-key result](boot-pairs.csv)

> [!WARNING]
> **Start with every panel key released.** A stuck contact can queue a factory reset, change antenna assignments, enter OPERATE or arm calibration before the standby screen appears. Releasing the keys during the splash screen may be too late. These are offline experiments for disposable virtual boards. Do not reproduce them on equipment.

## What the application does

We found **no separate power-up menu, firmware recovery command or unique startup key decoder** in the 25 tested application pairs. There is an important practical difference from an ordinary key press. The keypad starts scanning early, queues events and can accumulate repeats while the applications are still starting up. The ordinary dispatcher then processes them. A normal-looking standby screen does not establish that all optional modes are inactive.

The tests begin at the application entry points of both PIC32s. They do not execute an original bootloader or model every signal during a physical power ramp. They cannot rule out keys checked in missing code, other hardware revisions, a particular fault state or staggered sequences. The 1K-FA behavioral model is excluded.

### June 2026 1.3K-FA example

| Simulator tick | Observation from separate cold starts |
|---:|---|
| 45 | First CPU1 keypad column read |
| 70 | Decodes the stable contact pattern |
| 80 | SET is queued. Releasing it at 180 still opens setup later. |
| 581 | A repeatable key such as BAND+ queues its first repeat, then repeats every 125 ticks in this trace. |
| 850 | Releasing INPUT + OFF at this point prevented reset in the short control. |
| 1,070 | INPUT + OFF reaches the queue if still held. |
| 1,150 | Releasing that chord now still leads to all 65,628 reset stores. |
| 1,564.5 | First pass through the main event dispatcher. A queued SET opens SETUP OPTIONS. |
| 1,565.5 | The queued reset is dispatched in its separate run. |

Across the 25 packages the first column read ranged from 24 to 45 ticks and the first dispatch from 1,340.5 to 1,564.5. These are **model times**, unsuitable as physical key-release deadlines.

## Effects of the held keys

All actions below describe emulator observations with simultaneous contacts from application reset. EEPROM addresses and byte values use hexadecimal. Counts are decimal. The write column excludes the matched no-key initialization sequence. An observed zero only covers the test window and selected state.

| Contacts | Observed effect | Additional EEPROM stores |
|---|---|---|
| INPUT + OFF | Factory reset on all 25 without a confirmation step | See exact ranges below. Includes the upper tuning region on 24 packages. |
| C− + OFF | July 2018 1.3K only, alternate reset. On May 2011 2K it decodes as OFF. | July 2018 writes FF to 805F–807F, 33 bytes in the calibration region. |
| INPUT + DISPLAY | Recalls the LCD defaults | 7FFF and 8000 on every build. [Defaults can themselves be changed](LONG-PRESSES.md). |
| ANT | Rewrites the active antenna assignment table even when the visible antenna appears unchanged | 1.3K writes 8100–8117 (24 stores). 1.5K, Taurus and later 2K write 8100–8115 (22). May 2011 2K writes 8001–8014 (20). |
| OFF | Depends on the remote-hold input. The default simulation reported CAN'T SWITCH-OFF. With the schematic remote sense released the application saves and shuts down. | No additional writes on refusal. [Local shutdown transactions](boot-controls.csv) include unchanged values. |
| DISPLAY + C+ | Can arm a calibration path in RAM. See captures below. | No direct write. Later edits can write without confirmation. |
| POWER + C− | Can arm detailed alarm access. On June 1.3K a brief startup hold followed by ordinary log navigation exposed OP Time. | No direct write in the trials. |
| ANT + OFF | Does not invoke the alarm-page clear from standby. The 2011 2K and 2015 1.3K decode this pair as OFF. | Treat those aliases like OFF. |
| TUNE + OPERATE | Does not invoke the alarm-page history clear from standby | No additional stores. |
| OPERATE, SET, CAT, DISPLAY | Ordinary operating or information screens. OPERATE can leave standby. | No immediate store in these runs. |
| INPUT, POWER, BAND±, TUNE, L±, C±, arrows and remaining decoded pairs | Ordinary standby processing, including repeated events. TUNE can report ATU BYPASS with the synthetic assignment. | No additional stores in the observation window. Later shutdown can save state. |

### Reset ranges and model identity

Every reset transaction in the main factory-reset runs stored FF. The [summary](boot-summary.csv) gives inclusive address ranges for each package, kept separate from its startup housekeeping. In the 24 builds from 2015 onward this included **10000–1FFFF**, all 65,536 bytes, plus selected settings and assignment data. The May 2011 2K touched only 59 addresses and did not write that upper region. Do not interpret a factory reset as a calibration backup or a full memory erase.

**The model selected by the application matters.** With a 1.5K identity all seven standard pk3 packages skipped **80B1, 8116–8117 and 812E–812F** compared with the older [erased-identity fixture](service-reset.csv). The gap also occurs on Taurus. The two June standard images share application bytes. The 1.3K fixture reset 65,628 locations and the 1.5K fixture reset 65,623. The distinction between 80B1 and the service byte 00B1 is important.

Two controls isolate the effect. Repeating the startup chord with erased identity reproduced the original pk3 reset ranges. Waiting until standby before applying the chord with the 1.5K identity reproduced the new ranges. The five-byte difference follows the selected profile. No identity was changed on equipment.

### Calibration can be armed invisibly

These additional [paired tests](boot_gates.py) held DISPLAY + C+ from tick zero and released it at 1,150. The screen showed standby at 1,950. The captures are at tick 2,400 after a separate virtual input. No adjustment key was used. No extra EEPROM store was observed through capture.

**June 1.3K-FA** after simulated PTT. The standby detector adjustment appears as XCTR_MUL.

![1.3K standby detector field](hidden-lcd/07-gate.png)

**June 2K-FA** after OPERATE. POWER_IN SETUP appears directly. This is a different trigger from the preceding example.

![2K power input setup](hidden-lcd/05-gate.png)

**May 2011 2K-FA** after simulated PTT. The ordinary standby meter has no XCTR_MUL field in this trial.

![2011 ordinary standby meter](hidden-lcd/24-gate.png)

See [calibration entry paths](KEYS.md#calibration-has-several-entry-paths) for follow-up effects and marker limitations. A power cycle that processes a held contact can arm the same function again.
## How to read the evidence

* [Decoder paths](boot-paths.csv) give CPU1 offsets in hex relative to 9D000000. In each image the direct PORTB column load is in one reader. Its five direct calls belong to the same scanning routine. We found one direct call to the decoder and one consumer of the event queue via its filter. CPU2 did not have the matching direct PORTB load. This search alone cannot exclude indirect access.
* In the June standard image the read at +48E8 extracts RB10–RB14. The scanner calls the decoder at +4C94, then sends events through +4D2C and +4DE8 to +1818. The filter at +8EB8 calls +1884 to pop an event. +188C8 calls the filter just before dispatch at +188D0.
* [All raw outputs](boot-masks.csv) count 131,072 stable contact subsets per build, including no contacts. This is 3,276,800 scanner evaluations across 25 packages. [Two-key lookup](boot-pairs.csv) gives raw hex by package. Look up a code within that same build. For instance, OFF is 4A on five 2020–21 packages and 8A on the others. These select 500 and 1,000 counts respectively. No extra code required three contacts. **512 patterns per package** produced A0, the factory reset code. On the June 1.3K even adding L− to INPUT + OFF produced the same full erase. No electrical ghosting model is assumed.
* Raw zero includes the idle matrix and unrecognized patterns. INPUT + BAND− gave zero in the decoder and no additional write in the three startup controls. This does not make arbitrary combinations safe. The 2011 2K treats C− + OFF as OFF. Both that build and the 2015 1.3K treat ANT + OFF as OFF.
* [872 primary runs](boot-cases.csv) comprise 25 no-key boots, 425 single keys and 422 recognized pairs. They cover one representative per nonzero scanner result. The application started with contacts already closed. The normal hold ended at 1,650 ticks and observation at 2,100. SET was held to 2,750 and observed to 3,050. No-key controls ran to 3,050 and the factory-reset runs to 5,400. Of the 847 non-idle runs, 400 delivered ten events each and 447 delivered one each. The CSV lists individual queue and delivery times. The LCD column is a text summary with custom graphics abbreviated.
* [Startup values](boot-summary.csv) include initialization on erased virtual memory. Taurus uses decimal identity 61. Standard 1.5K uses 46 on January 2024 and June 2026, 25 on the others. No-key initialization wrote 0–13 bytes depending on profile. The comparison checked the same ordered writes, times and values in each corresponding contact trial before counting additional writes. A value field such as 80A1=FF>FF is a store even when the byte is unchanged. The factory reset rows compress contiguous FF writes into inclusive ranges.
* [49 controls](boot-controls.csv) count writes after tick 1,200. The local OFF trials enable the schematic remote-sense model with the line released, while the default board reports power held. All 25 local trials powered down with 93–134 EEPROM stores. The controls labelled blank and late repeat the standard pk3 resets with erased identity or a post-start key press at tick 1,950. The access trial uses the simulated serial receiver after the initial key release. No physical connections are opened.

## Reproduce offline

Run from Startup Lab with the Python dependencies installed and a Menu Lab folder containing your own matching firmware. Use separate empty result directories. The first command refreshes the scanner tables. The full matrix is CPU intensive. Reduce the worker count as needed.

```text
python boot_paths.py ../menu-lab
python boot_matrix.py ../menu-lab runs --workers 6
python boot_controls.py ../menu-lab controls
python boot_gates.py ../menu-lab gates
python boot_report.py runs controls
```

The report checks event identity and counts, startup writes, additional stores and reset comparisons before regenerating the CSV files. Only the gate tests produce LCD images. The illustrations use nearest-neighbor 3× enlargement.
