# Paired RF experiments and named simulator states

Use the development checkout of Startup Lab after v0.16.0. These tests run the two catalogued PIC32 applications on a simulated board. The 28 packages cover the 1.3K-FA, 1.5K-FA, Taurus variants and 2K-FA. The older 1K-FA has a different architecture and is outside this suite.

> [!WARNING]
> Keep these experiments in the simulator. Only virtual inputs and virtual EEPROM were used. The load sweep includes severe mismatches, intentional loss of drive and protection stimuli. These are unsuitable as operating procedures for physical amplifiers. No bootloader, recovery or hardware safety claims follow from them.

[ATU load map](atu-load-map.html) · [28-build results](closed-loop.csv) · [Firmware-level ATU analysis](../../docs/swr-atu/ATU-report.md) · [Feedback model](MODELS.md) · [Performance](RF-PERFORMANCE.md)

## Run a first experiment

Start in tools/startup-lab. Use a supported package from your own archive. The default Python backend works without the optional native helper. For larger batches use the [native build instructions](PERFORMANCE.md).

~~~powershell
$fw = "D:/downloads/08_06_26_A_V3.pk2"
python fast_blocks.py
$env:SPE_FAST = "native"
python panel.py $fw
~~~

1. Let the firmware reach standby. Open **RF & I/O** and assign an S11 sweep or a simulated 50 Ω termination to the antenna shown by the amplifier. The amplifier needs a valid antenna assignment. An erased EEPROM can leave the ATU bypassed. For repeatable experiments with seeded memories use the batch command below.
2. Select the same input as the front panel. Set the source frequency, input power and synthetic gain. Apply sends the optional CAT message. PTT and RF enable are separate controls. A missing or out-of-range load suppresses RF. The frequency shown for CAT may differ from the source frequency.
3. With TCP disabled, choose **Save state**. It pauses the board. Pick a new filename such as before-tune.sperig. Existing files are protected from replacement. Try a change, then use **Load state** and confirm the time and PTT mask. The restored board stays paused for inspection. Reopen RF & I/O to see the restored source. Use Step or Run.
4. When testing SPE-dash, keep LAB selected as described in [DASH-CHECK.md](DASH-CHECK.md). Disconnect the client and disable the bridge before changing simulator time. A previously connected client cannot rewind its state.

### What a saved state contains

The [disk format](rig_state.py) stores the application pair's SHA-256 identifiers, execution backend, PC, HI, LO, general registers, modeled CP0 state, RAM, peripheral memory, virtual EEPROM, pending data, board, RF and timing state, loaded profiles and available scope history. It creates fresh Unicorn engines with the selected images, restores the data and checks the [state fingerprints](timeline.py) before replacing the panel rig. It never imports a saved native context or a function pointer. The panel reattaches the current virtual flash after checking image identity.

Use the same build of the simulator, package and backend. The snapshot omits application images, bootloader and flash installation history, external connections, fresh wall-clock deadlines and sound playback. Disable recording, observer and heat override before saving. A live audio player is unsupported. Use your own trusted states only. The checksum detects accidental damage. It cannot authenticate a file. Treat snapshots as private because they can contain settings, calibration, RAM, antenna measurements and serial history. The uncompressed limit is 128 MiB.

For same-process branching, use [Checkpoint](checkpoint.py). For a headless disk round trip, use the following with an initialized offline rig called r. Panel saves also include UI controls.

~~~python
from rig_state import save, load

save(r, "ready.sperig")
restored, controls = load(r.images, "ready.sperig")
restored.advance(restored.time + 100)
~~~

These snapshots capture the modeled machine between complete steps. They cannot reproduce every internal detail of Unicorn or unmodeled hardware. The tests compare continuation on fresh engines, including active TX, and reject wrong firmware, damaged files and overwriting an existing state.

## How the RF model selects its inputs

[rf-layouts.json](rf-layouts.json) contains 27 CPU1 layouts for 28 package pairs. The June V3 PK2 and PK3 packages share CPU1. Selection uses the exact application hash. [rf_layout.py](rf_layout.py) resolves the active input and table entry. Previously the live RF bench used June V3 constants regardless of RAM layout and was restricted to three packages.

