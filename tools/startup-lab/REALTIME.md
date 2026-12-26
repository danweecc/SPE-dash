# Real-time execution and repeatable experiments

[Native PIC32 processor loop](CORE-LOOP.md) covers the faster serial C option, threaded execution, independent amplifier workers, synchronization measurements and full tuning replays.

This is development work after [Startup Lab 0.16.0](https://github.com/danweecc/SPE-dash/releases/tag/startup-lab-v0.16.0). Rebuild the optional native helper in this checkout. The older ZIP does not contain these updates. All examples use a simulated board. Keep the dashboard on LAB, with a separate configuration. No physical amplifier, USB driver or firmware upload is involved.

For newer paired RF experiments and persistent simulator states, see [the current guide](PAIRED-ATU.md).

[Parallel CPU execution](PARALLEL.md) covers the optional two-thread scheduler, native builds on Windows, macOS and Linux, and accuracy and timing comparisons across 29 firmware builds. Sequential execution remains the default.

## Quick start

Start in tools/startup-lab with Python 3.12, 64-bit Unicorn 2.1.4 and GCC as described in [the build guide](PERFORMANCE.md). Stop any process using the old helper before rebuilding.

~~~powershell
python fast_blocks.py
python test_fast_blocks.py
$env:SPE_FAST = "native"
$fw = "D:/downloads/08_06_26_A_V3.pk2"
python timeline.py $fw tuner-replay.json
python full_load.py $fw --save my-trial.json
python timeline.py $fw my-trial.json
~~~

The supplied [example recording](tuner-replay.json) contains timed inputs, a package fingerprint and expected output digests. Supply your own matching package. A successful replay reports **63 events, 6880.0 ms, match**. To check against the reference, repeat the replay with SPE_FAST set to python. Use new output names each time.

## Pace the board or run unrestricted

In the graphical panel select **1×** alongside Fast and the existing slower settings. Pause and single-step are still available. Resuming establishes a fresh wall-clock origin. Fast runs unrestricted. In the headless simulator use the following command.

~~~powershell
python serve_lab.py $fw --native --realtime --timing --record my-session.json
~~~

Connect [SPE-dash over LAB2](DASH-CHECK.md). Stop the simulator with Ctrl+C to finish the recording. Alternatively add **--until-ms 12000** to stop at an absolute simulated time of 12 seconds, including boot. Then run **python timeline.py $fw my-session.json**. A session without a connected client may contain no serial events.

The pacer compares the simulated time with one monotonic host clock. It limits how far the guest can advance and never skips a simulation step. If the host falls behind, throughput depends on available processing time. The panel catches up over subsequent UI frames. The Rust LAB2 client still schedules serial operations using guest time.

## Full-load test

The default scenario in [full_load.py](full_load.py) uses synthetic tuner memory for the June 2026 V3 1.3K-FA image. The two-point synthetic antenna response on ANT1 is interpolated in complex reflection space. The test arms TUNE with a 125 ms key closure, waits for the firmware, keys PTT and drives 10 W at 7140 kHz. At three seconds it moves to 7150 kHz. The thermal model, fan feedback, gated frequency counter, ADCs, paired firmware and oscilloscope run together. The timed section spans four seconds of simulated transmission. The fixture then releases PTT and exercises a 30 ms simulated RD9 fault and SPI interruption before recovery.

The scripted trial sends STATUS every 100 simulated ms and LCD every 300 ms with a 50 ms offset. To use actual dashboard traffic, stop other bridge listeners, start **python full_load.py $fw --dashboard --save dashboard.json** and connect the web dashboard with the [dedicated LAB command](DASH-CHECK.md#2-start-spe-dash-in-a-second-terminal). The test waits for LAB2, allows 1.5 simulated seconds for polling and then starts. Leave the controls alone for comparable results. The finite trial closes its socket at the end. A server reconnect message is expected. Replay the saved file offline without a server.

### Initial measurements before the RF optimization

See [active RF performance](RF-PERFORMANCE.md) for current timing, checkpoints and cross-build comparisons.

This Windows workstation uses a Ryzen 7 9700X. Rates are guest seconds divided by host seconds. The five-second scenario uses 09_11_21_B_V3.pk2. The RF test uses 08_06_26_A_V3.pk2. These workloads exercise different firmware paths.

| Workload | Guest seconds | Host seconds | Real-time factor |
|---|---:|---:|---:|
| Five-second reference benchmark, Python | 5 | 18.111 | 0.28× |
| Previous native backend, median | 5 | 4.252 | 1.18× |
| New native backend, median | 5 | 2.763 | 1.81× |
| Scripted RF and ATU trial | 4 | 3.869 | 1.03× |
| Same trial with live SPE-dash browser | 4 | 4.027 | 0.99× |

[Three complete standard runs](realtime-results.csv) took 2.763, 2.808 and 2.756 host seconds. Each matched all nine reference checkpoints. The scripted full-load trial recorded 15 distinct L/C states, including 12 before the frequency change, 8,000 SPI transfers and 5,986 outgoing serial bytes. A second scripted run took 3.987 seconds. The live dashboard showed TX, exercised 16 L/C states and received a session with 2,945 guest TX bytes. Its 39 recorded events replayed to the same final fingerprints in the native and Python implementations. These runs demonstrate near-real-time operation under this load. They do not establish a guaranteed minimum speed or a match to physical amplifier timing.

## How the acceleration works

[The C hook](block_hook.c) services the frequently polled I²C control and status registers, selected interrupt aliases, static ADC accesses and other registers with simple side effects. CPU2 input ports D and F are sampled after board updates at the start of each CPU step, including input overrides. The model changes those external pins between steps. Each guest read still takes place. The [RF acceleration update](RF-PERFORMANCE.md) handles plain-list ADC conversions and single-word SPI receive queues in C. Custom ADC providers, multiword queues, keypad scanning, UART, SPI delivery and EEPROM operations retain Python handlers. C tracks the ten most recent I/O operations in order. Simple diagnostic visits are counted in C after their first Python observation. The register-dependent event probe remains in Python.

During 450 simulated ms of standby, the number of calls to Device.io fell from 163,513 to 36,405. Python profiler calls fell from 1,433,856 to 719,280. Both profiles recorded 5,400 Unicorn executions. The firmware instruction budgets, interrupt boundaries and model timebase are unchanged. Use SPE_FAST=hybrid to keep native block tracking with the older Python peripheral callbacks, or SPE_FAST=python for the full reference path.

The [28-build comparison](speed-matrix.csv) was repeated with the new native paths. All 168 sampled checkpoints matched. This evidence covers the measured scenarios. A new within-slice input source or a change to a reference peripheral handler must also be checked against the native implementation.

## Recording format and limits

[Recording](timeline.py) wraps the headless rig's UART and connector calls. It records inputs after bridge decoding, in order at half-millisecond boundaries, including simultaneous events. It does not capture arbitrary clicks or edits in the separate Tk panel. To create a custom experiment, use Recording.input for each external action, as in full_load.py.

| Input | Arguments |
|---|---|
| uart | Zero-based UART index, peer CPU flag, hex bytes |
| line | Connector index, asserted state, optional pulse duration |
| key | List of key numbers, hold duration in simulated ms |
| ptt | Input mask, with 0 for release |
| link | Whether SPI delivery is enabled |
| fault | Model fault name, enabled flag |
| load | Rows of kHz and real/imaginary S11, initial frequency in kHz, power in watts |
| rf | New frequency in kHz, power in watts, enabled flag |

Each recording starts from a fresh fixture. The comparison includes the final [reference snapshot](speed_check.py), connector and fault states, and selected RF, thermal and counter state when present. It includes the retained SPI trace, limited to the most recent 120,000 transfers. It does not preserve every transient, GUI frame or wall-clock delay. Input bytes may contain private settings. Review recordings before sharing.

A different package is refused by default. Use **python timeline.py D:/downloads/15_04_26_A_V3.pk2 tuner-replay.json --other** for an intentional April/June comparison. The test reports differing groups instead of requiring equality. These two builds use the same synthetic tuner fixture. The recorded June trial differed on April in SPI, CPU1 execution state and CPU1 RAM. Different code addresses alone can affect these fingerprints, so investigate the underlying traces before attributing a behavioural change.
