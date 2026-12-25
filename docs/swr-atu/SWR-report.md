# SPE Expert SWR warning and STANDBY behavior

## What an operator will notice

On the 1.3K-FA, 1.5K-FA and Taurus images studied, **1.70 starts the warning and 1.80 speeds up the beep**. Both values refer to SWR ATU, the match presented to the amplifier. Neither comparison directly selects STANDBY. On newer versions the warning itself can eventually cause STANDBY, even if SWR never reaches 1.80. All 25 images also accept a separate hardware fault input that can bring the amplifier out of OPERATE much sooner.

Example for the June 2026 V3 and Taurus images, starting with idle timers and adequate measured power in normal TX. Assume steady readings, no earlier hardware fault or other protection, and continued TX.

| Internal SWR ATU | Warning | Earliest of the two software SWR timers |
|---|---|---|
| 1.69 or less | Clear | Neither arms |
| 1.70 to 1.79 | Slower beep | About 8 s from warning indication |
| 1.80 to 2.00 | Faster beep | Same 8 s countdown |
| 2.01 or more | Faster beep | About 5 s from the higher reading, or the remaining warning time if shorter |

For example, after six seconds of qualified warning at 1.75, a rise to 2.10 leaves about two seconds on the first timer. The new five-second timer does not extend it. This is a prediction from the two independent counters. A change from 1.79 to 1.80 alone does not restart either counter.

**Treat the first warning as actionable.** Stop transmitting and investigate the match. These times describe firmware decisions, not permissible exposure times. The analog detector, other protection circuits, changing drive and independent carrier limits can intervene sooner. A brief peak can be missed by the LCD or a serial sample. When investigating an incident, keep both SWR readings, TX and OPERATE state, power, timing, firmware filename and the actual alarm history text.

## Which reading and which warning?

The comparisons use integer hundredths. The 1.3K-FA June 2026 V3 image reads SWR ATU at RAM offset `0x344` and SWR ANT at `0x342`. The corresponding status fields start at offsets 33 and 39 in that format. The 2021 November B V3 image uses `0x334` for ATU. In that example the ratio calculation truncates `100 × (F + R) / (F − R)` for internal forward and reflected amplitude samples, with a low-signal cutoff below 26 and a saturated result of 9999 when R reaches F above the cutoff. These are internal samples, not watts. A zero outside TX does not establish a good match.

The 21 smaller-model images have the following common behavior.

* At 169 the warning flag is clear. At 170 it sets. The selected buzzer table begins with 18000, 50, 400 through 179 and 18000, 50, 100 from 180. The first number is a timer setting, not a frequency in Hz. The on-time stays the same and the pause shortens. The nominal cycles are about 450 and 150 ms if continually reissued. Display updates can affect the cadence. No audio recording or timing measurement was made.
* Both patterns share the same SWR warning indication. A serial warning S alone does not identify the cadence, time remaining or alarm cause. Other indications can take priority. The tone branch can also run in STANDBY.
* On seven builds marked P301 below, the early warning flag can set at 170 even though the OPERATE display routine suppresses the HIGH SWR marker, tone and associated power change at raw power P ≤ 300. Both software timers require P ≥ 301 to start. A running timer can continue at exactly 300 if its other input remains valid. At 299 it enters recovery. The display routine may independently remove the warning marker at 300.
* P is an internal intermediate. **301 does not mean 301 W.** The June 2026 V3 power conversion at code offset `0x17bec` applies a band and level factor and a further correction. With factors 100 and 1000, integer division gives about 30 W at P = 301. This example is insufficient to set a universal threshold in watts.
* The four 2K-FA builds have no matching pair of tone comparisons or numeric ATU countdown to event `0x15` in this trace. They all implement the hardware input path. Do not extrapolate the smaller models' beeps to the 2K-FA. The 1K-FA is outside the dataset.

## Per-build results

Each timer shows **trip ticks / recovery ticks**, nominally milliseconds. A dash means the corresponding path or condition was absent in this trace. Direct gives the inclusive ATU threshold followed by its timer. Warning uses the sustained HIGH SWR marker beginning at 1.70. P301 applies only to the software paths. Pin is the separate active-low input. P and Q are raw values, respectively the higher and lower RAM addresses in the pin row of [timers.csv](timers.csv) when two sources are present. The 2K-FA has only P. Pin arms under the condition shown while TX and the appropriate operating screen are active.

