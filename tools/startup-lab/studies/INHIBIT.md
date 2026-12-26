# RA7 and interrupted RF switching

> Archived offline study. The original workspace scripts and raw files mentioned below are only partly included here. See the [current experiments](../SWITCHING.md) and [safety guidance](../GUIDE.md).

SPE Startup Lab 0.13.0 • 25 packages, both application images • 51 virtual board runs

[Logic viewer](inhibit.html) · [Build comparison](inhibit-overview.csv) · [425 stage records](inhibit-stages.csv) · [MIPS sites](inhibit-map.csv) · [Model sensitivity](inhibit-contacts.csv)

## Interpretation

**CPU1 RA7 behaves like a timed switching guard.** Low pulses bracket changes between receive and transmit, and changes in the selected tuning network. In nine applications CPU1 initializes the latch high, then explicitly clears and sets bit 7 of LATA. No corresponding edge was observed on CPU2. The other sixteen packages showed neither this pulse pattern nor the matching direct bit-manipulation sequence. A zero in the raw snapshot for an unobserved port is a default, not a measured voltage.

This output does not track bias directly. It can go low with bias already withdrawn and return high with bias still withdrawn. Conversely both SWR and input overdrive alarms removed the bias request without a new RA7 edge. It does not indicate completion of I2C either. The signal returns high while the simulated bus is still busy. The most defensible emulator representation is an independent digital output, with its effect on RF explicitly selectable.

