# RA7, hardware identity and RF switching

> Archived offline study. The original workspace scripts and raw files mentioned below are only partly included here. See the [current experiments](../SWITCHING.md) and [safety guidance](../GUIDE.md).

Offline analysis of the first 25 Menu Lab packages with both PIC32 applications running in Startup Lab 0.13.0. Relative times are virtual milliseconds on a 0.5 ms scheduler. RA7 and RF1 mean CPU1 output latch bits. The board model does not turn off the applied RF stimulus in response to RA7. This permits testing whether the firmware waits for feedback, but cannot reveal actual RF suppression or establish safe operating procedures.

## 1. Hardware identity and calibration

The study used 133 identity and calibration runs and 34 instrumented runs. See [identities.csv](identities.csv). The first 25 manifest entries comprise 13 PK2, seven PK3, four PK1 and one PK4. Two June 2026 standard packages share application code. The 2011 [2K drawings](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf) mark pin 92 unconnected on both processors. That schematic provides useful signal names, with uncertain transfer to other models.

The strongest test is a within-build comparison. In each of the eight standard packages that pulse RA7 the virtual power-on EEPROM identity at 0x009C was varied through three recognized series. Decimal 41, 43 and 45 select the 1.3K series and 42, 44 and 46 select the 1.5K series. The resulting series RAM byte actually changed to 1, 2 and 3. The pulse widths stayed the same within each build. A separate run used synthetic factory calibration data at the first selector for each build. No tested calibration set switched the feature on or off. The test changes the fields as a group, including pot codes, RF coefficients and available meter and timer fields. It cannot exclude every untested factory flag or combination.