| ID | Model | Firmware | Power change | Warning | Direct | P301 | Pin | Pin arm |
|---|---|---|---|---|---|---|---|---|
| 11 | 1.3K-FA | 14_10_15_A_15s.pk2 | MAX to MID | - | - | - | 1000/500 | P>=51 & Q>=101 |
| 9 | 1.3K-FA | 31_07_18_C_15s.pk2 | MAX to MID | - | - | - | 1000/500 | P>=51 & Q>=101 |
| 12 | 1.3K-FA | 30_09_20_D.pk2 | MAX to MID | - | 1.91 20/5 | - | 50/20* | P>=51 & P>=Q |
| 13 | 1.3K-FA | 02_12_20_C.pk2 | MAX to MID | - | 1.91 20/5 | - | 50/20 | P>=51 & P>=Q |
| 14 | 1.3K-FA | 09_03_21_A.pk2 | MAX to MID | - | 1.91 20/5 | - | 100/10 | P>=51 & P>=Q |
| 0 | 1.3K-FA | 09_11_21_B_V3.pk2 | LOW 8000 | 8000/100 | 2.01 5000/20 | - | 100/10 | P>=11 & P>=Q |
| 15 | 1.3K-FA | 09_11_21_C_V3.pk2 | LOW 8000 | 8000/100 | 2.01 5000/20 | - | 100/10 | P>=11 & P>=Q |
| 16 | 1.3K-FA | 21_09_22_A_V3.pk2 | LOW 8000 | 8000/100 | 2.01 5000/20 | - | 20/4 | P>=Q |
| 17 | 1.3K-FA | 19_09_23_A_V3.pk2 | LOW 8000 | 8000/100 | 2.01 5000/20 | - | 100/10 | P>=Q |
| 18 | 1.3K-FA | 26_07_24_A_V3.pk2 | LOW 8000 | 8000/100 | 2.01 5000/20 | yes | 100/10 | P>=Q |
| 19 | 1.3K-FA | 22_10_24_A_V3.pk2 | LOW 8000 | 8000/100 | 2.01 5000/20 | yes | 100/10 | P>=Q |
| 1 | 1.3K-FA | 15_04_26_A_V3.pk2 | LOW 8000 | 8000/100 | 2.01 5000/20 | yes | 100/10 | P>=Q |
| 7 | 1.3K-FA | 08_06_26_A_V3.pk2 | LOW 8000 | 8000/100 | 2.01 5000/20 | yes | 100/10 | P>=Q |
| 20 | 1.5K-FA | 29_07_19_A.pk3 | MAX to MID | - | 1.91 1000/250 | - | 50/20 | P>=Q |
| 3 | 1.5K-FA | 13_05_21_A.pk3 | MAX to MID | - | 1.91 20/5 | - | 100/10 | P>=51 & P>=Q |
| 21 | 1.5K-FA | 01_07_21_A.pk3 | LOW 20 | 8000/100 | - | - | 100/10 | P>=51 & P>=Q |
| 22 | 1.5K-FA | 28_09_21_A_V3.pk3 | LOW 8000 | 8000/100 | 2.01 5000/20 | - | 100/10 | P>=11 & P>=Q |
| 23 | 1.5K-FA | 18_10_21_B_V3.pk3 | LOW 8000 | 8000/100 | 2.01 5000/20 | - | 100/10 | P>=11 & P>=Q |
| 2 | 1.5K-FA | 24_01_24_A_V3.pk3 | LOW 8000 | 8000/100 | 2.01 5000/20 | yes | 100/10 | P>=Q |
| 8 | 1.5K-FA | 08_06_26_A_V3.pk3 | LOW 8000 | 8000/100 | 2.01 5000/20 | yes | 100/10 | P>=Q |
| 6 | 1.5K-FA Taurus | 08_06_26_A_T.pk4 | LOW 8000 | 8000/100 | 2.01 5000/20 | yes | 100/10 | P>=Q |
| 24 | 2K-FA | 17_05_11_A.pk1 | - | - | - | - | 1000/500 | P>=51 |
| 10 | 2K-FA | 13_08_20_A.pk1 | - | - | - | - | 1000/500 | P>=51 |
| 4 | 2K-FA | 13_08_20_D.pk1 | - | - | - | - | 1000/500 | P>=51 |
| 5 | 2K-FA | 08_06_26_A.pk1 | - | - | - | - | 1000/500 | P>=51 |