The [1.3K third-series block diagram, p. 13](https://www.spetlc.com/images/download/1.3K-FA/User.Manual.EXPERT.1.3K-FA-EN-rev.3.0.Third.Series.pdf#page=13) describes ALC and relay paths without a CPU pin mapping. The lab mapping of [the 2011 2K drawings](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf) leaves package pin 92 unassigned. That firmware lacks the pulse sequence. No verified drawing ties RA7 to an ALC clamp, bias gate, RF input switch or external connector. No measurement established analog suppression. Keep band changes in STANDBY per the firmware warning.

## Evolution

Times in ms under the 0.5 ms scheduler. The key-down column uses the first OPERATE PTT assertion with no RF. The switch column uses continuous PTT and 7140 → 14200 kHz. IDs are the manifest indices.

| Packages | IDs | Key-down low | Switch low | Bias request withdrawn during switch |
|---|---|---:|---:|---:|
| 21_09_22_A_V3.pk2 | 16 | 10 | 80 | 70 ms |
| September 2023 and January, July, October 2024 | 17, 2, 18, 19 | 2 | 250 | 80 ms |
| April 2026 and June 2026 standard V3 | 1, 7, 8 | 2 | 250 | 245 ms |
| June Taurus | 6 | 2 | 245 | 245 ms |

The two standard June V3 packages share application bytes. The earliest observed implementation is September 2022. The sample cannot date the hardware change. The four 2K builds have no such observed pulses.

### 08_06_26_A_V3.pk2

Offsets relative to CPU1 0x9D000000. Static candidates in the CSV use nearby MIPS masks. They include adjacent setup writes. The recorded store PCs in the overview are the actual edge evidence. The mask search alone cannot exclude indirect accesses.

* At +AF70 through +AFB4 the initialization clears TRISA direction bits with mask 0x6F3, then writes LATA = 0x80. RA7 went high at 0.5 ms.
* PTT 1 in OPERATE cleared RA7 at +2F10 at 1.5 ms. At 3.5 ms RF1 went low and +2FB4 returned RA7 high. An active switch can defer this release. An ordinary PTT release cleared RA7 at +2DD4 after 1 ms, raised RF1 after 5 ms, and restored RA7 at +2E5C after 14 ms. The 26 half-tick countdown and comparison with 18 account for these offsets.
* After the frequency step +2BA4 clears RA7 at 92 ms. +2BA8 calls the bias-off routine. RF1 rises in that slice. The type 35 frame suppresses OPERATE at 92.5 ms. The 500-count path posts event 3 at 240 remaining. At 10 remaining, TX and OPERATE still have to qualify for RF1 to return low (337 ms). At zero +2C70 raises RA7 (342 ms). CPU2 RF0 returns to the keyed state at 384.5 ms. The intermediate filter command and final L/C writes occur inside that interval.
* In the separate STANDBY trial BAND+ alone caused no RA7 edge. RF acquisition and interband selection did cause pulses even though June V3 RF1 stayed high. On Taurus a separate set at +16834 shortens the measured switching pulse by 5 ms.
* Digital comparator pin injections on IDs 2, 6, 7 and 16 produced the corresponding warning and withdrawal of bias, with RA7 high throughout the fault window. A pin injection does not include the comparator's physical analog cutoff. The later key attempt in these trials was still on the warning screen. The separate standby runs provide the clean control.
* The ordinary board fixture can report power held by remote on OFF. A separate ON_ALIM run on IDs 0, 2, 4, 6, 7 and 16 reached virtual power removal on all six, without an extra RA7 pulse during the OFF window. No GPIO voltage after loss of supply is implied.

## Interrupted transitions

The main sweep is a sequence on one freshly booted pair per build, not a reboot between steps. Input 1, CAT NONE, synthetic ANT1 records, counter effective /8, zero trim, fixed ADC codes 250 when driven. The 2011 LCD can remain in bypass. A match means commanded filter code and L/C bytes agree with slot 60 or 77. It does not measure the antenna path, contact state or bias voltage.

| Test | Observations |
|---|---|
| Reverse while switching | 14200 → 7140 then back after 110 ms (205 ms on six slower builds). All 25 ended on slot 77 with matching outputs after 650 ms. This does not exclude intermediate network changes. |
| Release PTT during the same downward transition | All 25 ended on slot 60 with matching outputs. RF1 was high at 500 ms on 21. Four had reasserted the bias request. |
| SPI2 disconnected before the upward change | All 25 updated CPU1 output codes within 540 ms. No peer acknowledgement was necessary for this observed update. RF1 was low on 24 at the end. |
| I2C1 busy for 540 ms | All 25 selected slot 77 in RAM and retained the previous filter and L/C commands. RF1 was low on 16. On all eight 2023–2026 smaller packages RA7 had returned high while CPU2 RF0 remained at the temporary standby level. |
| 500 ms after clearing busy | All 25 had new L/C codes. Twenty also had the correct filter. Five still commanded the old filter. RF1 was low on all 25. Longer recovery was not established for these five. |

### Early bias reassertion

The four packages are 19_09_23_A_V3.pk2, 24_01_24_A_V3.pk3, 26_07_24_A_V3.pk2 and 22_10_24_A_V3.pk2. CPU2 sent release 0x40000000 at +0.5 ms. CPU1 RF1 went low at +61.5 ms. RA7 returned high at +231.5 ms. For January 2024 the call at +2BFC to +16934 tests the switching state equal to 2, without the TX checks of the later call at +2C4C. The standard June 2026 path lacks that early call. CPU1 RF1 stayed high in the equivalent June release trial. The behavior is consistent with the separate 2024 standby acquisition trace. These are digital requests, not proof of PA conduction.

### Communication loss

Four additional pairs (IDs 2, 3, 4, 7) were tested with SPI2 unavailable through PTT release. The simulated link discards transfers while disabled. A type 16 release was attempted while disconnected. All four still had RF1 low after 1,250 ms and after another 600 ms connected. Reconnection alone did not recreate the missing edge in that interval. No RF was applied after release.

The I2C fault drops the first expander data byte and asserts I2C1STAT bit 14 until recovery. CPU1 June +1C2C0 tests that bit. This is a busy-transmitter test, not a NACK or electrical simulation of SDA. MI entries are attempted writes. The blocked event identifies the byte omitted from the device. In separate 1,550 ms stalls IDs 2, 3 and 7 ended with RF1 low, ID 4 high. All four matched after 650 ms recovery. In the main sweep the five mismatched filter cases were 14_10_15_A_15s.pk2, 31_07_18_C_15s.pk2, 29_07_19_A.pk3, 28_09_21_A_V3.pk3 and 18_10_21_B_V3.pk3. Read their stage records before extrapolating to a different bus failure.

## Offline PA and relay model

inhibit_model.py is an optional sidecar for Rig. Stage.sample(rig, drive, khz) samples live latches. Stage.step accepts time in ms, three expander words and the digital signals. It returns individual contact codes, the normalized RF response, comparator state, supply and bias estimates and an optional forward/reflected ADC pair. The supplied replays are open-loop so speculative wiring never changes firmware decisions. No panel or default hardware behavior was changed.

* Default illustrative 48 V source with 60/300 ms exponential rise/fall. RF0 controls supply demand with reversed polarity on 2K. Hard gating by RF0 and low RA7 are independently selectable hypotheses. Bias and ALC use separate first-order responses. ALC is an external fraction of power reduction, not a guessed conversion of the MCP42010 wiper code. Comparator requests include separate input power and network SWR thresholds with a hold time. Thresholds are model settings only.
* Independent inertial contact timers default to 8 ms pickup, 4 ms release, 0.2 ms filter optocoupler delay and 0–0.75 ms deterministic skew. Reversing a pending command cancels it. The 2K three-bit selector is decoded before contact travel. Smaller models default to active-high filter bits for comparison. L and C use the lab network calculation. Indeterminate capacitor side yields no ADC estimate. Filter insertion loss, contact bounce, transistor dynamics and the K_OUT path are not modeled.
* The five replays per package use 1 W normalized stimulus into 50 ohms with comparator feedback disabled, to isolate timing. The base and two gating variants share relay times. Slow release uses 4/10 ms and slow pickup uses 15/2 ms. Columns peak_at_edges and peak_travel are dimensionless bias × squared rail fraction, not measured watts. The transitions column records time, filter mask, L, C, side, rail and fraction. Overlap counts multiple asserted filter contacts under the selected polarity.
* June V3 produced 8.5–27.5 ms of hypothetical two-filter contact overlap across the three delay sets. Its normalized response at the modeled contact edges rounded to zero in all five runs. January 2024 gave 0.38545 in the base scenario and zero to five decimals with either additional gate. This quantifies sensitivity to unknown circuitry. It cannot identify the wiring or prove safety.

## Reproduce

Place these files beside rf_trials.py, guard_cal.py and plant.py in Startup Lab 0.13.0. Use a Menu Lab directory with its matching local firmware manifest. Run the following commands from the lab. The included CSV, HTML and JSONL results can be read without the applications.

~~~text
python inhibit_trials.py PATH_TO_MENU_LAB run
python inhibit_trials.py PATH_TO_MENU_LAB trip
python inhibit_trials.py PATH_TO_MENU_LAB standby
python inhibit_trials.py PATH_TO_MENU_LAB off
python inhibit_trials.py PATH_TO_MENU_LAB long
python inhibit_summary.py PATH_TO_MENU_LAB
python inhibit_replay.py
python inhibit_view.py
python inhibit_test.py
~~~

The JSONL event clock starts at application launch. MA/PA are CPU1/CPU2 port A masks, MF is CPU1 LATF bits 1–0, PF is CPU2 RF0. Use bit 7 for RA7. SPI carries CPU1 word, CPU2 word and peer receive enable. EE captures upper memory reads. The summary reports port states at stage end. The 2011 image uses slot directly. For others row minus 20 applies to the two test bands. The viewer displays a segment only after an observed level. Stable latches do not establish physical outputs. No amplifier connection or persistent hardware change was made.
