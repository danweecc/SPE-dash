# Closed-loop C tuning and replacement CPU1 experiments

This development work follows [Startup Lab 0.17.0](https://github.com/danweecc/SPE-dash/releases/tag/startup-lab-v0.17.0). It requires a source checkout containing these files. All code runs on virtual hardware. **Do not flash the guests.** They assume laboratory registers and startup conventions, omit real safety and calibration dependencies, and cannot recover a physical board.

## What actually ran

The [guest search](c-lab/plateau.c) runs as compiled MIPS32 code on the simulated CPU1. It has a synthetic C companion on CPU2. The two use the [C lab contract](c-lab/README.md). A second experiment, described below, connects an independent receive-only CPU1 guest to original CPU2 software.

The reference runs execute the original pair of applications from each package, using the same TR0003 load, 10 W virtual stimulus and detector parameters. Each stock build runs independently. Within a board model, frequency, seed and profile, the new guest is identical across stock releases. The comparison runner reuses that guest result. The 87 primary comparisons represent 87 stock executions and nine distinct guest configurations, each run with and without early exit. The 40 additional comparisons use 24 more guest configurations per variant. Neither experiment patches or flashes an SPE package.

## Algorithm

Select virtual V_TUNE=2 before startup. The original scalar experiment remains mode 1. CPU1 holds PA permission off and requires the peer to report OFF, keyed and no grant. The simulator checks both permission fields and both EEPROM write logs. The guest sees scalar forward and reflected ADC counts only. The host supplies the load through the virtual network and computes the final model SWR independently.

1. Start at zero L and C. Reject an initial measured SWR of 3.5 or more. Search each capacitor placement independently. Probe axial and diagonal neighbours, bounded to L 0-127 and C 0-1023. Reduce the spacing on a stationary round or after four coarse rounds at one spacing.
2. Allow 15 ms for settling, then sum 32 one-millisecond samples per setting. Estimate SWR from (forward + reflected) / (forward - reflected). Require an improvement exceeding 0.006 to move the round winner. Remeasure each winning endpoint and track the best rechecked point.
3. At unit spacing the center and placement determine the complete ordered list of valid neighbours. Stop that placement if the search repeats the same center and keeps it, the remeasured SWR differs by at most 0.010 from the last endpoint and is within 0.010 of the best endpoint on that side. Limit unit spacing to eight rounds. The control sets virtual register 23 to disable just this early exit.
4. Return to the best measured setting across both sides for a final reading. Reject degradation of more than 0.010 relative to the starting SWR. No tune result is saved. Loss of input, invalid detector readings, changed frequency, missing PTT, enable requests and peer faults can abort the experiment. A fault is latched. Reset the simulated pair for a new run.

The [earlier replay](LCD-FLEET.md) estimated savings on SPE's recorded path. This search selects its own probes and can find a different endpoint. The control with all eight rounds isolates the effect of termination from the effect of changing the search.

## 14.050 MHz on all 29 builds

[Comparison rows](c-lab/plateau-results.csv) use seed 701 and a load of approximately 82.81 + j27.41 ohms. Values below are medians. Stock active time is stop_ms minus first_ms and excludes key sequencing. Guest time starts at the first commanded probe. Times refer to simulated operation, independent of host execution speed.

| Detector | Stock active | C full rounds | C early exit | Stock SWR | C SWR | C moves, full to early |
|---|---:|---:|---:|---:|---:|---:|
| Quiet | 29.437 s | 10.528 s | 6.298 s | 1.8547 | 1.0421 | 223 to 133 |
| Nominal | 9.742 s | 10.951 s | 6.721 s | 1.7824 | 1.0360 | 232 to 142 |
| Stress | 11.021 s | 11.515 s | 7.567 s | 1.0574 | 1.0334 | 244 to 160 |

All 87 stock searches reached state 9. The guest completed faster in all 87 comparisons. On the nominal 16_03_16_A_3s.pk1 case, the original obtained 1.0334 versus 1.0360 for the guest. A difference that small should not be taken as a measurable hardware advantage.

The [detector](detector.py) applies separate forward/reverse attack and decay, ADC rounding and clipping, independent Gaussian ADC noise and correlated source ripple with 6 ms correlation time. Quiet uses no noise or ripple. Nominal uses 0.55 ADC counts RMS and 1.5% ripple. Stress uses 1.25 counts, 5% ripple and tenfold time constants. Seeds are deterministic, but different probe schedules sample different parts of the stream. These are plausible test assumptions, not measured noise from an individual amplifier. The 0.010 guard may be too narrow on a real detector.

## Additional seeds and a different band

[Forty follow-up comparisons](c-lab/plateau-holdout.csv) use seeds 702 and 703 with nominal and stress profiles on the five June 2026 variants. At 14.050 MHz the C search won all 20 timing comparisons, with a median of 7.144 s against 11.201 s. At 7.148 MHz the original won 12 of 20. The C median was 8.131 s against 7.907 s. Both had a median SWR of 1.0165 at 7.148 MHz. The pk5 reference finished all four 7.148 MHz runs in 2.175 to 3.444 active seconds, compared with 7.285 to 9.541 s for the guest. This makes a good candidate for testing a separate near-match exit rule.

Across both studies, early exit reduced guest time in every comparison and matched the full-round guest's final model SWR to four decimals. The C search's overall advantage over SPE is load-dependent. Two frequencies on a single fixed sweep cannot establish behaviour under fading, changing drive or relay faults.

## Running a distributed experiment

Every worker needs its own copy of the same lab code, compiled helper, catalogue images for its assigned jobs and the same local sweep. Use a fresh shared directory. The plan contains a sweep digest and job list. Results include sampled impedance points and simulation data. Keep this folder private. Jobs are statically assigned by worker count. Resume a stopped host by repeating its work command. One process per host label should own that assignment at a time.

~~~sh
python fast_blocks.py
python rf_fleet.py batch plan TR0003.S1P a=6 b=6 --khz 14050 --profiles quiet nominal stress --seeds 701
python rf_fleet.py batch work a library TR0003.S1P
python rf_fleet.py batch work b library TR0003.S1P
python rf_fleet.py batch merge
python c-lab/plateau_bench.py TR0003.S1P batch/rf.csv comparison.csv
~~~

The first run here used a single local label with ten workers. The additional study used two assignments on the same machine. To reproduce the latter, use the following plan and run both work commands, merge and compare with the new paths. The runner checks firmware digests locally and checks the job identity at merge. It does not independently rerun each remote result.

~~~sh
python rf_fleet.py additional plan TR0003.S1P a=6 b=6 --khz 7148 14050 --profiles nominal stress --seeds 702 703 --only 08_06_26_A_V3.pk2 08_06_26_A_V3.pk3 08_06_26_A_T.pk4 08_06_26_A_T.pk5 08_06_26_A.pk1
~~~

## First replacement CPU1 with original CPU2

[watch.c](c-lab/watch.c) is a separate, receive-only virtual application. The [paired harness](c-lab/watch_pair.py) runs the original CPU2 image in half-millisecond steps. The stock main chip is not stepped. CPU2 clocks the bus and receives zero in unused return slots. The guest decodes [SPI2](SPI2.md) report types 02, 05, 06, 07 and 10 hex, monitors protection inputs, displays link and PTT information on the PMP LCD, and accepts a virtual DISPLAY key edge. It never requests a PA grant or writes relay or EEPROM settings. Its two-report startup qualification, 400 ms report watchdog and 2.3 s initial timeout are experimental choices.

[All 29 trials](c-lab/watch-results.csv) reached monitor-ready with ten type 07 reports at 2.1 s. Both PTT inputs and releases produced 1, 0, 2, 0. The display changed on the key press. Cutting the simulated link for 450 ms latched a fault that persisted for the following 450 ms after reconnection. CPU2 EEPROM contents matched their initial bytes. These are application-level observations. There is no bootloader handshake, complete control protocol or transmit-capable replacement here.

~~~sh
python c-lab/watch_pair.py library monitor.csv
cd c-lab
python -m unittest test_c
~~~