The asterisk on ID 12 means **5/2** instead of 50/20 for raw selectors 24 and 26 at RAM offset `0x1a3`. IDs are Menu Lab profile indices. Filenames identify the tested images even when the internal revision differs, as on ID 14. IDs 7 and 8 have identical image contents. [The CSV matrix](matrix.csv) includes SHA-256 hashes and tuner selectors.

### Power reduction

The seven MAX to MID builds reduce level code 2 to 1 on the eligible warning update. Levels 0 and 1 stay unchanged. LOW 20 and LOW 8000 indicate a separate delay latch that permits a change from MID or MAX to LOW after 20 or 8000 ticks. The next eligible display update must still see the warning. On the dual-timer builds the 8000-tick action competes with an alarm at the same nominal time, and a higher ratio or hardware fault may already have ended TX. A visible change to LOW before STANDBY is therefore not guaranteed. This trace establishes runtime level changes only.

### What changed over time

* The 2015 and 2018 1.3K images have the two beep patterns and power reduction with only the pin route found for the SWR alarm. The two 2020 and March 2021 images add a very short 1.91 countdown. November 2021 B and C share the later pair of long timers.
* The 2019 1.5K uses a full 1000 ticks at 1.91. May 2021 uses 20 ticks. July 2021 is unusual with fast power reduction and an 8000-tick warning timer alone. Both 2021 V3 images studied add the 2.01 timer.
* The 1.3K September 2022 V3 pin timer is unusually short at 20 ticks. The next sampled revision returns to 100. The P301 condition first appears in the sampled 1.5K in January 2024 and 1.3K in July 2024. These are observations at available releases, not exact dates for unobserved changes.
* The 2026 Taurus matches the later V3 timing. Both August 2020 2K revisions and the 2011 and 2026 2K images share the 1000/500 pin behavior.

## From measurement to STANDBY

1. The periodic interrupt checks TX and a set of permitted screen states, given per version in timers.csv. The pin route samples bit 15 of `0xBF886010` active low, subject to the pin qualifications above. In isolated replay this route reaches the alarm with the software SWR value left at zero. The physical detector's trip ratio and the actual RF waveform are unknown. A digital input alone cannot determine either.
2. The direct path compares ATU hundredths. The warning path reads the display routine's marker. Each qualifying path arms its own countdown on the initial sample. Each following tick decrements it. Loss of TX resets an active timer. A brief improvement starts recovery while the original countdown continues. If the condition returns before recovery completes, the countdown resumes with the elapsed ticks already deducted. A long enough recovery clears the pending state. In all 57 routes an improvement on the final tick still produced the event. The pin arm predicates in the table need not be identical to the conditions for staying armed.
3. On expiry the code sets bit 0 of the fault word and posts event `0x15`. The main loop dispatches the event in an eligible screen state. With that bit alone the alarm message is **SWR EXCEEDING LIMITS**. These paths converge, so that text alone cannot distinguish which countdown expired.
4. In 23 profiles the handler directly clears the OPERATE latch. On the September and December 2020 1.3K builds it first clears TX and enters alarm state 15. The subsequent alarm screen processing with TX clear uses the common standby routine at offsets `0xc8a0` and `0xc950` respectively, clearing OPERATE at `0xc940` and `0xc9f0`. A zero in the direct clear column denotes that distinction. The oldest 2K latch was identified by output control, without assuming modern serial formatting.

For a concrete example, ID 7 has the pin check at `0x3178`, direct check at `0x33d8` and marker check at `0x3514`. They use RAM states `0x244`, `0x250`, `0x256` and the same fault word `0x3ec`. The dispatcher calls the handler at `0x109a8` and the store at `0x10a28` clears OPERATE at RAM `0x3b2`. Add `0x9D000000` to code offsets and `0xA0000000` to RAM offsets.

The core timer uses a count interval near 18000 with trim and a divide-by-two step. The firmware's 1000-tick timekeeping supports the nominal millisecond interpretation. Tick counts are stronger evidence than elapsed seconds. Actual oscillator rate, sample refresh, queue latency, relay motion and RF cutoff time were not measured.

## Other thresholds and misleading symptoms

