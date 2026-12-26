# Running both PIC32s in parallel

[Native PIC32 processor loop](CORE-LOOP.md) covers the faster serial C option, threaded execution, independent amplifier workers, synchronization measurements and full tuning replays.

The normal native scheduler remains the faster choice in the Windows comparison below. The optional parallel scheduler is for offline experiments with two independent Unicorn engines. It uses the same simulated board, firmware and instruction budgets.

## Timing results

The timings below exclude worker setup and snapshot hashing. The Windows test used a Ryzen 7 9700X, 64-bit Python 3.12.9 and Unicorn 2.1.4. Builds were timed one at a time. Times are host seconds.

| Workload | Sequential (s) | Parallel (s) | Extra wall time |
|---|---:|---:|---:|
| Windows, all 29 builds, one pass | 62.573 | 86.944 | 38.9% |
| Windows, 2K, median of three | 1.3023 | 1.8481 | 41.9% |
| macOS, 2K, median of three | 1.0458 | 1.3554 | 29.6% |

Across the Windows library, sequential execution ran at 3.25x real time and parallel at 2.34x. Both full passes agreed on all checkpoint digests. The table and CSV use the second pass to avoid other local tests running during timing. No build showed a speedup on either pass.

An additional Apple M2 Pro run used Apple Clang, arm64 Python 3.12.3 and Unicorn 2.1.4. The native helper built as a dylib and all five native and worker tests passed. The configured 13_08_20_A.pk1 trial produced the same digest on Windows, macOS and Ubuntu under WSL. The Mac test covered one build. All 29 were tested on Windows.

The two chips can overlap native work, but the simulation must synchronize about 2,000 times per simulated second. In a separate Windows probe, 10,000 empty dispatches took about 52 ms. In a five-second 2K run, over 200,000 peripheral accesses still delegated to Python. This leaves substantial interpreter and thread coordination overhead. These probes do not isolate the cost of each source of contention. Keep sequential execution for interactive use. For independent trials, use separate processes as in the existing matrix tools.

## Accuracy results

The 29 builds include 13 for the 1.3K-FA, seven for the 1.5K-FA, six for the 2K-FA, two for the 1.5K-FA Taurus and one for the 1K-FA Taurus. The separate recovery package is outside this set.

* All 301 checkpoints matched across 203.2 simulated seconds per mode. Each mode recorded 362,813 SPI transfers and 891 virtual EEPROM write events. Repeated writes count even when the value is unchanged.
* All 116,000 tuning samples matched across 29 two-second search windows. The traces included 842 changes in relay configuration. Each build reached the observation limit with no EEPROM writes recorded in this tuning trial.
* These tests do not establish equivalence for every input, custom hook or failure path. Do not use their wall times to infer physical relay timing.

## Build

Use 64-bit Python 3.12 and a matching native compiler. Start in tools/startup-lab with an activated private virtual environment. Windows uses GCC, macOS uses Apple Clang and Linux uses GCC by default. CC can name a compiler executable. Rebuild the helper locally after updating this checkout. Stop processes that have the old helper loaded before replacing it.

~~~sh
python -m pip install -r requirements.txt
python fast_blocks.py
python -m unittest test_fast_blocks test_parallel_pair
~~~

The output is .native/block.dll, .native/block.dylib or .native/block.so. The thread tests use a two-party barrier, so a sequential implementation cannot pass just by returning identical simulated data.

## Compare a single package or a library

Supply a local package with the original filename or a directory containing the 29 catalogued builds. The runner checks hashes before creating a new CSV. Use a fresh output name each time. Fixtures are synthetic and do not use serial ports or a real amplifier.

~~~sh
python parallel_matrix.py "/path/to/13_08_20_A.pk1" one.csv --repeats 3
python parallel_matrix.py "/path/to/firmware" timings.csv
python parallel_matrix.py "/path/to/firmware" tuning.csv --tuning
~~~

The runner selects the native backend for both modes. The timing test alternates which mode goes first by catalog ID and repetition. A speedup above 1 means parallel is faster. Each repetition gets a fresh rig. Only calls advancing simulated time are timed. Startup of the host worker, rig creation and verification are excluded. The CSV contains wall times in seconds and a digest of the matching reference. Snapshots are compared in memory and a mismatch stops the run. A partial CSV is not a pass.

## Use in an offline experiment

Set SPE_FAST=native before creating the rig, for example with export SPE_FAST=native on macOS or Linux.

~~~python
from pathlib import Path
from lab import Rig

rig = Rig(Path("13_08_20_A.pk1"))
with rig.parallel():
    rig.advance(2500)
    print(*rig.m.screen(), sep="\n")
# Back to sequential mode. Time and state are preserved.
rig.advance(3000)
~~~

The thread entering the context owns the scheduler and runs CPU1. A persistent CPU2 thread enters the C worker loop. Python creates the thread to keep a stable Python thread state for hooks. The C mailbox and completion barrier use Windows condition variables or POSIX pthreads. The worker and owner call the same Device.step implementations as the reference. Unicorn executes native code concurrently when Python permits. Python callbacks and interrupt setup still contend for the interpreter lock.

Board inputs are prepared before dispatch. Both chips finish before time advances, observations are taken and SPI words are exchanged. The usual 500 microsecond slices and 250 microsecond timer splits are unchanged. No polling loops or interrupts are skipped. The owner joins the worker on exit, including after a chip exception. Discard the rig after a chip fault because part of a slice can already have executed.

Use only independent chips and chip-local hooks. Do not access the rig concurrently, call into the other engine from a callback or attach direct partner links. Pause outside the context to save or restore an in-process checkpoint.

## What is compared

The [startup and control results](parallel-results.csv) cover boot, an extra settling interval when needed, status, LCD, band up and down, antenna, PTT assertion and release, SPI interruption and reconnection. Each build must reach Standby. The same serial stimulus may be ignored on some configurations. Equality means both schedulers behaved alike. It does not establish that every command had an effect.

Each checkpoint includes MIPS registers, CP0 state, interrupt counts, block coverage, RAM, peripheral memory, GPIO and sampled data, display, LEDs, EEPROM and its write history, UART buffers and SPI history. See [snapshot](speed_check.py) for the exact fields. The two modes share emulator code, so agreement alone cannot establish physical hardware accuracy.

The [RF comparison](parallel-atu.csv) starts from a sequentially booted checkpoint for each build. Both modes see the same simulated 10 W drive at 14.050 MHz and a synthetic 25 + j18 ohm load. Each sample records simulated time, search state, L, C and capacitor placement. The test compares the sample sequence, tuning summary and final snapshot after releasing PTT. A limit result means the test window ended after two seconds of observation. It does not imply that the firmware timed out or that a complete tuning cycle was verified.
