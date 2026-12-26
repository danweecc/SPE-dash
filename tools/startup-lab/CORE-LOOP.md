# PIC32 execution loop in C

[Native LCD benchmarks on four CPUs, distributed testing, ATU replay and analog trips](LCD-FLEET.md)

[Native I/O and worker benchmarks, the 2011 ATU round limit and alarm controls](IO-AND-TUNING.md)

Serial C led the Windows suite. Dual C led the latest single-amplifier M2 Pro test. For a collection of independent trials, run multiple serial pairs in separate processes. The C loop is opt-in. Existing applications keep their original scheduler and can still supply custom Python hooks.

## What moved

[The C processor loop](core_loop.h) advances CP0 Count, tests Compare across unsigned wraparound, applies the original CPU-specific interrupt order, checks masks and priorities, saves the Unicorn context, enters each ISR and restores the foreground context after ERET. It applies the same 25,000-instruction ISR budget and scaled foreground budget. Both the sequential and threaded entry points call this code directly. [The worker](pair_worker.c) waits for a complete slice before the owner delivers SPI words.

The host still supplies ADC and pin snapshots, updates the board and processes the outputs. The two engines use separate contexts and memory. Peripheral callbacks that need the Python model, including EEPROM traffic, are still active. The full amplifier model is not a standalone C program. This path uses the private ABI of 64-bit Unicorn 2.1.4 and expects the standard Startup Lab Device classes. Use the reference loop for custom step overrides or hooks reading live Python interrupt state in the middle of a slice.

### Three modes

* Reference uses the existing native peripheral hooks with the Python processor loop.
* Serial calls into C once per pair of slices. CPU1 and CPU2 run in order.
* Dual dispatches the same C code concurrently and waits for both chips before committing the bus. It removes the per-slice Python worker trampoline used in the [earlier experiment](PARALLEL.md).

In all three modes the board supplies stimuli before execution. The scheduler still uses 500 microsecond boundaries and can split a step into two 250 microsecond slices near a timer collision. Interrupt and peripheral callbacks may run between instruction blocks. Do not read a running rig from another thread. Save and restore checkpoints outside the context and discard the rig on an execution error.

## Reproduce the comparisons

Start in tools/startup-lab in a private 64-bit Python 3.12 environment with a local C compiler. The [native build instructions](PARALLEL.md) list the platform defaults. Close processes using the previous helper before rebuilding. Use new output filenames. The tests are offline, use virtual EEPROM and require no device or driver.

~~~sh
python -m pip install -r requirements.txt
python fast_blocks.py
python -m unittest test_core_loop test_parallel_pair test_fast_blocks
python core_matrix.py "/path/to/firmware" timings.csv
python core_matrix.py "/path/to/13_08_20_A.pk1" repeat.csv --repeats 3
python core_matrix.py "/path/to/firmware" batch.csv --workers 6
python core_events.py "/path/to/firmware" events.csv --workers 2
python core_tuning.py "/path/to/firmware" "/path/to/TR0003.S1P" search.csv --workers 6
~~~

The library argument accepts a single original package or a directory tree containing all 29 catalogued files. Every selected file is verified against the catalog. The separate service image is outside this set. Use one worker for individual speed measurements. Multiple workers trade latency for overall throughput. A worker owns a whole amplifier at a time. There is no shared virtual EEPROM or relay state between amplifiers.

To try the C loop on an individual image with the existing five-second benchmark:

~~~sh
python speed_check.py "/path/to/13_08_20_A.pk1" --cores serial --save reference.json
python speed_check.py "/path/to/13_08_20_A.pk1" --cores parallel --compare reference.json
~~~

To use it from Python:

~~~python
import os
from pathlib import Path
from lab import Rig

os.environ["SPE_FAST"] = "native"
rig = Rig(Path("13_08_20_A.pk1"))
with rig.cores():
    rig.advance(2500)
    print(*rig.m.screen(), sep="\n")
with rig.cores(parallel=True):
    rig.advance(3000)
~~~

## Timing and accuracy

[Individual results](core-results.csv) are from a Ryzen 7 9700X on Windows with Python 3.12.9, Unicorn 2.1.4 and GCC. Each build ran once in each mode with rotating order. A total of 203.2 simulated seconds per mode was measured. Only time advancing the simulation was counted. Timings exclude construction, worker creation and hashing. Treat small single-run differences as noise.

| Mode | Wall seconds | Simulated seconds per wall second |
|---|---:|---:|
| Reference | 66.541 | 3.054 |
| Serial C | 51.635 | 3.935 |
| Dual C | 67.092 | 3.029 |

Serial C won on all 29 builds. It saved 22.4% of execution time and increased throughput by 28.9% relative to the reference. Dual C beat the reference on 10 builds, but took 29.9% longer than serial C over the suite. The synchronization cost and remaining Python callbacks can outweigh the benefit of concurrency. No claim about the fraction due to each factor follows from these timings.