**2.50 while already in STANDBY.** IDs 3, 14, 21 and the 13 dual-timer profiles have an additional comparison. With a nonzero test value in the tuning cache, 249 left it intact and 250 cleared it only with OPERATE already zero. The June 2026 V3 comparison at `0x13190` leads to a zero store at `0x131a4` to RAM `0x378`, used by the tuning update at `0x17114`. That branch does not post the SWR fault. In OPERATE a reading of 2.50 already qualifies for any lower numeric threshold present. This test cannot exclude a separate analog trip near 2.50.

**3.50 and 5.00 on SWR ANT.** The tuner has its own decision, based on antenna-side mismatch. At or above the selected limit the branch sets diagnostic bit `0x40` in the tuner status word. This is a tuning inhibition, separate from the event `0x15` alarm. The ANT500 column in matrix.csv lists the sampled selector values giving 5.00. Other tested values give 3.50. A dash means fixed 3.50 in this trace.

* The earliest two 1.3K and the three pre-2026 2K builds use fixed 3.50. The 2026 2K uses 5.00 for series selector 3.
* Most V3 images use 5.00 for series selectors 2 and 3. Taurus includes 1 as well.
* Earlier code uses a different raw identifier. IDs 3, 12, 13, 14 and 21 accept decimal 23 through 26 for 5.00. ID 20 accepts 23 and 25. ID 22 accepts 23 through 26 plus 33 and 35. Synthetic selector probes do not establish which hardware can run each firmware.

The [SPE 1.3K-FA Third Series operating description, p. 23](https://www.spetlc.com/images/download/1.3K-FA/User.Manual.EXPERT.1.3K-FA-EN-rev.3.2.Third.Series.pdf#page=23) and [diagnostic section, p. 60](https://www.spetlc.com/images/download/1.3K-FA/User.Manual.EXPERT.1.3K-FA-EN-rev.3.2.Third.Series.pdf#page=60) give different levels of detail on warnings, protection and tuning. The comparisons above are from the named images. They do not establish the external circuit's calibration.

**Alarm S has multiple causes.** Distinguish the warning field from the alarm field. In 23 images a different event, `0x1D`, can also set the S alarm flag. With TX and mode enabled, the first raw reading at least 120 and the second at most 10 arm a 3000-tick check. IDs 12, 13 and 20 have an additional enable at RAM `0x181`. The corresponding alarm text is POSSIBLE FILTER FAULT on IDs 4, 5, 9, 10 and 20 and LOW EFFICIENCY on the other 18. See [alternate.csv](alternate.csv) for the actual source addresses. The two remaining images, IDs 11 and 24, have no such matched route. Forcing individual mask bits in the handler also exposed other labels in [alarm.csv](alarm.csv). A forced mask alone is insufficient evidence of a live trigger.

## Evidence and reproducibility

This is offline instruction-level testing of specific PIC32 routines. No amplifier was keyed. The script checks each image against the Menu Lab SHA-256 manifest, maps its code pages, executes the original MIPS branches with synthetic RAM and peripheral inputs and intercepts unrelated output helpers. The 25 profiles cover 13 1.3K, seven standard 1.5K, one Taurus and four 2K images.

* [timers.csv](timers.csv) maps 25 pin, 18 ratio and 14 warning routes. For each, the replay counts from arming through expiry, checks the fault bit and actual queued event, then feeds the event into the dispatcher and checks the handler. The two delayed OPERATE clears were examined separately from this scripted direct-handler test. The last_tick_trip column records queue activity on last-tick recovery.
* [probes.csv](probes.csv) tests arming boundaries, mode, TX, pin and raw readings. The warning timer receives a synthetic boolean marker derived from the test ratio. The upstream display routine is exercised separately in [warning.csv](warning.csv), including the 2.50 cache test. [tone.csv](tone.csv) isolates the later buzzer branch starting with a cleared flag. It omits the earlier flag store by design.
* [tuning.csv](tuning.csv) tests both sides of the selected antenna thresholds. [alarm.csv](alarm.csv) records message and flag mapping for individual masks. [alternate.csv](alternate.csv) tests the other event at its boundaries and advances its counter to the final tick.
* To repeat the seven raw CSV exports, use Python with Unicorn installed and a matching Menu Lab v1.3.0 tree populated with all 25 images in manifest order. Run `python trace.py "path/to/menu-lab"` with assertions enabled. The summary matrix and report are separate derived files. The archive contains no firmware.

These are isolated path replays, not continuous whole-amplifier simulations. No analog input calibration, undocumented external detector behavior, concurrent fault priority, physical relay timing or exhaustiveness beyond these firmware paths is claimed.