| Field | Evidence and use |
|---|---|
| TX and OPERATE | Alarm and PA maps, verified during a simulated input 2 transmission and release. |
| Power | Existing CPU1 SPI class 35 bits 5–4, checked before and after POWER. The Taurus PK5 step was 1 to 0 in this fixture. A code does not establish a calibrated output level. |
| L/C and side | Tuner working record plus offsets 2, 6 and 8. C is little-endian. Relay commands are independently sampled from the expander. |
| Bypass | Matched CPU1 GP-relative references against the V3 bypass path. All 28 erased fixtures showed 1b on the LCD with the byte set. All 28 seeded fixtures cleared it. The model uses bare impedance when asserted. Electrical contact timing and physical wiring remain hypotheses. |
| Frequency | Supplied 14,250 and 7,111 kHz via virtual CAT1, then 18,125 and 10,125 via CAT2. Several older releases use a shared active field, so only the currently selected input is refreshed from it. |
| Band | Matched band changes on each input. Input records are spaced 16 bytes on the 2011 2K, 20 on many releases and 22 on several later releases. |
| Assignment | Smaller units use bank and band. The 2K uses input and band, with 10 entries per input in 2011 and 11 on later tested releases. The selector in the upper nibble indexes the antenna nibbles. Empty and unknown routes have no usable load. |
| CPU2 fans | [Measured responses](fan-response.csv) to repeated AN5 levels 72, 210 and 72. Auto uses the command halfwords read by the capture handlers where identified. Other versions use OC1 and OC3 PWM, shared OC1 on the 2K, or OC3 for the 2015 PK2. Shared and Dual overrides remain available. The RPM and temperature models are illustrative. |

The heat test supplied synthetic tach edges. PR3 varied from 449 to 1439. The 2K images held OC1 at 1439 through the final 800 ms at the lower stimulus. That window does not establish a permanent latch. On the 2015 PK2 only OC3 responded in the test. Treat the assumed grouping of physical fans separately from the measured commands.

## Why the 2011 2K-FA looked idle

The three states in the [fixed-detector regression](rf-regression.csv) were consistent with a recall, including separate L and C updates. The original test pressed TUNE on the standby screen. The application stayed in state 15. Extending the observation to five seconds after PTT did not start a search.

In 17_05_11_A.pk1 CPU1 at application offsets +EB68 through +EB9C, the handler gates on the byte at 0x379. It admits screen 1, or screen 8 with the additional byte at 0x2C9 set, then checks TX at 0x2C1 before setting 0x2C6. The ordinary standby test observed screen 0. With virtual TX established the observed screen was 1. The screen 8 alternative is a static observation. The [earlier ATU trace](../../docs/swr-atu/ATU-report.md) also identified its longer start interval.

| Sequence at 7,140 kHz, 100 − j30 Ω | First active state | State at stop | Distinct relay states | Modeled final SWR | EEPROM writes |
|---|---:|---:|---:|---:|---:|
| 2011 TUNE, then PTT 500 ms later | None by 3.5 s | 15 | 3 | 2.2221 | 0 |
| 2011 PTT and virtual drive, then TUNE 300 ms later | 1,522.5 ms | 9 | 112 | 1.0310 | 3 |
| 2016 2K, TUNE first | 503 ms | 9 | 64 | 1.0178 | 3 |
| June 2026 V3 PK2, TUNE first | 503 ms | 9 | 42 | 1.0800 | 3 |

Time starts when the second control is asserted. The 2011 successful trial entered state 9 at 11,723.5 ms. The remaining 27 builds ran with TUNE first. The two procedures are **simulator fixtures**. The evidence does not establish an exact minimum key delay.

Each successful run's EEPROM bytes decoded to its reported L, C and side. In this fixture 27 packages used 0x104B4–0x104B6. The June Taurus PK5 used 0x104F0–0x104F2. Never assume these offsets apply to another frequency, bank, input or antenna.

## Run the automatic ATU tests