The [matrix runner](core_matrix.py) verifies 301 checkpoints in each mode, spanning boot, settling, serial requests, band and antenna keys, PTT, SPI loss and reconnection. It uses the same [snapshot fields](speed_check.py) as the earlier comparison. Each build also reproduced its saved state digest from [the original scheduler results](parallel-results.csv). In every mode there were 362,813 SPI transfers and 891 virtual EEPROM write events. A matching digest establishes agreement with this reference stimulus. It does not validate the physical model or all possible firmware inputs.

[Six independent workers](core-batch.csv) finished the same three-mode regression in 38.85 seconds versus 199.53 seconds for one worker, a 5.14x improvement in overall throughput. These two measurements include process startup, rig setup, execution and verification after input loading. All 29 saved digests matched the single-worker results. This is a throughput comparison for the full suite. It does not mean a single interactive amplifier runs five times faster.

## Full tuning and event study

[The sweep runner](core_tuning.py) samples the complex antenna impedance from a local NanoVNA-F Touchstone file at each requested frequency. The measurements used TR0003.S1P with SHA-256 4059da6d79c7fdd3cb2042ceeab8c4d05705fd9970d95e2b6e701bb27f4f64ef. It is not embedded. The virtual drive is 10 W, the capacitor placement option is source and the search observation limit is 45 seconds.

Each case starts from the same sequentially booted checkpoint. All three modes must agree exactly on the sequence of time, search state, L and C relay settings and placement, the exit summary, the event counts and the post-release state digest including the EEPROM write log. No speed measurements are inferred from this instrumented workload.

[Full results](core-tuning.csv) include 54 cases. All three modes matched for 2,134,416 search samples, 20,624 relay configuration transitions and 132 virtual EEPROM writes per mode. All 2,258,216 observed slices including setup and release had an interrupt and an SPI exchange. None reached the 45-second limit. Times below start once TUNE and PTT have both been applied and include the delay until the firmware enters search.

| Stimulus | Builds | Observed stop time | Exit state | Writes per case |
|---|---:|---:|---:|---:|
| 14.050 MHz, TR0003 | 28 | 31.343 to 31.389 s | 9 | 3 |
| 14.050 MHz, 2011 2K-FA | 1 | 15.673 s | 9 | 3 |
| 7.148 MHz control | 5 | 4.041 to 10.810 s | 9 | 3 |
| 7.148 MHz, RF muted after 2 s | 5 | 5.820 to 5.827 s | 13 | 0 |
| 1.812 MHz, modeled bare SWR 68.12 | 5 | 0.504 s | 12 | 0 |
| 7.148 MHz, Drive trip input after 2 s | 5 | 4.041 to 10.810 s | 9 | 3 |
| 7.148 MHz, SWR trip input after 2 s | 5 | 4.041 to 10.810 s | 9 | 3 |

At 14.050 MHz the sweep yielded 82.8145 + j27.4115 ohms. The 2011 build 17_05_11_A.pk1 used the PTT-first fixture and made 321 transitions. The remaining 28 builds made 625. All finished at L code 0, C code 8 and calculated SWR 1.8597. The clocks, stimulus order and detector models are fixture-dependent. These observations do not identify the cause of the duration difference.

The five additional cases per model used the June 2026 image for each of the five families. The controls were replayed separately using --control-only and merged by build and case. A default run now includes them. The symbolic Drive trip and SWR trip inputs in motherboard.py force modeled CPU1 RA14 and RA15 low respectively. Each produced a different overall digest from its control, with identical recorded stop time, final settings, transition count and write count. That is distinct from the extreme mismatch at 1.812 MHz. This experiment tests emulator scheduling. It cannot establish that an amplifier ignores a real protection signal. Analog circuitry, bias, interlocks, operating mode and board wiring require independent validation. Do not reproduce fault injection on a physical amplifier.

## When do the processors actually need to synchronize?

[The event survey](core-events.csv) wraps the existing slice boundary. It counts slices with a transfer, slices with at least one serviced interrupt and slices with neither. A quiet slice can still execute guest instructions and mutate hardware. The counts are upper bounds on candidates for skipping work, not permission to skip them.

| Phase across 29 builds | Slices | With SPI | With interrupt | Neither |
|---|---:|---:|---:|---:|
| Boot and settling | 285,380 | 241,013 | 285,351 | 29 |
| One second of Standby per build | 58,000 | 58,000 | 58,000 | 0 |

There was just one quiet slice per boot and no run of two. During startup 1,560 slices lasted 250 microseconds because of the existing Compare split rule. A local timer interrupt on one chip is distinct from an interprocessor dependency. Even counting only SPI, every observed Standby slice exchanged a word. Replacing the fixed barrier with a next-SPI-event deadline therefore offers little opportunity to combine slices in steady state. The production schedule remains unchanged.

## Scope and diagnostics

Use the reference processor loop for untested packages, alternate instruction hooks or experimental peripherals that inspect Python-side interrupt state during execution. The optional native loop targets the catalogued applications. The unit tests use small synthetic MIPS programs for Count wraparound, interrupt masks, CPU2-only vectors, chip replacement and hook errors. The C loop was verified on Windows across the full set and on x86-64 Ubuntu under WSL with the 2K-FA August 2020 A image. The original results on this page predate the new peripheral callbacks. See the linked follow-up for the Apple silicon measurements.
