# PA protection, calibration and supply simulation

[Native I/O and worker benchmarks, the 2011 ATU round limit and alarm controls](IO-AND-TUNING.md)

Startup Lab 0.9.0 · Offline study of 25 paired PIC32 application packages

[25-build comparison](guard-builds.csv) · [Fault outcomes](guard-outcomes.csv) · [Alarm masks](guard-alarms.csv) · [TX edges](guard-cycles.csv) · [Using the new PA model](#using-the-pa-model)

## Scope and evidence

All tests used application images from the configured Menu Lab library. No amplifier, loader or physical serial port was involved. A build is a package in the manifest. In particular the two standard June V3 pk2 and pk3 packages have identical CPU1 and CPU2 application bytes. The model treats these as a shared application profile. Real board identity, sensor circuits and factory data can still differ. The 1K-FA is outside this set.

* **Paired run** means both original applications executed in the virtual board. Main and peer pins, ADC counts, EEPROM inputs and time are synthetic. Unless specified, the main EEPROM starts erased except for Taurus identity 0x3D. These are test conditions, not individual amplifier settings.
* **Isolated replay** means execution of selected MIPS branches with controlled state. Output, transport and unrelated helpers are intercepted where identified in the scripts. This can prove the action of a branch even if it is unreachable in a production unit. App offsets are relative to 0x9D000000, RAM offsets are low physical addresses, EEPROM offsets are logical byte addresses. Timer counts and end-of-slice observations are distinct. One normal lab step is 0.5 simulated tick.
* **Interpretation** includes the physical purpose of pins and the numerical model of the supply. The study does not establish safe physical thresholds, pin voltage limits, PA bias current or acceptable RF exposure times. It cannot characterize the timing of an external analogue trip.

## How an alarm develops

The two CPUs cooperate. The peer transmits PTT, detector and supply samples. CPU1 combines the selected input, screen, transmit state, power level, sensor observations and independent counters. No single function owns all protection. This is the observed state flow.

~~~text
STANDBY -> OPERATE RX -> PTT request -> relay command -> bias request -> TX
  ^                                                                     |
  |                   warning or temporary derating <-------------------+
  |                          |                                          |
  |                 indication expires or                     condition qualifies
  |                 power stays reduced                       or countdown runs
  |                                                                     |
  +--- bias released / OPERATE cleared <-- alarm handling <-- mask + event
             |                                    |
             +--- warning screen / log -----------+
                            |
                 timeout, release or DISPLAY
                            |
                normal screen, recheck OPERATE
~~~

**Qualification.** Several timers require TX and particular operating screens. The [SWR trace table](guard-swr.csv) gives screen IDs, RAM locations, source fields and disassembly offsets for each build. Typical states are idle, counting and short recovery. A brief disappearance of the condition can preserve the original deadline. A sustained clearance or loss of TX resets selected paths. These rules vary by path.

**Dispatch.** A source sets a bit in a pending word and posts a queue event. The event ID and the pending mask are separate. On June standard V3 the word is at RAM 0x3EC, the queue routine is +1818, the common alarm entry is +109A8 and the log selection starts at +10A48. The [map](guard-map.jsonl) records direct writes and the label selected for every recognized single bit and pair. The first logging call was intercepted. Pairwise tests do not establish the eventual log history. In particular, all 25 dispatchers select SWR when bits 1 and 2 are already pending together. Pulling two pins low at once can still lead to an overdrive alarm first because the timers, gates and sampled RF differ.

**Output action.** Follow RF1 and OPERATE independently. RF1 high is the firmware request to release bias. The latest type-35 SPI2 frame carries the reported OPERATE bit and can lag a GPIO transition. A warning or a foldback alone need not release bias. In the two 2020 pk2 builds the alarm-screen follow-up handles the OPERATE clear. The paired traces show the standby splash in these cases. A splash is insufficient evidence of a processor reset.

**Acknowledgement.** [Exit replay](guard-ack.jsonl) exercised six combinations per build. Internal key 12 (DISPLAY) calls the exit helper. The normal timeout check still waits at 5,800 counts and exits at 5,801. Five builds also return early when the TX field clears (2015 and 2018 pk2, both 2020 pk2 and July 2019 pk3). Another five have a repeat latch (July and October 2024 pk2, April and June 2026 pk2 and June 2026 pk3). On June V3 +F3D0–F408 compares the latest three recorded words when the index and count permit, then sets the latch for equal entries. At +E070 it inhibits timeout. DISPLAY clears it. The replay supplies the latch and tests the exit decision. It does not generate three independent real trips. Exiting the screen does not prove the PA is enabled.

### Principal inputs and responses

| Source | Decision and action | Limits of the finding |
|---|---|---|
| CPU1 RA14 low | Input overdrive. Mask 0x02, event 0x16. [Drive timer pairs](guard-builds.csv) show countdown and recovery in each selector branch. | A raw high detector reading alone did not reproduce this digital input. Selector branches were supplied directly in replay. |
| CPU1 RA15 low | SWR protection. Mask 0x01, event 0x15. Some builds require two additional detector comparisons. | The paired pin experiment also supplied forward samples. The 2015 and 2018 builds have an additional comparison that was not met in that experiment. |
| Calculated SWR | Some builds warn from 1.70 and change the tone at 1.80. June V3 has separate warning and high-ratio timers (8,000 and 5,000 counts), with power qualification. | See [earlier per-build SWR results](guard-families.csv). The 2K does not share the same software paths. |
| Current with little forward RF | 23 images contain internal current ≥120, forward value <11, 3,000 counts and an event 0x1D path. Three have an additional gate. | [ADC study](RAILS.md). Current reaches the comparator before the display multiplier. The predicate is absent in 2011 pk1 and 2015 pk2. 2K and some older models can label it as a filter fault. |
| CPU1 RD9 low | 2015 and 2018 pk2 have an additional staged input. The 2015 code at +2F90 first loads 1,000, then 3,000 and has 500-count recovery. Mask 0x20, event 0x1C. | Electrical source unknown. Simulated inactive high now avoids attributing a floating-input alarm to a current stimulus. |
| High temperature | Two steps of power reduction, then a separate trip path. Mask 0x04 and event 0x17. | See table below. Cooling clears a thermal condition, not necessarily every latched alarm. |
| 2K combiner channel | Separate thermal steps, mask 0x08. Later 2K also checks how fast the sample rises, mask 0x10. | See below. An abrupt input step can be detected well below the absolute limit. |
| Steady high output at MAX | Timed reduction to MID for the tested state. | Independent of a general trip. Model and selector matter. |
| Band and CAT validity | June V3 +36F4 and +37E8 post masks 0x100 and 0x200 for BAND DATA ERROR and NO CAT DATA. Timers load 1,000. | These paths consult the radio profile, band and frequency data. A disconnected SPI link alone is not equivalent to a missing CAT message. |
| Peer RA14 high | No general shutdown was demonstrated by the single-line stimulus in the observation window. | Electrical mapping unsettled. Firmware ADC protection and physical PSU inhibit are separate questions. |

A string alone does not prove a live monitor. For example three 2021 applications have a module-related posting routine without the corresponding single-bit label in the tested handler. The [alarm CSV](guard-alarms.csv) separates the first log label from direct mask writes. Blank source lists do not rule out indirect writes or other dispatchers.

## Thermal stages and hysteresis

Each original thermal routine was swept over every integer temperature byte from 0 to 150 at each of the three starting power levels. That is 11,325 initial conditions. Each ran twice with unrelated helpers stubbed. The numerical values are firmware temperature units interpreted as °C where the sensor conversion matches. They do not specify transistor junction temperatures.

| Application group | MAX to MID | MID or MAX to LOW | Thermal trip | Cooldown clears at or below |
|---|---:|---:|---:|---:|
| 2011 2K | 73 | 75 | 77 | 70 |
| 2020 and 2026 2K, 2015 and 2018 1.3K | 75 | 77 | 79 | 70 |
| 2019 through July 2021 smaller builds in this sample | 105 | 106 | 107 | 100 |
| September through November 2021 V3 | 88 | 89 | 90 | 85 |
| September 2022 onward standard V3 and Taurus | 75 | 76 | 77 | 72 |

For example, from fresh MAX on June V3, 75 writes 0x81 (MID in the low bits), 76 writes 0 (LOW), and a jump straight to 77 enters state 2. A second evaluation still at 77 posts the fault. It need not step through MID and LOW first. The warning path consults a 3,000-count timer, so a rising sweep can differ from independent cold starts. The cooldown test leaves the operating screen and re-enters. At 73 the hold indication can persist, at 72 it clears. The isolated replay deliberately leaves the pending fault word for the dispatcher. See [all state transitions](guard-heat.jsonl).

**2K secondary channel.** The 2011 secondary routine reduces at 130 and 133, then trips at 135. Later versions use 130, 137 and 140. These are separate sensor values. The 2015 and 2018 smaller applications retain similar routines with no direct JAL caller identified. They are not counted as active 2K controls.

On June 2K the secondary sensor comes from the peer. CPU1 +14868 uses +725C to convert a sample. +14728–1479C updates a 61-position history and computes a signed difference. +7988–7ABC compares that difference with a band and level table adjusted by current sensor temperature. At the first index the unscaled LOW/MID/MAX limits are 10/20/30. The scale drops from 100 percent below 45 to 70 percent from 108. Replays checked just below and at the computed limit. The peer AN8 step to 310 resulted in POSSIBLE MODULE FAULT on all three newer 2K builds, while AN0 produced EXCESS OVERHEATING. A step input is intentionally harsh. It should not be mistaken for a realistic heating rate. The duration of a history window in physical seconds remains unverified. [Per-build slope tables](guard-limits.jsonl).

## Continuous MAX power

Replays set the internal power quantity, operating screen, TX and MAX. They call the real time comparison and advance the firmware clock directly. The table gives the main observed branches with other flags clear. The deadline is inclusive, so a 3,000-count duration first expired in the test at 3,001. The threshold is a processed value. Changes in detector calibration can change when a given analogue input reaches it.

| Build family | Internal threshold | Duration in timer counts |
|---|---:|---:|
| 2011 and August 2020 A 2K | 12000 | 3000 |
| August 2020 D 2K | 11200 | 3000 |
| June 2026 2K | 12000 or 16000 with selector 3 | 3000 |
| 2015 1.3K | 12000 | 15000 |
| 2018 1.3K | 11000 | 15000 |
| Earlier smaller builds with selector-dependent timing | 11000 | 15000, 60000 or 480000 |
| September 2022 onward standard V3 | 10500 | 3000 |
| June 2026 Taurus | 10500 | 60000 |

The earlier paths can also set event 0x1E, mask 0x80 with a separate flag. The replay isolates the reduction with that flag clear. The June 2K path has an extra conditional at +F268. The values above are not a guarantee of continuous transmit time. Earlier digital, SWR and thermal trips remain possible. [Raw selector sweeps and callers](guard-limits.jsonl).

### Taurus adds two SWR paths

[Boundary tests](guard-taurus.json) used the firmware's antenna SWR in hundredths and the internal current, independent of the LCD multiplier.

* **RAPID SWR INCREASE** uses a stored reference. With reference 1.50 the test was negative at 2.10 and positive at 2.11 with current 91. The delta refresh path at +82B0 needs SWR 1.00–5.49, current at least 91 and a reading above the reference. A stored difference of 61 or more raises a counter. A stale difference can survive loss of qualification. Three qualifying evaluations raised the flag, including a trial where current fell to zero on the third evaluation. Other code initializes or clears the reference, so this is a specific branch result.
* **SWR ANTENNA EXCEEDING 5.00** at +83CC includes equality at 5.00, with internal current at least 51. Three qualifying evaluations raised the flag. 4.99 or current 50 did not.
* The countdowns at +3544 and +3918 use 500 counts, screen and TX gates, and additional mode conditions. With the flag true at expiry, the masks are 0x400 and 0x800. A brief flag dropout followed by reassertion before expiry did not restart the timer. The first path posts 0x21, the second 0x22. Both can coexist with conventional SWR protection.


The 480,000-count branch selected values 25 and 26 on the sampled 2020 and early 2021 images, with only 25 on July 2019 pk3 in the tested set. September 2021 pk3 selected 60,000 for 25 and 26. The October pk3 and November pk2 V3 images instead selected 60,000 for the tested nonzero values. These are internal selectors, not a hardware-series identification rule.

## Factory calibration

[Loader, writes and editor replay](guard-cal.jsonl) · [Live boot reads and GPIO events](guard-edges.jsonl)

The startup routine initializes arrays from application constants, reads individual settings, interprets sentinels and validates ranges. Invalid values can be replaced in RAM while the original EEPROM remains unchanged. **There are also explicit startup writes.** Reading the EEPROM after the application has started cannot always recover its earlier state.

| Logical EEPROM | Smaller models | 2K | Interpretation |
|---|---|---|---|
| P0 LOW, MID, MAX bases | 805F, 806A, 8075 | 805F, 8069, 8073 | Band index added to each base. P0 feeds drive/ALC. The loader accepts 0–250 at the tested location. |
| Second set of three tables | 8080, 808B, 8096 | 807D, 8087, 8091 | Band and power dependent correction. At 8080 values 0–200 passed. June V3 +16838–168D8 multiplies a forward detector quantity by the selected byte, divides by 100 and applies temperature correction. |
| Signed current offset | 80A1 | 809B | Accepted −99 through +99. Invalid-value fallback and first initialization can differ. |
| Current multiplier | 80A2 | 809C | Integer percent, 50–150 inclusive. |
| P1 selection | 80A3, 80A4, 80A5 | No P1 triplet | Erased 255 selects fallback. Both 0 and 254 were accepted at the smaller models' LOW location. 2011 2K uses those addresses for other data. |
| Voltage multiplier | 80DD–80DE | Same except 2011 | Little endian, 800–1200 inclusive in thousandths. 2011 uses fixed conversion. |
| Initialization flags | 80DF and 80E0 | Same except 2011 | Test runs with erased flags caused writes, as described below. |

The loader tests used a 12-entry band-count field where the firmware used a variable count. Per-address read destinations and caller offsets were recorded independently during full boot. These tests cover seven synthetic combinations per build, including 799/800 and 1200/1201 for voltage, 49/50 and 150/151 for current gain, and signed offsets −100/−99 and 99/100. Exact contents of production EEPROM are unknown.

### Current, voltage and display are separate

For conventional images the base current is floor((8064 × AN2 + 5000) / 10000). On Taurus it is floor(8695 × max(0, AN2 − 512) / 10000). The base value feeds the low-efficiency comparator. June standard V3 +62BC–6340 applies floor(base × multiplier / 100) plus signed offset to the LCD meter and zeros results below three. STATUS formatting at +17DF4 uses the multiplier without that signed offset. At internal 120 with the 69 percent fallback this gives 82 before offset and 81 with the initialized −1. The displayed magnitude, serial value and raw trip quantity can therefore disagree. The detailed display calculation was traced on this image. Do not assume that every status field in every revision uses it.

On 24 builds the base voltage floor((7820 × AN1 + 5000) / 10000) is multiplied by the loaded trim and truncated after division by 1000. AN1=500 gives base 391. June standard V3 with default 1010 returns 394 (39.4 V). The voltage adjustment handlers in those builds require an enable field and accept steps of one or five, clamping to 800–1200. The replay intercepted two distinct EEPROM byte writes, low then high. An adjustment can therefore persist immediately. Atomicity across loss of power has not been demonstrated. The software enable and step flags were supplied in isolation, without assuming how a technician enters the screen.

| Build group | Current offset written on initialization | Current fallback % | Voltage fallback per mille |
|---|---:|---:|---:|
| 2011 2K | No corresponding write | 100 | Fixed unity |
| 2020 and June 2026 2K | −3 | 111 | 1006 |
| 2015 1.3K | −3 | 69 | 1000 |
| 2018 1.3K | −3 | 71 | 1013 |
| Remaining conventional smaller builds | −1 | 69 | 1010 |
| Taurus | −1 | 108 | 995 |

**Initialization flags.** In 24 builds a nonzero 80E0 replaced even a valid seeded offset and cleared 80E0. The newer 2K images write −3 at initialization but substitute −2 in RAM for out-of-range input with the flag clear. With erased 80DF, the loader also wrote 1 to 80D9 and cleared 80DF. The [subsequent timer study](CALIBRATION.md) identified 80D9 as the signed Compare interval adjustment. These are independent of the voltage multiplier. None of the seven loader tests per image rewrote the voltage word. The June V3 bulk writeback at +7A00, called at +18EAC in the alarm-log maintenance path, serializes 33 P0, 33 detector and three P1 bytes. The isolated helper was entered directly after a loader run. The subsequent [paired study](SERVICE.md) identifies the separate ordinary reset, alternate erase and maintenance paths.

**Shared reads on newer 2K.** Both August 2020 images and June 2026 read 11 positions at spacing 10. This duplicates 8069, 8073, 807D, 8087, 8091 and 809B. The last address is also the signed current offset. June +8BDC compares against 11. The identified bulk writer instead wrote 60 distinct table bytes, ending at 809A. This rules out a duplicate write by that helper in the test. It does not prove the last RAM row is a selectable band. The 2011 image did not duplicate these reads.

**Preservation implications.** Treat all of EEPROM, including unused-looking rows, identity, flags and both copies of any application-specific structures, as unit-specific. Do not recreate a calibration image from these defaults. The raw table values have no established conversion to transistor gate bias. The study identifies no automatic routine for measuring the correct physical bias. See [recovery prerequisites](RECOVERY.md) and [earlier PA analysis](PA.md).

## Paired fault experiments

[333 outcomes](guard-outcomes.csv) include the LCD during the fault and on retry. Each starts in OPERATE, asserts PTT at 2500 and applies the test at 2650. Default hold is 1800 ticks. The fault is then removed, PTT held for 300 more ticks, released for 650 ticks and requested again for 250 ticks. No OPERATE key is pressed to re-enable the amplifier. Numbers below count the last reported OP bit clear on retry. They are neither guarantees about physical relays nor an exhaustive set of operating conditions.

| Stimulus | OP clear / builds | Observation |
|---|---:|---|
| No fault | 0/25 | Paired control |
| RA14 low | 25/25 | Digital overdrive path |
| RA15 low with AN0 and AN2 at 350 on CPU1 | 23/25 | Extra gating on the two earliest pk2 images |
| Both pins low, no detector stimulus | 25/25 | 13 overdrive labels, 10 SWR labels, two standby splashes |
| Peer AN2 at 149 or Taurus 651, no RF, 3700 ticks | 23/25 | 16 LOW EFFICIENCY, five POSSIBLE FILTER FAULT, two standby splashes |
| CPU1 AN5 at 310, 4000 ticks | 19/25 | Six older high-threshold builds stayed in OPERATE |
| CPU1 AN5 at 400 on those six | 6/6 | All six cleared OP |
| Peer AN0 at 310, 2700 ticks | 4/25 | All 2K images |
| Peer AN8 at 310, 2700 ticks | 3/25 | All 2K images after 2011 |
| CPU1 RD9 low, 4900 ticks | 2/2 | ALARM AMPLIFIER on 2015 and 2018 pk2 |
| CPU1 AN0–3 at 350/190/350/0, 6100 ticks | 5/25 | June standard V3 displayed HIGH SWR and 2.00, below its direct 2.01 threshold |
| CPU1 AN0 or AN2 at 1023 separately | 0/25 each | Raw ADC injection does not model an independent hardware comparator |
| Peer RA14 high or SPI2 disconnected separately | 0/25 each | Short test only. SPI2 was reconnected before PTT release. |

The original run files retain the simulator exceptions and earlier idle-pin setup for audit. [2011 retests and hotter controls](guard-recheck.jsonl) and [RD9 retests](guard-legacy.jsonl) supersede matching cases in [the initial set](guard-trials.jsonl). Three 2011 runs hit an emulator exception at an interrupt adjoining an I²C store in a MIPS branch delay slot. The execution copy now issues those two stores just before their JAL and suppresses the duplicate delay-slot stores. All 13 cases were repeated. The change is confined to the emulator and does not modify the package. The 2015 and 2018 CPU1 inputs default RD9 high after finding that the former all-zero port value caused a separate sustained-TX alarm. Their original 13 cases were repeated plus a dedicated low-input test. Every selected final case completed.

## Transmit configuration and timing

[100 PTT intervals](guard-cycles.csv) cover three distinct power levels on input 1 and a second-input request on each build at 40 m. All 100 showed RF1 low when keyed and high following release. CPU1 RG1:0 selected 10 for input 1 and 01 for input 2. CPU2 RG1:0 independently selected 11/01/00 on 2K for LOW/MID/MAX. CPU2 RF0 was high during 2K TX and low during smaller-model TX. The 2011 2K differed in OPERATE RX. Taurus alone raised RA6 at MAX in these tests. The [constant-P1 experiment](rails-controls.json) distinguished it from the pot code. The physical destination is still unknown.

For the first June standard V3 transmission, PTT appeared on SPI2 at +0.5, bit 7 on expander 0x21 at +2 and RF1 low at +4. On release RF1 rose by +5.5 and the expander bit cleared by +14.5. The June 2K first TX used +0.5, +1 and +7 respectively, then +1 and +2 on release. K7 means the raw bit in the trace. K_OUT is a schematic interpretation for 2K. These samples use end-of-step time, which may differ from instruction hooks by half a tick. They establish command order, not relay travel. ALC is a two-bit input routing observation, not an analogue voltage.

## Using the PA model

1. Start Startup Lab with your own recognized firmware. Open **RF & I/O → PA rails**. Legacy controls remain the default until you apply the simulation.
2. Review the example voltage knots, P1 codes, rise and fall time constants, effective resistance, bias and current sensor factor. Example voltages are 30/35/48 for 2K and 32/38/48 for smaller models, including Taurus. These are test fixtures derived from the older examples in [the voltage study](RAILS.md). Later units and Taurus require independent characterization.
3. Release **Supply ADCs** on **Power and faults** first. Set current limit and efficiency there. The new model controls CPU2 AN1/AN2 independently of the legacy Load & heat feature. It uses observed RF0 polarity instead of the legacy manual RF0 and fixed-PSU ramp options. The PA toggle and virtual PSU faults can inhibit it.
4. Choose **Apply simulation**, OPERATE and the power setting. P1 selects a piecewise linear voltage between knots, clamped at the ends. The 2K uses the peer select bits. Unsupported 10 holds the previous target. The model reports actual ADC counts and flags clipping. Supply voltage approaches its target exponentially. Removing PA demand permits decay. A hard cut of the entire virtual board clears the rail.
5. **Extra A** draws DC current during bias without generating RF. Leave it zero for normal use. The model adds bias and optional load to RF output divided by efficiency and loaded voltage, solves for resistive sag and limits the delivered output. An existing Load & heat model supplies RF demand on the previously supported V3 profiles. Other builds can use PA-only sensor simulation and manual detector inputs. The new tab does not extend the full antenna, tuner or thermal RAM layout to unverified builds.
6. **Release ADCs** restores both previously saved samples. Reloading a board resets this optional profile. The model never writes calibration bytes. The original firmware can still write its own virtual EEPROM.

[Supply regression](guard-supply.jsonl) ran each paired firmware with 35/90-tick time constants, 0.5 A bias and a 3 A test load. Each reached three target levels, reported nonzero voltage/current in CPU1 memory on TX, and discharged below 0.05 simulated volts after demand removal. The sensor transfer uses the nominal current multiplier as a scale, without canceling changes to the loaded calibration. This tests software feedback. It is not an electrical model of the installed PSU, the PA or its hardwired protection.

## Reproduction and limits

Run from this directory with Python. The first command needs only saved data and the standard library. The others need dependencies from requirements.txt. Full experiments need a configured Menu Lab directory with the same 25 packages, checked by SHA-256. Use a fresh extracted copy for regeneration. The trials generator resumes existing rows, so rename the saved guard-trials.jsonl first to regenerate every case. The guard-swr.csv and guard-families.csv inputs are earlier per-build SWR results. The analysis uses local data only.

~~~text
python guard_summary.py
python test_pa_supply.py
python guard_cal.py path/to/menu-lab
python guard_map.py path/to/menu-lab
python guard_heat.py path/to/menu-lab
python guard_limits.py path/to/menu-lab
python guard_ack.py path/to/menu-lab
python guard_taurus.py path/to/menu-lab
python guard_trials.py path/to/menu-lab
python guard_recheck.py path/to/menu-lab
python guard_legacy.py path/to/menu-lab
python guard_edges.py path/to/menu-lab
python guard_supply.py path/to/menu-lab
python guard_summary.py
~~~

The fault matrix covers startup power level, input 1 and a limited set of durations. The separate timing study covers input 2 and all levels on input 1. Airflow, relay motion, supply alarms, RF-dependent analogue limits, radio-specific CAT permutations, all flag combinations and hidden service entry sequences are not fully mapped. A full system safety case would require those independent paths and a verified recovery method. Nothing here establishes that a replacement firmware can be tested safely on a physical amplifier.