[paired_atu.py](paired_atu.py) runs the complete paired application with synthetic EEPROM and a bounded virtual RF source. Each point starts from an initialized checkpoint. [characterize.py](characterize.py) remains available for isolated routine experiments. The new driver accepts the same [sweep reader](sweep.py) for 50 Ω Touchstone S11, Studio complex S11 CSV and complex impedance CSV. Interpolation is in reflection coefficient space. Non-passive neighbors and out-of-range samples are rejected.

~~~powershell
python paired_atu.py $fw example.csv --khz 7140 --limit 20000
python paired_atu.py $fw synthetic.csv --grid --khz 7140 7150 --workers 3 --limit 30000
python paired_atu.py $fw opposite.csv --grid --khz 7140 7150 --workers 3 --limit 30000 --side0 load
$s = "D:/downloads/TR0003.S1P"
python paired_atu.py $fw samples.csv --sweep $s --khz 7032 7090 7148 7206 7264 --limit 20000
python paired_atu.py $fw loss.csv --sweep $s --khz 7148 --loss-after 2000
~~~

Use new output names. The default is three synthetic loads per frequency with a 16,000 ms bound. Increase the bound for slow matches. Use --order tune-first or --order ptt-first to override automatic sequence selection. The initial memory is a 40 m test fixture. For other bands verify the recalled record and antenna before drawing conclusions.

**Interpreting the CSV.** The firmware executes at 0.5 ms outer steps. first_ms is the first modeled RF sample in an active state, including admission. stop_ms ends at the first observed transition out of the active states, the configured limit, or 3.5 seconds without entry. A limit is inconclusive. State 9 is completion, 12 is the high antenna SWR admission rejection and 13 is loss of usable input. The minimum uses modeled instantaneous impedance, including switching intervals. Firmware measurement windows, detector quantization and selection rules can give another answer. final_SWR and the L/C codes are sampled 150 ms after a state exit. An abort can still be waiting for a queued recall. Blank SWR means no drive. EEPROM counts include a further 500 ms after PTT release. A write can repeat an existing byte. changed_offsets lists only differences. Relay bit counts are sampled expander command changes while drive is present. These are neither mechanical operations nor relay lifetime estimates.

## Synthetic load map

[Open the interactive comparison locally](atu-load-map.html). Download the HTML if the viewer displays source. It contains the results, runs offline and requires no firmware. Select frequency, shunt placement and metric. Click a cell to see its terminal state, timing, relay codes, EEPROM counts and the alternate outcome. To regenerate, run **python plot_atu.py** in this directory.

Each set uses 100 complex loads on the June 2026 1.3K-FA V3 at 10 W of virtual input power. The [source-side set](atu-grid.csv) used a 20 s bound and the [load-side set](atu-grid-load.csv) used 30 s. Side zero defines the assumed shunt location and side one reverses it. The 7,140 and 7,150 kHz fixtures recall different starting codes (4/22 and 12/90), so a difference cannot be attributed solely to the 10 kHz change.

| Side 0 | kHz | Saved | Rejected | Median completed time | Longest completed time | Saved with modeled SWR ≥ 2 |
|---|---:|---:|---:|---:|---:|---:|
| Source | 7140 | 73 | 27 | 9.918 s | 18.801 s | 16 |
| Source | 7150 | 73 | 27 | 9.824 s | 17.344 s | 13 |
| Load | 7140 | 73 | 27 | 11.140 s | 18.613 s | 7 |
| Load | 7150 | 73 | 27 | 9.777 s | 18.331 s | 7 |

* All 292 state 9 exits wrote three bytes. All 108 state 12 exits made zero writes. No grid point reached its time bound. These discrete samples cannot exclude a stall under other conditions.
* 43 completed runs saved a modeled SWR of 2.0 or more. The maximum time occurred at 32 + j0 Ω, starting at bare SWR 1.5625. The simulator counted 361 changes of the expander output tuple over 18.801 s before a 1.4771 result. A modest mismatch can therefore produce a long search.
* In 188 completed runs the final modeled value exceeded the lowest instantaneous modeled value during the search. Settling, sample windows and quantization matter. This comparison cannot establish which candidates the firmware measured. An ideal 50 Ω load produced 1.0145 after tuning in all four trials.
* There is no physical calibration of either placement. Better aggregate results for one hypothesis are insufficient to establish which side the real relays select.

