# Timer-driven guest firmware and switching regression

[RF timing table](switching-28.csv) · [Standby antenna timing](antenna-28.csv) · [RF traces](switching-28.jsonl) · [Standby traces](antenna-28.jsonl) · [Previous switching study](SWITCH-CONTROL.md)

These are virtual milliseconds and sampled output commands. No real amplifier was attached. None of these values establish a safe hardware switching delay, RF extinction time or relay settling time.

## Independent timer execution

Run `python guest.py` without any vendor package. Each application initializes its own stack, SPI2, vector base, IPC0 priority, IEC0, Count, Compare and interrupt enable. A match every 18,000 simulated Count units takes vector 0. The handler clears IFS0, schedules its next match from the current Count, selects its transmit or receive phase and returns with ERET. Two interrupts make one nominal millisecond. The host advances time to the next event. The guest chooses the routines and enables the interrupt.

Both processors exchange a role and a 16-bit sequence number. RAM offsets 100, 104, 108, 10C, 110 and 114 hex hold the tick, last word, match bit, phase, good streak and supervision state. One bad sample sets lost. Three consecutive good samples qualify the link. This is an original test policy. It never enables a PA. The LCD sign shows the current sample. The reported supervision state can still be checking while the sign is positive.

| Tick | LCD | State on both processors |
|---|---|---|
| 1 | PIC32 LINK + | Checking |
| 3 | PIC32 LINK + | Ready |
| 40 | PIC32 LINK - | Lost |
| 60 | PIC32 LINK + | Checking |
| 62 | PIC32 LINK + | Ready |

The pair uses the existing Chip interrupt dispatcher and simulated CP0 instructions, with virtual register context restoration. Idle time is skipped. SPI words travel through a direct simulated queue and the LCD through the PMP model. This exercises timer configuration, priority masking, exception return, counter wrap, bad words and interrupted virtual installation. It leaves physical reset, oscillator startup, autonomous peripheral clocking, nested exceptions, the vendor updater and actual bootloader recovery unverified.

## Switching with no CAT messages

The 28 packages use the catalogue IDs. This fixture leaves ICOM selected and sends no CAT traffic. After startup and OPERATE, key PTT, inject 7140 kHz, step to 7160, return to 7140, step to 14200, return to 7140 and release. Two ANT presses follow. The RF input is synthetic with fixed forward ADC counts. The applications operate the frequency counter. The LCD confirmed 40 m → 20 m → 40 m on every build.

The scope records M22A (CPU1 expander 0x22 low byte) and M21_index (0x21 bits 10–12). The six 2K images changed the latter at the interband step. The other 22 changed M22A. P21A and P21B are the CPU2 expander 0x21 bytes. Use the raw data to inspect changes in the same sampling interval. Within-slice ordering is unknown. The reference combines two captures aligned by phase and sample timestamp. All shared channels, SPI counts and final LCD lines matched over 252 phases. IDs 7, 25, 26 and 27 also matched in independent captures with both filter channels enabled together.

### What changed between releases

| 7140 to 14200 kHz | RF1 high interval | Filter changes | L then C | RF0 high interval |
|---|---|---|---|---|
| January 2024 1.5K V3 | 91.5–171.5 | 274, 295 | 295.5, 296 | 92–427 |
| June 2026 1.3K V3 | 91.5–336.5 | 274, 295 | 295.5, 296 | 92–427 |
| June 2026 1K Taurus | 91.5–336.5 | 274, 295 | 295.5, 296 | 92–427 |
| March 2016 and October 2017 2K | 91.5–192 | 112 | 145, 156 | No full pulse |

For the upward band step RF1 rose before and fell after all sampled route changes on 17 builds. On four it fell early and on six it rose late. July 2019 1.5K had no complete RF1 pulse in this phase. The timing table labels these cases spans, outside and unresolved. RF0 and RA7 must also be examined. For example, on the January 2024 build RF1 fell 124.5 ms before the final C change while RF0 remained high for a further 131 ms after C. Pin polarity and physical function vary with the board. A missing RF1 interval does not prove hot switching.

The first and last columns in the CSV bound changes to the selected filter, ANT, L, C or capacitor routing signals. Lead is the first change minus the observed rising edge. Tail is the observed falling edge minus the last change. Negative values identify the missing part of a high interval. An unchanged command generates no edge. The timing tables use sampled level changes, while earlier studies also logged bus writes. The startup alignment, CAT selection and EEPROM fixtures differ from the historical runs. Avoid treating differences between studies as firmware changes.

The RF fixture seeds slots 55–82 in both antenna regions with matching example values. On PK5 the 20 m step reached zero L and C with a topology change. The fixture does not prove that zero is a normal stored match. The traces describe transitions under this stimulus, not a successful ATU search.

### Why a separate antenna trial matters

Nine images showed [DISPLAY]:QUIT during the post-release antenna trials (IDs 1, 2, 6, 7, 8, 17, 18, 19 and 25). A full LCD replay on ID 7 showed SYSTEM WARNING and IN1: NO CAT DATA. Only the final LCD line was recorded across the other images. Do not count a requested key as proof of a change.

The independent standby run starts a fresh pair and uses different example L/C values for the two antenna regions. All 56 LCD selections and corresponding ANT changes were confirmed. The antenna mask changed 34.5–64.5 simulated ms after the key request. Twenty-three builds also showed a changed L value on each step. A stable L value does not establish absence of a bus write. These tests never switch antennas under applied RF.

## Repeat and compare

From the Startup Lab folder, the recorded reports and unit tests run without firmware.

~~~powershell
python -m unittest test_instruments test_sequence
python sequence_report.py switching-28.jsonl --csv rf-report.csv
python sequence_report.py antenna-28.jsonl --antenna --csv standby-report.csv
~~~

For fresh trials supply a local Menu Lab with the original 25 packages, then the extracted PK5, March 2016 PK1 and October 2017 PK1 paths. The runner writes separate trial files and compares them to the committed references. Either suite can run alone using --rf-only or --antenna-only.

~~~powershell
python sequence28.py $menuLab $pk5 $march $oct
python sequence_report.py switching-trial.jsonl --tolerance 0.5
python sequence_report.py antenna-trial.jsonl --antenna
~~~

Comparison defaults to exact timing. Optional tolerance is in simulated ms and only applies to edge times. Initial levels, grouped signal changes, order, SPI clock counts and LCD lines still have to match. A nonzero exit indicates a difference or invalid input. Investigate differences before changing any reference.
