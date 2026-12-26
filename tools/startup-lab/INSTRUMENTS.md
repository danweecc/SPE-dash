# Startup Lab experiments across 28 packages

[Per-build results](instruments-28.csv) · [PA readbacks](pa-28.jsonl) · [Local switching](rx-28.jsonl) · [CI-V switching](rx-cat-28.jsonl) · [TUNE and reboot](rx-atu-28.jsonl)

These are offline experiments on paired firmware applications. IDs follow the [catalogue](builds-lab.json). The 28 package labels include two identical June V3 CPU1 images. ID 25 is the PIC32 1K Taurus, distinct from the original 1K-FA. The latter is outside this study. No real device or SPE bootloader was used.

## PA, thermal response and protection

Open RF & I/O and choose PA rails. Apply the example values to feed CPU2 AN1 and AN2. Use the thermal and observer controls to model heating and compare the firmware response with the shadow controller. Use a fresh virtual board for each experiment. Supply values, heat capacities, cooling, sensor transfer and load are simulation assumptions. Never use the example values as service settings.

The three added profiles use the same interfaces as the [earlier 25](PROTECTION.md). CPU1 image hashes select the [additional data](extra-profiles.json). The derivation runs the firmware thermal decision with injected temperature bytes, two evaluations per point and stubbed callees. It exercises the drive comparator, reads the SWR pin timer constant and replays calibration and timer math. The shadow observer uses the default timing branch. Its predictions cannot establish the complete trip latency or real PA safety.

| Package | First reduction / LOW / trip / clear at or below | Drive / SWR pin reload | Observed requests in increasing order |
|---|---|---|---|
| 08_06_26_A_T.pk5 | 75 / 76 / 77 / 72 | 100 / 100 | P1 95 LOW, 195 FULL |
| 16_03_16_A_3s.pk1 | 75 / 77 / 79 / 70 | 1000 / 1000 | RG1:0 11, 01, 00 |
| 11_10_17_C_3s.pk1 | 75 / 77 / 79 / 70 | 1000 / 1000 | RG1:0 11, 01, 00 |

Temperature numbers are firmware units. The first reduction was tested from synthetic level 2. On PK5 the POWER trial reached levels 0 and 1 only. The third P1 calibration point (230 or 245 according to selector) remains useful for interpolation. It does not demonstrate a third power mode. The PK5 fixture uses virtual identity 100. The alternate drive countdown was 200 with recovery 50, compared with 100 and 10 on the default branch. Both early 2K branches gave 1000 and 500. The March 2016 observer omits the later low-RF predicate.

Across the 28 paired runs, 83 TX samples had TX and OPERATE asserted, the selected simulation target, a 3.5 A model load and positive voltage/current values in CPU1 RAM. The PA JSON stores level, selector, target, TX, OPERATE, firmware V/I integers and simulated amps. A separate seeded calibration run matched 1,989 RAM field loads. This checks the exercised calibration data path. It does not validate every hidden flag, unused band alias or factory trim. The [calibration inspector](CALIBRATION.md) remains read-only.

## RX-only antenna routing

The key distinction is between the selected transmit slot and the temporary receive path. Read the antenna mask together with the LCD, input and band. A matching EEPROM snapshot alone cannot prove either the instantaneous route or the absence of writes.

The smaller models used repeating 31 00 hex assignments and FB receive masks. The 2K used 21 03 with FB, assigning ANT1 and ANT2 for TX and ANT3 for RX. These are test fixtures. Raw expander masks 0, 3 and 5 correspond to ANT1, ANT2 and ANT3 in these tests. They describe commands at the expander, not physical contact closure.

| Packages | 40 m after ANT | Other observations |
|---|---|---|
| 1.3K and 1.5K IDs 3, 9, 12–14, 20–21 | ANT3 to ANT1 | INPUT 2 stayed on ANT1 in this sequence |
| 1.3K, 1.5K and Taurus IDs 0–2, 6–8, 15–19, 22–23, 25 | ANT3 to ANT1 | INPUT 2 showed ANT3. Returning to input 1 restored ANT1 |
| October 2015 1.3K ID 11 | ANT1 to ANT3 | LCD showed ordinary ANT3. This fixture did not establish RX-only operation |
| May 2011 and March 2016 2K IDs 24, 26 | RX remained ANT3 | PTT selected ANT2 and release returned to ANT3 |
| October 2017, both August 2020 and June 2026 2K IDs 27, 4, 10, 5 | ANT3 to ANT2 | Release stayed on ANT2. Changing bands selected ANT1 and returning restored ANT2 |