## Measured NanoVNA-F input

Five points from the local TR0003.S1P were applied to the June V3 PK2 simulation. These are measured loads driving synthetic feedback. The amplifier results are simulated. The original sweep is private. [Source assumption](tr0003-source.csv) · [Load assumption](tr0003-load.csv) · [Loss of RF](tr0003-loss.csv)

| kHz | Bare SWR | Side 0 at source, final SWR | Seconds | Side 0 at load, final SWR | Seconds |
|---|---:|---:|---:|---:|---:|
| 7032 | 1.4765 | 1.4765 | 14.571 | 1.4383 | 16.122 |
| 7090 | 1.6976 | 1.0173 | 6.861 | 1.0173 | 9.306 |
| 7148 | 2.0256 | 1.0165 | 10.810 | 1.0165 | 4.323 |
| 7206 | 2.4435 | 1.0249 | 11.046 | 1.0249 | 10.999 |
| 7264 | 2.9600 | 1.2957 | 8.978 | 1.2957 | 8.978 |

At 7,148 kHz, muting RF two seconds after PTT while keeping PTT asserted produced state 13 at 5.827 s, 3.827 seconds after loss. There were zero EEPROM writes. The working codes still visible in the short observation window are not a saved match.

## Repeat the checks

Use the private arguments [described in the performance guide](RF-PERFORMANCE.md#regression-suite). For the panel tests use the June 2026 V3 PK2 package.

~~~powershell
python test_rig_state.py $fw
python test_rig_checkpoint.py $fw
python test_rf_layout.py $menuLab $pk5 $pk2016 $pk2017
python test_paired_atu.py $menuLab $pk5 $pk2016 $pk2017
python fan_response.py $menuLab $pk5 $pk2016 $pk2017
python rf_regression.py $menuLab $pk5 $pk2016 $pk2017
~~~

The layout check changes band through CAT on both inputs, checks POWER, OPERATE and TX, saves during input 2 transmission and compares release on a newly constructed pair. The closed-loop check reads the virtual EEPROM after PTT release. The fixed-detector comparison retains TUNE first across all releases as a separate test. Only the paired test accounts for the 2011 activation order.

## Endurance with a connected dashboard

Use the native setup above with 08_06_26_A_V3.pk2. Close any other LAB server or panel using port 17332. Prepare the [SPE-dash terminal](DASH-CHECK.md#2-start-spe-dash-in-a-second-terminal) before starting the timer.

~~~powershell
python -m pip install psutil
python endurance.py $fw 30 new-run.csv
~~~

Within 60 seconds start the local server with LAB selected, then open its dashboard and check ONLINE. Leave the controls alone. The output filename must be new. The script stops if LAB2 disconnects early. On completion it closes the socket, so a final disconnect is expected. Stop the server before repeating.

Every 30 seconds the test requests TUNE at 2 s, asserts PTT at 2.5 s, alternates the source between 7,140 and 7,150 kHz at 5.5 s and releases PTT at 8 s. Input loss during a search can produce a no-power warning. Temperature is set to 65 °C at 10 s and 24 °C at 13 s. The model interrupts SPI at 17 s and pulls RD9 low at 20 s, each for 30 ms. These are virtual stimuli. The client connection stays open during the SPI interruption.

[Per-cycle measurements](soak.csv) include cumulative simulated and elapsed host seconds, the largest scheduling delay sampled before each 5 ms pacing wait, process working set, outgoing UART bytes, SPI slots, RF duration, distinct L/C states under RF and temperature extremes. SPI slots count scheduled exchanges including the loss interval. Scheduling delay measures how late the simulator ran on this host. It is independent of the dashboard polling interval and does not measure physical relay latency.

On the same Windows host as the [speed trials](RF-PERFORMANCE.md), the native June V3 model completed all 60 cycles in 1,800.000 wall seconds at 1× pacing. It logged 3,600,000 SPI slots and 1,704,637 UART bytes. The largest sampled delay was 82.98 ms. The working set reached 69.80 MiB at one minute and 73.96 MiB at the end. This run does not establish a long-term memory bound.

With the local Rust server and Chromium, all 894 browser checks before shutdown showed ONLINE and 159 also showed TX. The server reported 60 tuning completions and 60 no-power warnings. The only serial EOF and offline sample followed the programmed close at 30 minutes. The run used the existing June profile before the expanded firmware lookup was applied. It tests sustained 1× operation on one package. The 1.62× figure is from separate short unpaced trials.

A separate 60-second browser repeat using the expanded lookup matched the first two rows for UART bytes, SPI slots, RF duration, distinct L/C counts and temperature extremes. The largest sampled delay in that repeat was 2.52 ms.

## TR0003 across nine HF bands

[130 trials](tr0003-bands.csv) · [Extended 14,050 kHz test](tr0003-14050.csv)

The 501-point sweep spans 1–30 MHz at 58 kHz intervals. The runner selects passive, whole-kHz measured points in the nine HF windows listed in [multiband_atu.py](multiband_atu.py). No interpolation between samples or inference about the rest of a band is needed. The windows are simulator coverage choices. At 160 m the reflection magnitude approaches unity, so small measurement errors have a large effect on calculated SWR.

~~~powershell
$sweep = "D:/downloads/TR0003.S1P"
python multiband_atu.py $fw $sweep bands.csv --workers 8
python multiband_atu.py $fw $sweep longer.csv --khz 14050 --limit 120000
~~~

Each point starts on a freshly seeded virtual 1.3K-FA running 08_06_26_A_V3.pk2. The test sends virtual CI-V and checks CPU1 frequency, band, input 1, bank A, ANT1 and bypass before taking a checkpoint. Both capacitor hypotheses start from that checkpoint with 10 W of simulated drive. Replacing a load invalidates the cached antenna selection, and the runner checks actual model impedance and frequency at first RF. At all five 40 m frequencies both hypotheses reproduced the earlier final SWR, relay codes and EEPROM offsets. The extra CI-V setup shifted measured search durations by 8 ms.

| Band | Points | Bare SWR | Saved by 30 s | State 12 | Still active |
|---|---:|---:|---:|---:|---:|
| 160 m | 4 | 68.12–241.26 | 0 | 4 | 0 |
| 80 m | 8 | 3.72–5.88 | 0 | 8 | 0 |
| 40 m | 5 | 1.48–2.96 | 5 | 0 | 0 |
| 30 m | 1 | 3.28 | 1 | 0 | 0 |
| 20 m | 6 | 1.92–3.23 | 5 | 0 | 1 |
| 17 m | 2 | 6.15–6.63 | 0 | 2 | 0 |
| 15 m | 8 | 2.81–4.71 | 4 | 4 | 0 |
| 12 m | 2 | 2.82–2.94 | 2 | 0 | 0 |
| 10 m | 29 | 4.38–7.90 | 0 | 29 | 0 |

The two hypotheses agreed on outcome category at all 65 points. Each state 9 result issued three virtual EEPROM writes. A save does not guarantee low SWR. At 10,106 kHz both runs saved a modeled 2.395 match. All 94 state 12 trials exited at 504 ms without a write. The 30 s and 120 s limits belong to the test harness. For rows marked limit the SWR and relay readings are instantaneous, taken before the harness releases PTT.

At **14,050 kHz** the measured load was 82.8145 + j27.4115 Ω. Both runs were in state 5 after 30 s with 598 changes of relay code. With the longer budget both finished in state 9 at **31.358 s** after PTT, after 625 transitions among 55 distinct codes. Both saved L=0, C=8, side=0 at virtual offsets 0x104DE–0x104E0. Modeled SWR fell from 1.9209 to 1.8597. The lowest instantaneous model value was 1.8378, which need not coincide with a settled firmware measurement. This is a reproducible long finite search. It provides a simulator regression case for investigating repeated relay settings. Physical contact movement and timing have not been measured.

[Follow the 625 commands, compare all 28 builds and test the C search](SEARCH-14050.md).
