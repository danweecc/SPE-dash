# Native I/O, independent workers and tuning behaviour

[Native LCD benchmarks on four CPUs, distributed testing, ATU replay and analog trips](LCD-FLEET.md)

These offline measurements cover the 29 catalogued PIC32 applications. All comparisons use the same simulated board within a test. There is no connection to an amplifier. The [execution guide](CORE-LOOP.md) describes the reference, serial and dual schedulers.

## Choosing a worker count

For one live amplifier, start with serial C on Windows and try dual C on the M2 Pro. For batch work give each process a complete amplifier running serial C. Two threads inside one amplifier must rendezvous every slice. Separate amplifiers can advance independently.

| Processor and code | Serial seconds | Dual seconds | Best tested workers | Aggregate speed | Fewest tested within 5% |
|---|---:|---:|---:|---:|---:|
| Apple M2 Pro, 9c5b57d | 0.871 | 0.913 | 12 | 37.268x | 11 |
| Apple M2 Pro, optimized | 0.771 | 0.675 | 12 | 41.164x | 10 |
| Ryzen AI 9 HX 470, 9c5b57d | 1.297 | 2.128 | 16 | 27.784x | 15 |
| Ryzen AI 9 HX 470, optimized | 1.042 | 1.388 | 18 | 35.437x | 16 |

The optimized Mac reached 39.524x at 10 workers. The Ryzen reached 34.163x at 16 and 35.309x at 17. Choose 10 and 16 for headroom. The Mac peaked at the end of the tested range. The Ryzen fell to 28.552x at 24. Its single serial runs ranged from 0.620 to 1.116 seconds, so the fastest individual trial and the median favour different hosts. Repeat under the intended load before treating the ranking as stable. On the Mac all three optimized dual times beat every optimized serial time. Coordination cost depends on the host and workload.

[Single-instance samples](worker-single.csv) are median-of-three measurements of execution time for 4.2 simulated seconds on 13_08_20_A.pk1, with mode order rotated. All reached the same ten-checkpoint digest, 6,897 SPI exchanges and 26 EEPROM writes. [Worker samples](worker-scaling.csv) include fresh rig setup and result checking within each wave, excluding process creation. Each worker runs one serial trial per wave. Aggregate speed is 4.2 times the worker count divided by the median of three wave durations, measured from earliest start to latest finish. A speed of 41x means 41 simulated seconds across the whole batch per wall second. It does not describe dashboard latency. These are startup workloads. A mixed RF queue can have a different optimum.

The M2 Pro used arm64 Python 3.12.3 and Apple Clang. The 12-core, 24-thread Ryzen ran Windows Python 3.12.10 and MSVC. Both used Unicorn 2.1.4. The original sweep tested 1 through 12 and 1 through 24 respectively. The optimized Ryzen sweep sampled 1, 8, 12 through 20, 22 and 24.

## What changed in the processor loop

The optional C loop now records SPI2 transmit count, last word and originating PC, handles idle GPIO and EEPROM status, mirrors output latches and queues ordered I2C1 writes. The queue drains at delegation on overflow, before dependent reads and at slice end. Key scanning, expander effects, EEPROM bytes and write logging remain in Python. Rebuild the native library because the register structure changed. No slice lengths or interrupt deadlines were relaxed.

[Callback counts](io-profile.csv) compare reference and native paths with the same devices. The two snapshots per build include expander registers, bus histories, SPI state and EEPROM pointers. All 58 matched.

| Phase across 29 builds | Reference callbacks | Optimized callbacks | Reduction |
|---|---:|---:|---:|
| First 2.1 seconds | 2,388,305 | 919,840 | 61.5% |
| Following second | 854,698 | 14,698 | 98.3% |

LCD activity accounts for 791,263 remaining startup callbacks. Call counts alone do not measure time spent.

[Windows 9700X timings](io-results.csv) cover 203.2 simulated seconds per mode, one build at a time. The reference took 68.62 s, serial C 44.76 s (4.54x) and dual C 50.08 s (4.06x). The [earlier serial run](core-results.csv) took 51.64 s. All 29 state digests matched. Both optimized loops also reproduced the [54 RF cases](core-tuning.csv), including the complete search traces, events and end checkpoints. This is regression evidence against the simulator reference. Physical timing and analogue accuracy remain unverified.

## Why the 2011 2K finishes sooner

At 14.050 MHz with TR0003, the CPU1 comparison at application offset +0x8968 in 17_05_11_A.pk1 limits the round counter at RAM offset 0x2e4 to four. The trace saw 1 through 4 twice, once per capacitor placement. The other 28 images reached 1 through 8 twice. Examples include +0xaf38 on 13_08_20_A.pk1 and +0xd868 on 08_06_26_A_V3.pk2.

For this [repeating search](SEARCH-14050.md), each placement uses 46 initial transitions and 38 per additional round. Changing placement costs one transition. Four rounds give 2 × (46 + 3 × 38) + 1 = 321. Eight give 625. The older firmware avoids 304 transitions. The [instrumented trials](tuning-branches.csv) exited at 15.6725 s versus 31.3425–31.389 s from the trial origin. All ended at L=0, C=8, side=0 with model SWR 1.8597 and three EEPROM byte writes. These are results for one load, not universal timeout values.

## What the simulated fault pins do

During the search we held both active-low inputs low from 2.000 to 2.350 seconds. All 29 had TX and enable set and mode byte 1 at injection. On each build all 350 checks per input skipped polling. There were zero hits on the eight monitored PORTA read sites. The common helper checks a mode byte. The accepted ranges vary by firmware and are recorded in the allowed column of [the branch trace](tuning-branches.csv). On June 2026 V3 pk2 the calls at +0x306c and +0x3178 use +0x8278 to check RAM offset 0x4c9 for 0x15 or 0x16. The skip path clears the individual debounce state.

The [separate OPERATE controls](trip-dispatch.csv) trace actual alarm calls for 1.4 seconds per stimulus. With synthetic CPU1 AN0–3 set to [350, 0, 350, 0], RA14 low produced drive event 0x16 on all 29 builds. RA15 low produced SWR event 0x15 on 27. The event column records repeated calls too.

On 14_10_15_A_15s.pk2 and 31_07_18_C_15s.pk2 the RA15 path additionally requires two internal unsigned values of at least 51 and 101 before arming a 1,000-tick delay. The comparisons begin at +0x2e60 and +0x2ee0 respectively. These thresholds are internal counts. With [350, 200, 350, 200] and RA15 low, the event arrived after 1,145 and 1,062 ms respectively. Repeating those ADC values with the pin released produced no event on either build.

**Safety limit.** This isolates two CPU1 software alarm paths. It cannot establish whether physical protection circuitry interrupts RF. Detector-based search termination, loss of drive and other protection paths remain separate. Do not reproduce these fault injections on a live amplifier.

## Reproduction

Use your own catalogued images and sweep with the [normal dependencies](CORE-LOOP.md). Choose new output filenames. The final command checks both optimized modes against the saved reference and requires the same TR0003 sweep.

~~~sh
python fast_blocks.py
python -m unittest test_fast_blocks test_core_loop test_parallel_pair test_catalog29
python worker_scaling.py library/13_08_20_A.pk1 --max-workers 12
python worker_scaling.py library/13_08_20_A.pk1 --counts 1 8 12 13 14 15 16 17 18 19 20 22 24
python core_matrix.py library timings.csv
python io_profile.py library counts.csv
python tuning_gates.py library TR0003.S1P branches.csv
python trip_dispatch.py library dispatch.csv
python core_tuning.py library TR0003.S1P replay.csv --workers 7 --recheck core-tuning.csv
~~~
