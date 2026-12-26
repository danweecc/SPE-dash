# Switching under RF and the reference controller

[Guard intervals](switch-guards.csv) · [Tuner samples](tune-windows.csv) · [Return requests](reference-replay.csv) · [Earlier timing study](RELAY-TIMING.md)

**Simulator only.** These experiments use 25 application pairs, with no connection to an amplifier. Times are simulator milliseconds. A pin trace cannot tell us the RF power at a moving contact. No delay or threshold below is a hardware recommendation.

## What switches

On the [2011 2K-FA drawings](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf), use the PDF page numbers.

* Page 31 shows input selection and the input detector preceding K3B. Its two paths go to J4 BYPASS and the PA input network. The input control is separate from K_OUT.
* Pages 27–29 show K_OUT through ISO8 (TLP127), K_OUT_B and Q1 to coil K15A. Contact K15B selects the direct RF-4 line from J5 or RF-2 from the filter bank. The common contact goes through JP3 to the SWR meter. The filter pairs K1–K14 have separate controls.
* Thus a bypass around the PA and filters can still feed the meter. K_OUT alone does not establish input relay position, ATU bypass or absence of RF. The external connection from J4 to J5 is inferred from the drawing labels. See [board mapping](MOTHERBOARD.md) for the separate L, C and capacitor routing controls.
* The sheets repeatedly specify M25-A001012. The smaller-unit photographs did not resolve a full part number. Keep the existing adjustable contact model. Neither the fitted part across revisions nor its travel or bounce has been measured here.

## What the two processors actually signal

The [source traces](switch-times.csv) include repeated writes. The guard report carries the last port bytes forward from keying, strips K_OUT from the L byte and counts only changes to M20A/B, M21A/B and M22A. These are port changes, including intermediate codes, at 0.5 ms resolution. K_OUT transitions are listed separately. A positive lead runs from a rising signal to the first changed byte. A positive tail runs from the last changed byte to the falling signal. Negative values mean a change fell outside that high interval. Missing edges or no change give unresolved, including when a line stayed constant.

| Counter-driven transition | CPU1 RF1 spans changes | Outside | Unresolved | CPU2 RF0 spans changes |
|---|---:|---:|---:|---:|
| First lock | 13 | 11 | 1 | 8 |
| 7140 → 7160 kHz | 15 | 9 | 1 | 8 |
| Return to 7140 | 14 | 10 | 1 | 8 |
| 7140 → 14200 | 13 | 11 | 1 | 8 |
| Return to 7140 | 14 | 10 | 1 | 8 |

CPU2 RF0 had no complete pulse in the other 17 cases per row. RF1 is the 2K /BIAS candidate and RF0 a supply control candidate. See [GPIO evidence](SWITCHING.md). Neither is universal proof of inhibition. In particular, four 2023–24 builds restore RF1 **51 ms before** the adjacent C write while CPU2 RF0 remains high for another 161.5 ms after that write. In the June 2026 PK2 run RF1 stays high until 114 ms after it. K_OUT does not toggle on that step in either group.

For the June PK2 interband step the first changed filter byte is at 242.5, the next at 263.5, L at 264 and C at 264.5. RF1 spans this interval with 151 ms lead and 72 ms tail. On June PK1 the changed filter port is at 198.5, L at 231 and C at 242 with only 11.5 ms tail. The June PK2 antenna test after unkey changes M20B at 39, L at 39.5 and C at 40. That test does not demonstrate antenna switching under transmit power.

## Automatic tune sampling

The probe identifies the ADC return sites with three isolated tuner windows using the existing volatile helper stubs. It then runs a fresh paired Rig without those stubs, presses TUNE in standby, waits 500 ms, asserts virtual PTT and observes 1450 ms at 7140 kHz. Fixed AN0–3 counts of 122, 41, 122, 37 let the search keep stepping without a changing antenna. Return sites are offsets from CPU1 application base. Each complete window contains 32 paired AN0/AN1 reads, countdown 32 through 1, one pair per ms.

**24 builds** produced 18 complete post-change windows each. All 432 started 14.5 ms after the observed network change, with 47 ms between window starts. In June PK2, C changed from 22 to 38 at 563 ms and samples ran from 577.5 through 608.5. Initial partial windows and changes before 500 ms are excluded from the gap calculation. These are observations of early search steps under fixed detector inputs. The [variable load trial](RELAY-TIMING.md) shows the consequence of sampling a moving network.

K_OUT was low at all 432 changes. RF1 was low on 24_01_24_A_V3.pk3, 19_09_23_A_V3.pk2, 26_07_24_A_V3.pk2 and 22_10_24_A_V3.pk2. It was high on the other 20. The same ADC timing occurs under both pin states.

**17_05_11_A.pk1** produced 34 complete windows at a 42 ms cadence, but remained in standby with no subsequent search steps. A longer key hold and a separate lower-drive retry also failed to start the search. In isolation the working codes changed at zero-based calls 83 and 125, with the next sample after 83 at call 93. That ten-call separation is not a paired relay timing measurement. The CSV leaves these fields blank.

## A reference design for testing requests

[Controller source](reference_switch.py) · [Regression and replay](test_reference_switch.py)

Start from a known settled target. Inhibit on a changed target, require a continuous quiet interval, then command the filter, antenna and network in order, skipping unchanged groups. Wait for each group to settle and recompute against the newest generation. A request on the completion tick takes precedence. Acknowledge only when all modeled contacts match. A timeout, stuck contact, explicit fault or loss of quiet while moving latches inhibition. The virtual contact state is available to the test harness. Real feedback has not been established.

The replay feeds timestamped row changes from [isolated excursions](switch-isolated.csv) to the controller. The synthetic EEPROM uses L = slot and C = slot + 100. The last observed row is used for scoring only after replay. Cases with no accepted excursion stay at 60. This tests scheduling downstream of the original counter qualification, without replacing that algorithm or running replacement code on either PIC32.

| Cases | Original matched final target | Reference, 5 ms travel | Reference, 180 ms stress test |
|---|---:|---:|---:|
| 160 ms excursion, 25 builds | 17 | 25 | 25 |
| Five other June PK2 dwell times | 3 | 5 | 5 |

With quiet asserted throughout and a 10 ms guard, the 5 ms test finishes 15 ms after the last accepted change. On June PK2 at 160 ms dwell, the stressed controller finishes 212.5 ms after the return request because an earlier movement is still pending. This is a scheduling comparison. It excludes detector qualification time, peripheral bus latency and unmodeled electrical effects.

The tests also move a replacement request through 45 different arrival times and inject faults. For RF sensitivity only, assume normalized power decays as floor + (1 − floor) × exp(−t/τ). In a 1 ms simulation with a fictitious 1% quiet threshold, zero floor, 10 ms guard and 5 ms travel, τ of 1, 5, 20 and 100 ms gives completion at 20, 39, 108 and 476 ms. A persistent 2% floor causes timeout without a relay command. These examples show why a bypass signal or remaining drive matters. The traces cannot determine τ, the residual floor or actual watts.

## Reproduce

From this directory run `python test_reference_switch.py` with the bundled CSVs. It rewrites the replay and guard tables. For a new ADC capture run `python tune_windows.py MENU_LAB_DIRECTORY` with the private Menu Lab set and Startup Lab dependencies. Optional numeric build IDs restrict the run and replace the table with that subset. No firmware is included.
