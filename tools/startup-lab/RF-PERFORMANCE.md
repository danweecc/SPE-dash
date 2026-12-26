# Active RF performance, checkpoints and firmware regression tests

These changes follow the [initial real-time implementation](REALTIME.md) on the development branch. They require a rebuilt native helper and are newer than the v0.16.0 ZIP. All measurements used simulated hardware. The network test connected only to a loopback LAB2 client.

## What changed

On the Windows Ryzen 7 9700X workstation, the **median live speed was 1.62× real time**. Fast mode runs freely. Set 1× pacing for experiments where wall-clock timing matters. Speed is simulated time divided by elapsed host time, measured over four simulated seconds of RF after initialization. These short trials measure throughput under the specified load. They do not establish a sustained minimum or timing accuracy on a physical amplifier.

| 08_06_26_A_V3.pk2 workload | Earlier host time | Host times in three trials (s) | Median speed | L/C states |
|---|---:|---|---:|---:|
| Scripted STATUS and LCD | 3.947 s | 2.312, 2.295, 2.285 | 1.74× | 15 |
| SPE-dash browser and local Rust server | 4.027 s | 2.485, 2.466, 2.470 | 1.62× | 16 |

The earlier browser timing comes from the previous benchmark. In each new browser trial Chromium showed ONLINE and TX with LAB selected. Each trial included 8,000 SPI transfers. The three live runs produced 2,947, 2,946 and 2,947 outgoing UART bytes. Live polling depends on host timing, so the scripted and browser workloads differ. The second browser recording replayed to matching final fingerprints on native and Python with 39 events over 8.38 simulated seconds. The [scripted recording](tuner-replay.json) also matched after 63 events. A recording compares the final state after applying the timed inputs, without a hash at every event.

The [workload](full_load.py) uses synthetic tuner memory, simulated PTT, 10 W input, a two-point frequency-dependent antenna response, gated counter, fan and thermal models, and scope acquisition. It changes from 7,140 to 7,150 kHz three seconds into transmission. The subsequent fault and link-loss test is outside the timed interval.

## Reproduce the measurement

Use the [build prerequisites](PERFORMANCE.md) in tools/startup-lab. Use a fresh filename for each recording or profile. Supply your own package.

~~~powershell
python fast_blocks.py
$env:SPE_FAST = "native"
$fw = "D:/downloads/08_06_26_A_V3.pk2"
python full_load.py $fw
python full_load.py $fw --dashboard --save live.json
~~~

