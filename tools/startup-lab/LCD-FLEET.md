# Native LCD, shared startup trials and RF experiments

## What changed

The optional [native processor loop](CORE-LOOP.md) now handles the display data and command cycles in C. It uses the same 64 KiB LCD memory as Python. Command 0x24 sets the address from the last two argument bytes. 0xC0 stores the last byte and increments with wraparound. 0xC4 stores without increment. Command counts, pending arguments, cursor and write totals synchronize at slice boundaries. Oversized argument sequences fall back to Python. The font, LCD rendering and GUI remain unchanged.

Rebuild with `python fast_blocks.py`. The helper structure changed. Existing Python reference mode remains available. Work on the stopped rig between scheduler contexts if replacing display memory or injecting display commands.

### Does it help?

[Matched measurements](lcd-results.csv) on a Ryzen 7 9700X covered 203.2 simulated seconds per mode across 29 builds. The four executions per image started afresh with the same setup. Order varied by build. Timings exclude setup and comparisons. Each combination had one pass per image, so small individual differences carry little weight.

| C execution schedule | Python LCD | Native LCD | Time saved | Native speed | Faster builds |
|---|---:|---:|---:|---:|---:|
| Serial | 43.195 s | 40.423 s | 6.4% | 5.03x | 28/29 |
| Dual | 49.420 s | 47.507 s | 3.9% | 4.28x | 26/29 |

All 301 checkpoint positions agreed across the four executions, including both complete display memories, command counters, cursor, pending arguments, LEDs and control mode. Historical state hashes also matched. The [peripheral profile](lcd-profile.csv) matched the earlier [58 snapshots](io-profile.csv). In the first 2.1 simulated seconds per build, total Python callbacks fell from 919,840 to 128,693. Of those, LCD callbacks fell from 791,263 to 116. In the next second the LCD count fell from 3,984 to zero. Total callbacks fell from 14,698 to 10,714. The RF regression reproduced all [54 prior cases](core-tuning.csv) with serial and dual C.

## Same workload on four machines

[Single-amplifier data](lcd-single.csv) give three rotated trials for the same 4.2 simulated seconds on 13_08_20_A.pk1. [Batch data](lcd-scaling.csv) use three synchronized waves of fresh serial amplifiers including setup and validation. See [timing definitions](IO-AND-TUNING.md). All four hosts agreed on the ten-checkpoint digest, 6,897 SPI exchanges and 26 EEPROM writes.

| CPU | Serial | Dual | Best tested workers | Aggregate |
|---|---:|---:|---:|---:|
| Apple M2 Pro | 5.74x | 6.66x | 12 | 43.38x |
| Ryzen 7 9700X | 5.38x | 5.42x | 14 | 37.89x |
| Ryzen AI 9 HX 470 | 4.41x | 3.12x | 18 | 39.83x |
| Ryzen 9 5950X | 3.24x | 3.43x | 24 | 44.77x |

The 9700X single-image difference is under 1%. Choose serial for mixed builds on that processor. The HX 470 serial times ranged from 0.566 to 0.953 s. Its ranking can change with load. The 5950X reused an existing LCD DLL after a local compiler access error. Native source files matched the archive and simulation digests matched. Worker counts are sampled maxima. On the 5950X, M2 Pro and HX 470 the highest count tested in this run won. None of these numbers measures a connected graphical dashboard.

## Sharing a batch

Use the same lab revision on every host. The [runner](fleet.py) distributes **independent startup trials** by weighted round robin. It runs a complete serial CPU pair per process. A shared or synchronized folder carries only the plan and result files. Each machine supplies local firmware, checked against the catalogue. The plan contains no executable commands. Use a new directory for each batch.

On the coordinator create a plan. This small smoke test requires just one common build.

~~~sh
python fleet.py shared/run1 plan arm=2 local=2 zen=2 --build 13_08_20_A.pk1 --repeat 6
~~~

Run the corresponding line once on each machine, substituting its paths. After the plan syncs each worker can start independently.

~~~sh
python fleet.py shared/run1 work arm library
python fleet.py shared/run1 work local library
python fleet.py shared/run1 work zen library
~~~

After results sync, run the merge on the coordinator.

~~~sh
python fleet.py shared/run1 merge
~~~

The merge checks each assigned ID, host, image and state digest against [the reference](io-results.csv) before creating verified.csv. Run a failed host's command again to resume, or use the same label on a replacement host once the original has stopped. A host can cap its concurrency with `--workers`. There is no live work stealing. Avoid concurrent workers with the same label. To include the full catalogue omit `--build`. For example, use `python fleet.py shared/run2 plan arm=10 local=12 zen=16 --repeat 4`. In the six-job test all three machines returned their two assigned matching results. A separate local batch exercises all 29 images.

