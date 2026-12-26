# SPE PA supply selection and protection

Offline study of 25 dual-PIC32 application pairs. **The sampled firmware switches supply commands by power level. Its protection comparisons do not provide a three-entry table of nominal volts.** This separates published voltages, user observations, synthetic ADC measurements and unverified circuit models. No amplifier was connected. These findings are for simulation, not service adjustments.

## Supported voltage estimates

| Reference | LOW V | MID V | MAX V | Meaning |
|---|---:|---:|---:|---|
| [1.3K rev 1.1 §7](https://www.spetlc.com/images/download/1.3K-FA/EXPERT_1%203K-FA-EN-rev.1.1.pdf#page=23) | 32 | 38 | 48 | SPE nominal for the early design |
| [1.5K rev 1.0 §7](https://www.spetlc.com/images/download/1.5K-FA/Expert_1.5K-FA-EN-rev.1.0.pdf#page=23) | 32 | 38 | 48 | SPE nominal for the early design |
| [2K rev 3.0 §7](https://www.spetlc.com/images/download/2K-FA/EXPERT2K-FA-EN-rev.3.0.pdf) | 30 | 35 | 48 | SPE nominal |
| [1.3K owner measurements](https://speexpertamps.groups.io/g/main/topic/1_3k_fa_voltages/88556526) | 36–36.1 | 43.5–44.1 | 48.5–51.5 | Two reports, one explicitly Series II |
| [1.5K Series II discussion](https://speexpertamps.groups.io/g/main/topic/1_5k_series_2_what_s_your_v/87239052) | 34–38.8 | 46.1–47.6 | 53–55.3 | Four reported sets, including resting values |
| [2K replacement-supply report](https://speexpertamps.groups.io/g/main/topic/121137467) | 30.7 | 35.1 | 48.1 | One repaired unit |
| June V3 and Taurus | unknown | unknown | unknown | Commands measured, physical conversion unverified |

The ranges are sample extrema, not tolerances. The [later standard manual](https://www.spetlc.com/images/download/1.5K-FA/User.Manual.EXPERT.1.5K-FA-EN-rev.3.2.Third.Series.pdf#page=24) and [Taurus manual](https://www.spetlc.com/images/download/1.5K-FA_Taurus/User.Manual.EXPERT.1.5K-TAURUS.EN-rev.1.1.pdf) describe level-dependent PA supply selection. Do not assign the early numbers to a later series on filename alone. Use the documented profiles only where applicable and keep the other profiles configurable. A useful future measurement would be a matched set of displayed V PA and I PA, board series, firmware, mode, load state and unit-specific PSU codes. No write is needed for the display readings.

## Full matrix

[Per-build CSV](rails-builds.csv) lists code offsets, signal references, converter locations and measured commands. Addresses are hex offsets from the respective application base 9D000000. P0 and P1 are decimal SPI1 data bytes sampled at 40 m with virtual factory defaults, not volts. SEL is CPU2 RG1:RG0 rendered as decimal 0–3. All triples below are LOW/MID/MAX. The 120 and 30 columns identify matching code paths. Absence indicates no matching direct comparison found, not absence of hardware protection.

| Build | P0 | P1 | SEL | 120 | 30 | Extra gate |
|---|---|---|---|---|---|---|
| `17_05_11_A.pk1` | 35/90/155 | -/-/- | 3/1/0 | — | — | — |
| `13_08_20_A.pk1` | 35/78/120 | -/-/- | 3/1/0 | yes | — | — |
| `13_08_20_D.pk1` | 35/78/120 | -/-/- | 3/1/0 | yes | — | — |
| `08_06_26_A.pk1` | 35/78/120 | -/-/- | 3/1/0 | yes | — | — |
| `14_10_15_A_15s.pk2` | 24/60/75 | 54/120/220 | 0/0/0 | — | — | — |
| `31_07_18_C_15s.pk2` | 63/109/117 | 95/175/230 | 0/0/0 | yes | — | — |
| `30_09_20_D.pk2` | 42/86/155 | 95/175/235 | 0/0/0 | yes | — | yes |
| `02_12_20_C.pk2` | 42/86/155 | 95/175/235 | 0/0/0 | yes | — | yes |
| `09_03_21_A.pk2` | 42/86/105 | 95/175/235 | 0/0/0 | yes | — | — |
| `09_11_21_B_V3.pk2` | 49/85/130 | 95/175/230 | 0/0/0 | yes | yes | — |
| `09_11_21_C_V3.pk2` | 49/85/130 | 95/175/230 | 0/0/0 | yes | yes | — |
| `21_09_22_A_V3.pk2` | 49/85/130 | 95/175/230 | 0/0/0 | yes | yes | — |
| `19_09_23_A_V3.pk2` | 49/85/130 | 95/175/230 | 0/0/0 | yes | yes | — |
| `26_07_24_A_V3.pk2` | 49/85/130 | 95/175/230 | 0/0/0 | yes | yes | — |
| `22_10_24_A_V3.pk2` | 49/85/130 | 95/175/230 | 0/0/0 | yes | yes | — |
| `15_04_26_A_V3.pk2` | 49/85/130 | 95/175/230 | 0/0/0 | yes | yes | — |
| `08_06_26_A_V3.pk2` | 49/85/130 | 95/175/230 | 0/0/0 | yes | yes | — |
| `29_07_19_A.pk3` | 27/63/132 | 80/166/230 | 0/0/0 | yes | — | yes |
| `13_05_21_A.pk3` | 42/86/105 | 95/175/235 | 0/0/0 | yes | — | — |
| `01_07_21_A.pk3` | 42/86/105 | 95/175/235 | 0/0/0 | yes | yes | — |
| `28_09_21_A_V3.pk3` | 49/85/130 | 80/166/235 | 0/0/0 | yes | yes | — |
| `18_10_21_B_V3.pk3` | 49/85/130 | 80/166/235 | 0/0/0 | yes | yes | — |
| `24_01_24_A_V3.pk3` | 49/85/130 | 95/175/230 | 0/0/0 | yes | yes | — |
| `08_06_26_A_V3.pk3` | 49/85/130 | 95/175/230 | 0/0/0 | yes | yes | — |
| `08_06_26_A_T.pk4` | 64/96/131 | 95/195/230 | 0/0/0 | yes | yes | — |

The earlier three-sample test missed LOW on units that started at MID. The POWER key can reverse direction at the endpoints. June 2K M+139A0–139F4 uses the top bit as a direction flag. All four 2K CPU2 images contain selector bytes 03 01 00 02. The first three correspond to LOW, MID and MAX. June 2K P+4550–45A4 loads the table at +598C and updates LATG bits 1:0. This agrees with [sheet 4, 2K drawings](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf#page=4). U1 drives relays K1/K2 selecting the PS/PV resistor network. R3 in parallel with R4 is about 1.15 kΩ and R1 in parallel with R2 about 1.77 kΩ. R5 is 3.3 kΩ. The drawing belongs to the older design. Do not infer modern supply connector compatibility from those component values.

## What the firmware compares

**Voltage.** The received type 02 low field is CPU2 AN1. All 25 voltage functions at unity trim return floor((7820 × N + 5000)/10000) in tenths of a volt. Most apply an additional stored multiplier divided by 1000 using integer arithmetic. The 2011 2K routine uses the fixed first stage. This is measurement scaling. It cannot predict the voltage generated by a potentiometer code. Direct GP-relative loads of the averaged peer voltage were found in the type 02 packaging path. No second direct peer consumer or per-level voltage-trip table was identified.

In 14 builds a CPU1 comparison against 30 appears in the shutdown path. June V3 M+14784–147AC also checks temperature. With nominal simulated temperature and AN1=39 the application reported internal 30 and held PMD2 high after OFF. Reducing AN1 to 37 gave 29 and the latch subsequently dropped. The June 2K comparison run released PMD2 even with internal 30. The V3 condition is a discharge check below 3.0 V. M+1A24C also compares the voltage against a prior reading with a margin of two counts for a display refresh.

**Current.** Type 02 high is CPU2 AN2. On 24 builds the pre-display current is floor((8064 × N + 5000)/10000). Taurus M+84F0 instead returns floor(max(N−512,0) × 8695/10000). This explains a zero reading in earlier small-count Taurus tests. Do not divide every internal current by ten and call it the measured amperage. The display uses additional calibration and filtering. At internal 119, June standard V3 and June 2K displayed different currents under the same synthetic stimulus.

**Low RF with current.** 23 builds use an arming test of internal current ≥120 and forward-power value <11. The first qualifying integer ADC count is 149 for the ordinary converter and 651 on Taurus. The June standard code is M+32A0–33D8. It checks operating state and TX, starts a 3000-count countdown, supports a short 10-count recovery state and posts event 0x1D on expiry. This is a sustained low-efficiency or filter-fault test. It is not a general absolute current rating. Only the September and December 2020 1.3K and July 2019 1.5K builds in this sample have an additional condition. The three builds marked with an extra gate require GP−7FEF nonzero at arming. The 2011 2K and 2015 1.3K did not contain the same predicate.

**Other comparisons.** In 13 peer builds another AN2 path has bands at 100/200/300/400. In November 2021 V3 this feeds a fan PWM request (P+4EE4–4FD0 to +3B88 and OC1), not four shutdown thresholds. June V3 M+19B1C advances accounting counters when a scaled quantity reaches 31. Taurus M+82B0 and +83CC additionally gate SWR-related logic at internal current 91 and 51. These routines also inspect the SWR-scaled word, counters and stored references. The second uses a 500 comparison on the SWR word. These are distinct from an independent voltage window or a direct overcurrent cutoff.

## Controlled tests

[Full traces](rails-full.jsonl) include Standby checks and all three displayed levels on all 25 builds, with virtual identity 3D on Taurus. The first input was keyed with no RF. For each level, reference AN1/AN2 was 500/0, followed by 1023/0, 0/0, 500/0 and 500/1023 for 350 ticks each. At the end of all 225 excursions the type 02 words matched the requested values and RF1 remained asserted. This is an endpoint observation. It cannot exclude a transient or a delayed trip. The extreme samples are deliberately synthetic. They do not characterize a real supply. Earlier 200-tick runs sometimes sampled a partially averaged value and are excluded.

[Long-run summary](rails-long.csv) and [raw holds](rails-hold.jsonl) plus [boundary tests](rails-boundary.jsonl) cover the June builds at their startup levels. PTT at tick 2500, 100-tick sample interval, end at 7600.

* 148→149 on conventional AN2, or 650→651 on Taurus, moved the comparator from 119 to 120. At 119 there was no trip. At 120 without RF the first sampled bias release was at 5700 on all four. Smaller models reported LOW EFFICIENCY, 2K reported POSSIBLE FILTER FAULT. The delay includes ADC averaging, scheduling and sampling granularity.
* The same 120 trials with CPU1 AN0=100 did not release bias during that interval. Isolated replay separately confirms the boundary between the internal RF values 10 and 11.
* With AN1 held at 1023 and converted current zero, internal voltage reached 796–808 and no sampled bias release occurred during 5100 ticks. This does not mean the hardware tolerates such voltages. The ADC model does not exercise external overvoltage circuitry, supply alarms, relays or physical load dynamics.

[Controls](rails-controls.json) also fix all three virtual P1 bytes to 160. On Taurus RA6 still followed 0/0/1 for LOW/MID/MAX and returned low on leaving MAX. Standard V3 stayed low. The firmware selects RA6 according to the level, independently of the programmed voltage code. It might switch a range or stage. Its physical destination remains unresolved.

## Potentiometer circuit hypothesis

The [MCP42010 data sheet §4](https://cdn-reichelt.de/documents/datenblatt/A200/MCP42010_MIC.pdf#page=14) supports both three-terminal voltage-divider and two-terminal rheostat operation. The firmware supplies the same serial commands in either case. The [RSP-2000 specification p.4](https://www.meanwell.com/Upload/PDF/RSP-2000/RSP-2000-SPEC.PDF#page=4) describes an external voltage PV input. That makes a divider or buffered voltage plausible. A rheostat with other components also produces a voltage. The [RSP-3000 reference](https://www.meanwell.com/Upload/PDF/RSP-3000/RSP-3000-SPEC.PDF#page=4) has different control details.

Testing the simplest ideal model with 5 V across A/B gives Vw=5×code/256. Using straight-line interpolation between approximate 48 V model graph points (1 V,40%), (2 V,60%), (4.7 V,115%) gives about 27.4/42.7/53.2 V for 95/175/230. For the 2015 codes 54/120/220 it gives 19.7/32.2/51.3 V. The latter differs substantially from the early 32/38/48 V manual. The graph is labeled nonlinear, the installed supplies and factory trim are unknown, and these tests use fallback codes. Do not use these calculations as amplifier setpoints. Firmware data alone cannot choose between a divider, additional resistor network, buffer or alternate supply.

P1 changes across builds without corresponding changes to the basic V conversion or 120 predicate. Conversely the older and newer 2K builds share the same selection triples despite different drive commands. Group hardware and calibration separately from firmware date.

## Reproduction and limits

Run python rails_summary.py here to verify the saved observations and regenerate both CSV summaries. To run the experiments, put the scripts alongside pa_matrix.py in Startup Lab 0.8.0. Provide your configured Menu Lab folder with access to the 25 local packages. The scripts only operate on virtual memory.

~~~text
python rails_replay.py path/to/menu-lab
python rails_full.py path/to/menu-lab
python rails_hold.py path/to/menu-lab
python rails_hold.py path/to/menu-lab --boundary
python rails_controls.py path/to/menu-lab
python rails_summary.py
~~~

Isolated replay executes all 1024 input counts on both CPU1 converters for every build (51,200 results). It also exercises the arming block at four combinations on the 23 matching images, entering at the state-zero dispatch with synthetic RAM. It does not exercise all upstream conditions. Direct-reference analysis can miss aliases, indirect accesses and unrelated analog protections. Build-specific instruction locations are in the CSV. No claim is made that the firmware has no additional protections.