While the second command waits, start the server using the [LAB-only configuration](DASH-CHECK.md#2-start-spe-dash-in-a-second-terminal) and open the browser. The finite trial disconnects at the end. Stop the local server after the trial. Verify the recording offline.

~~~powershell
python timeline.py $fw live.json
$env:SPE_FAST = "python"
python timeline.py $fw live.json
~~~

For profiling, use a separate run. Profiling itself slows the simulator and can change the arrival times of browser requests.

~~~powershell
$env:SPE_FAST = "native"
python full_load.py $fw --profile active.prof
python -c "import pstats; pstats.Stats('active.prof').strip_dirs().sort_stats('time').print_stats(25)"
~~~

## Where the time went

The same instrumented driver ran against ce715ff and this native implementation. Counts below include only the four-second scripted RF interval. Python call counts indicate crossing and dispatch overhead. They do not measure guest instructions or the time spent in each C function.

| Profile counter | Earlier | Current |
|---|---:|---:|
| All profiler calls | 11,630,984 | 4,713,941 |
| Unicorn Python callback wrapper | 1,020,602 | 329,022 |
| Python CP0 handler | 472,365 | 32,000 |
| Device.io | 466,606 | 215,391 |
| Board.io | 401,844 | 42,358 |
| Unicorn memory read API | 112,054 | 8,000 |
| Unicorn execution calls | 68,485 | 68,485 |
| Plant updates | 8,000 | 8,000 |

* The [C callbacks](block_hook.c) handle selected CP0 operations during interrupt service. The scheduler still chooses each interrupt and restores the foreground context. The native backend reuses the saved-context allocation. Unhandled CP0 registers and foreground operations retain the reference handling.
* The paired scheduler supplies ADC inputs and delivers SPI words between CPU steps. Plain 16-channel lists can therefore be sampled in C within a step. The code still selects the channel on each conversion. Custom ADC providers keep their Python callbacks. Empty and single-word SPI queues support status and consuming reads in C. Multiword queues and directly linked peripherals retain Python handling. The interprocessor transaction, receive accounting and delivery remain in the scheduler.
* The mapped backend reads unaligned RAM directly from the shared Unicorn mapping. The native path also handles selected LCD control and register aliases, with shorter Python dispatch for I²C, GPIO and LCD data. Instruction budgets and interrupt boundaries are unchanged.
* Recheck these assumptions before adding any source that changes an input or inspects intermediate counters within a CPU step. The fallback for general use is **SPE_FAST=python**.

## Restore an initialized offline experiment

[Checkpoint](checkpoint.py) saves an in-memory branch point for one paused Rig. It covers both Unicorn contexts, RAM, peripheral registers, virtual EEPROM, queues, timing, counters and Python board state, including the plant and scope when present. Restoring discards later changes on that rig. Reacquire references to board objects after restore.

~~~python
from pathlib import Path
from checkpoint import Checkpoint
from timeline import fresh, result

r = fresh(Path("D:/downloads/08_06_26_A_V3.pk2"), {"tuner": True})
r.advance(2100)
ready = Checkpoint(r)

def trial():
    r.press(3)
    r.advance(r.time + 400)
    return result(r)

first = trial()
ready.restore()
assert trial() == first
~~~

Capture and restore only between complete steps with an offline rig. Keep the original engines, firmware and hooks intact. A CPU reset invalidates the snapshot. Flash sessions, attached observers and timeline recorders are rejected. External clients, files and wall clocks cannot be rolled back. This API is process-local and separate from the panel's EEPROM backup. Use a timeline recording for portable inputs.

## Regression suite

~~~powershell
python test_fast_blocks.py
python test_rig_checkpoint.py $fw
python test_checkpoint.py $fw
python timeline.py $fw tuner-replay.json
python speed_matrix.py $menuLab $pk5 $pk2016 $pk2017
python rf_regression.py $menuLab $pk5 $pk2016 $pk2017
~~~

Use a Menu Lab folder with the first 25 packages, followed by paths to 08_06_26_A_T.pk5, 16_03_16_A_3s.pk1 and 11_10_17_C_3s.pk1. Keep private inputs outside Git. Avoid simultaneous benchmarks while the four workers run.

The [standard matrix](speed_matrix.py) compared full Python with native at six points per build, with 168 matches. The [extended matrix](rf_regression.py) compared hybrid and native at 11 points per build, with 308 matches. Hybrid shares native block accounting and mapped memory. It uses Python interrupt and peripheral handlers. The [baseline CSV](rf-regression.csv) also checks activity counts on subsequent runs. Inspect any differences before updating that file.

The extended checks include startup, STATUS, LCD, BAND+, BAND−, ANT, TUNE with PTT, SWR input assertion, thermal input, SPI interruption and recovery. The test perturbs both EEPROM copies before rollback and repeats the protection stimulus from an active checkpoint. It compares processor and device fingerprints and the EEPROM write history. The CSV write count is cumulative through the ANT step, including startup. Agreement measures repeatability and backend equivalence. It does not imply that every command was accepted, that each protection input latched an alarm, or that EEPROM stayed unchanged.

**Why two RF fixtures?** Using June RAM offsets to infer TX and antenna routing gave zero forward power on many earlier builds. The cross-build test instead uses the detector counts from [the tuner window study](tune_windows.py), a 7,140 kHz counter stimulus and the expander's L, C and side outputs over 1,450 ms. It measures activity under a constant detector response. It cannot establish convergence. The thermal test separately starts the simulated sensor hot and verifies the ADC stimulus. The frequency-dependent closed-loop speed result applies only to the June V3 PK2 fixture.

**2011 2K-FA follow-up.** The [paired test](PAIRED-ATU.md#why-the-2011-2k-fa-looked-idle) traced this to standby key admission. The earlier observation follows. The 17_05_11_A.pk1 build produced three distinct decoded relay states and 2,560 AN0 conversions. The other 27 produced 20–22 states. Both backends agreed. With virtual TX established before TUNE, the same build performs a search and saves its selection.