Three fresh runs per package separate the following observations.

1. After ANT, pulse PTT, step from 40 to 30 m and back, switch input twice, press POWER and then TUNE without RF. Each step gets 400 simulated ms. Both input changes and both band changes were confirmed on every LCD.
2. With ICOM selected, press ANT and POWER, send 14.250 and 7.100 MHz using CPU2 UART2 CI-V broadcasts, then press TUNE without RF. All 28 LCDs indicated 20 then 40 m. POWER preserved the observed mask. In both sequences ANT was the only tested action with logged EEPROM byte writes during its observation window.
3. After ANT, save a snapshot. Arm TUNE for 500 ms and apply PTT with synthetic 7140 kHz and fixed ADC counts for 1450 ms, then release and wait 600 ms. The mask on release matched the post-ANT mask in every trial. No EEPROM writes were logged in that interval. L/C counts are distinct commanded combinations including topology bits. The 2011 build showed only two combinations. This bounded trial does not prove successful matching or what a completed tune saves. Separately restart from the snapshot taken **before TUNE**. All 28 showed mask 5 after 2200 ms, including the 2017 2K that had been on mask 3.

**Every ANT press wrote a table.** The 21 smaller builds starting on ANT3 wrote identical bytes. The six 2K builds changed one byte from 03 to 13 hex. The 2015 1.3K changed 00 to 10. In each case the changed bit was 0x10 at 0x8105, except 2011 at 0x8006. The CSV distinguishes all written addresses from the number of unequal byte writes. Treat ANT as a writing operation even when a before-and-after diff is empty.

## Oscilloscope and logic analyser

Open **SPI2 monitor → Scope** or **RF & I/O → Buzzer / ALC → Scope**. Select a time span and a signal, press Arm and change the virtual input. Acquisition holds half a window after the next change. Click twice in the graph to measure an interval. Hold freezes the trace while the board continues. Run resumes recording. Export CSV saves the entire retained buffer, including both SPI words, SPI enables, link state, RA7, RG14, capacitor routing and additional ADC inputs. A board restart starts a new trace.

The ring holds 20,000 end-of-slice samples, typically 0.5 simulated ms apart. Use the timestamps for split steps. GPIO levels are raw, PTT is the requested input mask and ADC channels are counts. SPI events indicate clocks even with the link cut. Check link and enable columns before inferring delivery. Changes within a slice, contact motion and bounce cannot be resolved here.

## Original guest pair

Run python guest.py without a vendor package. Two original MIPS32 programs run from virtual flash readback. They initialize the stack and counters, exchange role-tagged tick values through SPI2 and write PIC32 LINK + or - through the simulated PMP LCD. The script saves PPM frames at ticks 1, 40, 60 and 100. Both ends detect the interruption at tick 40 and recover at tick 60.

This is a hosted interrupt demonstration. The harness supplies entry at +0x1000, schedules two phases of a nominal 1 ms tick and preserves idle register context. It does not execute a hardware reset vector, autonomous interrupt controller or vendor updater. The interrupted-program test rejects incomplete readback before execution. Recovery here means programming the virtual pair again. Boot and configuration bytes are sentinels. No flashable package is created.

## Reproduction

From the Startup Lab directory, the first two commands need no private images. The remaining commands use a local Menu Lab with the original 25 packages and paths to the three extracted additions. Run with Python assertions enabled.

~~~powershell
python -m unittest test_instruments test_calibration test_pa_supply test_observer
python verify_instruments.py
python derive_extra.py $pk5 $march $oct
python test_additions.py $pk5 $march $oct
python pa28.py $menuLab $pk5 $march $oct
python rx28.py $menuLab $pk5 $march $oct
python rx28.py $menuLab $pk5 $march $oct --cat
python rx_atu28.py $menuLab $pk5 $march $oct
python verify_instruments.py
~~~