## Shortening repeated tuning searches

[ATU replay](atu_stop.py) examines complete command sequences between accepted endpoints, identified by leaving CPU1 state 7. It tests each capacitor placement separately. Require an identical ordered path on consecutive rounds, an endpoint within 0.01 SWR of the previous and best accepted endpoint, and a minimum unchanged relay dwell. For validation, reject a proposed saving if a later omitted round differs. The decision itself uses only the current and earlier rounds. This implementation scores endpoints using the static load and ideal network model. It does not use a physical detector, command relays, change firmware or commit EEPROM.

[Results](atu-stop.csv) with a 40 ms minimum dwell and TR0003 are below. Savings subtract recorded repeated intervals and moves, retaining placement changes and normal exit time. Empty round fields mean no early stop. Fault cases are excluded. Actual closed-loop behaviour after taking a different branch remains untested.

| Load and group | Firmware time | Estimated time | Commands before / after |
|---|---:|---:|---:|
| 14.050 MHz, 28 later images | 31.343-31.389 s | 12.543-12.589 s | 625 / 245 |
| 14.050 MHz, May 2011 2K | 15.673 s | 12.313 s | 321 / 245 |
| 7.148 MHz, four controls | 10.803-10.810 s | 6.573-6.580 s | 203 / 123 |
| 7.148 MHz, June 2026 pk5 | 4.041 s | 4.041 s | 72 / 72 |

On 14.050 MHz both placements qualified at round three. A 50 ms guard excluded one placement on the later builds, increasing the estimate to about 21.95 s. This sensitivity matters. The dwell is time since a commanded change, not a measured contact closure. The acceptable delay and tolerance need validation with dynamic loads and detector noise. Stock final SWR is listed for comparison only.

## Separating bias inhibition from alarm timing

The [2K sheet 15 interpretation](MOTHERBOARD.md) gives each comparator a bias branch and a conditioned CPU1 input. The [model](comparators.py) tracks raw threshold crossings, immediate bias inhibit, independently delayed active-low RA14/RA15 indications and separate pin and bias release holds. The panel shows the bias request independently of the input pins. In the offline panel enable the comparator approximation under **Buzzer / ALC**. Defaults preserve the original zero-delay, driven OPERATE-only assumption. Digital fault injection remains pin-only.

The [174 trials](analog-results.csv) use a fixed zero L/C network to isolate the load from relay recall. The 2K drawing labels of 85 W and SWR 2.5 are model parameters across all images. The drive/SWR delays of 4/8 ms and bias/pin holds of 1/2 ms are deliberately distinct synthetic values. Each test measures from the stimulus origin, so PTT-first cases can already have active pins at time zero.

* All 29 OPERATE controls at 5 W into 50 ohms passed without a cut. All 29 responded to excess drive alone, mismatch alone and both together with the corresponding pin combination. All 174 released after PTT. A cut can precede CPU1 input assertion.
* At the 140 ms snapshot, 29_07_19_A.pk3 had cleared OPERATE and the model showed pass-through RF on the three fault trials. Bias inhibition alone cannot be interpreted as transmitter shutdown. The model approximates pass-through using the applied drive.
* During tuning, evaluate both hypotheses for comparator sensing outside OPERATE. The default produced no request. With `r.board.comparators.sense_passthrough = True`, all 29 reached an active search with a bias inhibit request under the synthetic overdrive stimulus. Both hypotheses retained pass-through RF. This distinguishes the bias branch from [CPU1 software polling](IO-AND-TUNING.md).

**Simulation only.** No physical timing, detector location during bypass, recovery behaviour, calibrated thresholds or smaller-model wiring is established by these experiments. Never use these stimuli or timings as a test or safety procedure for a physical amplifier.

## Reproduce offline

Use fresh output paths and the original sweep. The trace directory can be large. It contains local simulation data.

~~~sh
python fast_blocks.py
python -m unittest test_fast_blocks test_core_loop test_native_studies
python lcd_matrix.py library timings.csv
python io_profile.py library callbacks.csv
python worker_scaling.py library/13_08_20_A.pk1 --counts 1 8 10 12
python core_tuning.py library TR0003.S1P rf.csv --workers 7 --recheck core-tuning.csv --traces traces
python atu_stop.py traces estimates.csv
python analog_matrix.py library analog.csv
~~~