On the active standard images, the initial high latch at 0.5 ms precedes the first observed identity access at 43.5 ms. Initialization alone would not exclude later gating. The actual PTT and band-switch trials test that possibility. The standard 2021 V3 packages lacked these pulses even where Third Series identification was available. The [Third Series announcement](https://rfsolutions.com.au/wp-content/uploads/2017/05/SPE-Expert-Amplifiers-3rd-Series.pdf) dates the spike suppression hardware to 2021. That weakens an assumption that the 2022 RA7 pulse is essential to this circuitry.

The June 2026 2K uses a separate identity path. At +9344 the application reads 0x00B3. At +9384 through +93B4 it compares decimal 21, 22, 23 and assigns series 1, 2, 3 at RAM 0x342. FF defaults to 21 in this path. All three series were exercised. None produced the pulse. A 0x009C access alone does not identify the function of that cell on every build. Earlier or unmapped images received control values only where no verified series selector was available.

Taurus values 61 and 62 produced the 245 ms transition. Do not label these as the standard three series. With a zero identity the active standard images lost the initial PTT guard. Their LCD showed RTX and RF1 remained high, consistent with failing to enter OPERATE. The interband pulse persisted. Taurus showed this behavior for both zero and FF with a 250 ms switch. Invalid identities are diagnostic controls, not additional hardware series.

## 2. Input detector and frequency counter

The 2K CPU1 sheet routes PW_IN_PEP to RB4/AN4, pin 21. CPU1 AN0/2 are separate detector channels. See [detectors.csv](detectors.csv). The nine pulse-generating builds received a constant AN4 code of 180 throughout a 7140 to 14200 kHz step under continuous PTT. The digital counter and forward channels remained driven. The experiment recorded reads of ADC1BUF0 with the channel selector and executions at the counter read site. Samples below use a half-open interval from RA7 falling up to its rise.

| Packages | Low interval | AN4 reads | Counter reads | First to last expander write from frequency step |
|---|---:|---:|---:|---:|
| September 2022 PK2 | 80 | 80 | 18 | 102 to 103 |
| September 2023 through June 2026 standard | 250 | 250 | 56 | 226.5 to 248.5 |
| June 2026 Taurus | 245 | 245 | 55 | 226.5 to 248.5 |

On June 2026 PK2, +3A30 selects AN4. The conversion routine reads ADC1BUF0 at +4820. Code at +3A40 through +3A60 updates a peak and sum. The periodic path exports a peak at +3AD0 and an average at +3B48 using a 96-sample divisor. The channel continues to be acquired. This does not establish that every downstream consumer uses every sample.

## 3. Residual drive and protection

With the same June application and AN4 forced to 1023 the normal first and last expander commands and RA7 edges were unchanged. Counter, AN0 and AN2 also remained stimulated. There was no mandatory wait for a zero or low AN4 value on this path. These are software commands. Contact movement and actual RF at the contacts were not measured.

The separate active-low RA14 comparator input behaves differently. Offsets +306C through +3084 gate the software check on application state and TX. +30E8 and +3128 read PORTA bit 14. The qualifier uses a countdown, with +3118 dispatching event 0x16. The cases below are experimental observations, not specified comparator trip times.

| RA14 low window from step | Outcome in June PK2 |
|---|---|
| 36-66, 125-155 or 450-480 ms | No sustained warning or change to normal guard edges |
| 105-255 ms, inside the normal 92-342 ms guard | INPUT OVERDRIVING. No normal RF1 restart or RA7 release |
| 410-560 ms, after the guard | Same warning. RF1 returned high at 519.5 ms |
| 125-480 ms | Warning and interrupted guard |

A separate replay of the 105-255 ms fault removed drive and PTT at 620 ms. RA7 stayed low through 1600 ms of idle time with the warning visible. DISPLAY was pressed at 2220 ms. RA7 rose at 2481 ms at +2C70, the ordinary switch completion store. Total low time was 2389 ms. A subsequent OPERATE and rekey reproduced a 2 ms pulse. This demonstrates a delayed release in this replay. It does not establish that DISPLAY is the only way to recover or that the warning can persist indefinitely.

## 4. Antennas, power, manual tuning and automatic tuning

See [actions.csv](actions.csv). The second control sequence uses packed antenna assignment 0x21, verifies ANT 1 to 2 and back, cycles power, enters STANDBY, then SET, three right arrows and SET. Manual5 through manual8 correspond to L+, L-, C+, C-. The earlier scope7 sequence with only one antenna and no manual page is a negative control. Its button presses alone do not count as successful adjustments.

Across all nine active applications, the two ANT changes, power changes and four manual adjustments produced no RA7 edge. L and C adjustments and antenna changes generated observable expander writes. One distinction matters on Taurus. A power change can change RA6 in the same port. The analysis masks that bit out. Each automatic search produced 88 expander writes during the carrier window without an RA7 edge. These are bus transactions, not 88 mechanical relay movements. This is evidence against a universal relay interlock. The applied conditions were RX for power and ANT, and STANDBY for manual and automatic tuning.

The TUNE trial supplies a fixed reflected signal after requesting TUNE, with PTT and RF removed together after 1400 ms. The repeated expander commands and changing capacitor word show a search in progress. The fixed ADC stimulus does not respond to relay positions. No convergence or EEPROM-save conclusion follows. Eight builds pulsed low for 13 ms at the combined end of PTT and carrier. September 2022 PK2 showed no such edge in that trial. This experiment cannot separate those two triggers.

## 5. Reproduction and limits

The recommended emulator behavior is to preserve the application-generated latch, keep input sampling and the counter live, and allow a protection state to delay release. Do not impose a fixed timeout or enable analog muting based solely on the series. Actual PA, relay and ALC wiring remains unconfirmed.

The acquisition scripts are matrix7.py (main cohort), legacy7.py (extra 2K and 2018 cases), scope7.py (paired sampling and 30 ms comparator controls), extra7.py and other7.py (expanded panel cases and detector variations), window7.py (150 ms pulses) and recover7.py (warning recovery). Run verify7.py after report7.py to check the results.

Copy the Python files into a clean Startup Lab 0.13.0 directory with cal-trace.jsonl. Run each acquisition script individually with the matching Menu Lab directory as its only argument. That directory must provide the first 25 original images and matching manifest. Run report7.py without arguments to regenerate the tables from the supplied JSONL files. The previous 50-image static scan is included as inhibit-map.csv. The read times in identities.csv come from virtual EEPROM byte access before the key phase. Synthetic logs can contain repeated accesses during migration. A blank edge cell means no change observed. Times in edge columns are relative to the stage and formatted as elapsed milliseconds followed by the new level. The first RA7 entry is relative to boot. All addresses with a leading plus are CPU1 offsets from 0x9D000000 for the specific build discussed. No hardware or physical EEPROM was accessed.
