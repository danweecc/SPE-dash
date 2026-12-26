# Switching from a counter reading to an ATU command

[Relay feedback, ADC sample timing and the ATU busy flag](RELAY-TIMING.md)

[Interactive timeline](switch-timeline.html) · [Complete stages](switch-times.csv) · [Excursion summary](switch-recall.csv) · [Fresh starts](switch-isolated.csv) · [Continuous run](switch-pulses.csv)

Open the HTML locally in a browser. It works offline without amplifier firmware. Select a package and a stimulus. Each bar ends at the first occurrence of that event in the selected stage. Expand the log for repeated writes and exact order. All times below are simulated milliseconds under the [effective /8 clock model](RF-COUNTER.md). They describe firmware commands. The physical divider, relay travel, contact bounce, bias current, supply decay and RF suppression remain unverified.

> [!WARNING]
> The keyed crossings below deliberately exercise abnormal inputs in software. Keep actual interband changes in STANDBY. Do not reproduce these experiments on a live amplifier or use the observed delays as hardware specifications. Use disposable virtual EEPROM.

## A short excursion can leave the wrong network commanded

The main finding is a reproducible discrepancy between the selected slot and the commanded network. From a fresh startup, hold 7140 kHz for 420 ms, step to 7160 for 160 ms, then return to 7140 for 2000 ms with PTT still asserted. We seeded consecutive slots with distinguishable values. All 25 ended on slot 60. The working RAM and last commanded L/C agreed with each other in every case.

| Result after return | Packages |
| --- | ---: |
| Did not select the excursion slot during the pulse | 6 |
| Selected slot 61 and ended with the slot 60 network | 11 |
| Selected slot 61 and retained its network despite selecting slot 60 again | 8 |

The eight mismatches were observed on the following builds.

* 1.3K-FA — 19_09_23_A_V3, 26_07_24_A_V3, 22_10_24_A_V3, 15_04_26_A_V3 and 08_06_26_A_V3
* 1.5K-FA — 24_01_24_A_V3 and 08_06_26_A_V3
* 1.5K-FA Taurus — 08_06_26_A_T

On the June PK2 pair, time relative to the return step makes the race visible. The first exact 7140 reading appeared at +4.5 ms. CPU1 sent L 61 at +62.5 and C 161 at +63. Only at +90 did the selector return to slot 60. RF1 fell at +177 and CPU2 RF0 at +224.5. Working RAM still contained 3D A1 00 00 at +2000, matching slot 61. No correcting L/C command appeared during that hold. Across the eight cases, releasing PTT left the L field at 61. In the next virtual PTT interval before RF resumed, the firmware commanded 60/160 again.

The June PK2 fresh-start sweep reproduced the mismatch at 160, 200 and 240 ms. The 60, 120 and 320 ms runs ended in agreement. These are discrete probes of a timing-sensitive condition. They do not define a guaranteed interval or prove immunity on the remaining builds. In the viewer choose **Fresh run, return after 160 ms** to see both steps on one axis. The continuous run is a separate experiment with 750 ms between pulses.

[Follow-up instruction traces](RELAY-TIMING.md) confirmed that the busy guard skips rearming and the original timer clears the shared request on all eight affected images. No physical relay positions, mismatch or damage were measured. A real load and analog protection could change the outcome.

### Replacement firmware acceptance test

Track the latest qualified target, the last network commanded and the estimated settling state separately. Capture input, bank, antenna, filter, slot and L/C together. Recheck the requested target before restoring transmit eligibility. If the target changed during switching, reconcile it while inhibited. A delayed completion for an earlier request must never mark a newer request complete. Test changes during measurement, qualification, relay command and settling. Include the 160 ms regression above. The study does not supply a safe mechanical settling time.

## What takes time

With CAT absent, the first correct measurement is only the first milestone. The firmware qualifies the candidate against [the active hold interval](studies/BANDS.md), changes the selected row, then recalls and commands the network. Even a change inside 40 m can take the long switching path.

| Transition, 25 paired builds each | First exact reading | New row sampled | First target L write | First target C low write |
| --- | ---: | ---: | ---: | ---: |
| 7140 → 7160 kHz | 5.5–15 | 89–185.5 | 101.5–222.5 | 101.5–223 |
| 7160 → 7140 | 4–17 | 89–179 | 99–220 | 99–220.5 |
| 7140 → 14200 | 5–10 | 90.5–181 | 101–264 | 101–264.5 |
| 14200 → 7140 | 4–11 | 89.5–182 | 102–248 | 102–248.5 |
| ANT 1 → 2, receive | — | same slot | 39–70 | 39.5–78.5 |
| ANT 2 → 1, receive | — | same slot | 39–64 | 39.5–78.5 |

Each column gives a range across builds for one stimulus schedule. These are not worst-case bounds. The last column excludes later duplicate writes, topology and high-bit commands, mechanical travel and peer recovery. A later C command need not imply a slower frequency counter.

## June 2026 1.3K-FA V3

| Event | 7140 → 7160 | 7140 → 14200 |
| --- | ---: | ---: |
| First correct frequency | 7 | 6.5 |
| CPU1 RA7 low and RF1 high | 92 | 91.5 |
| New row visible and CPU2 RF0 high | 92.5 | 92 |
| CPU1 filter port | 222, unchanged 80 hex | 242.5 A0 then 263.5 20 hex |
| Read new memory and write L | 222.5 | 264 |
| Write C low | 223 | 264.5 |
| CPU1 RF1 low | 337 | 336.5 |
| CPU1 RA7 high | 342 | 341.5 |
| CPU2 RF0 low | 384.5 | 368.5 |

In this image the timer at CPU1 +2B48 starts at 500 and queues event 3 at 240. The remaining counts of 10 and zero correspond to conditional bias restoration and clearing temporary suppression. At 0.5 ms per count those nominal delays are 130, 245 and 250 ms after the initial edge. Dispatch and bus writes add time. The temporary flag at +1753C suppresses bit 6 in SPI2 type 35. CPU2 extracts it at +20D0. All offsets are hexadecimal relative to the respective application base 0x9D000000.

The [GPIO study](SWITCHING.md) explains the limits of interpreting RF1 as active-low bias, RF0 as a supply command and RA7 as an unknown output. For example, January 2024 PK3 restores RF1 at 172 ms on the adjacent step, before the C command at 223 ms. The June 2026 PK3 restores RF1 at 337 ms. A test of RF1 alone would give different answers even though both applications commanded the same network at the same time.

## Filter and antenna order

On all 50 band changes CPU1 sent the target filter command before the target L byte in transaction order. Eight smaller models or revisions wrote 80 → A0 → 20 hex on the upward change. A0 contains both bits for about 21 ms. Five wrote zero then 20, and eight sent 20 directly. The return step reversed the endpoints. The four 2K applications changed bits 4–2 of expander 21 B from code 4 to 2 and back. Command overlap does not prove contact overlap. Physical polarity and switching topology require a board-specific model.

For all 150 steady transitions, CPU1 wrote the expected antenna field on 20 B before target L on 21 A, then C low on 20 A. The field can repeat an unchanged route. The antenna tests used the virtual ANT key in receive, in OPERATE with PTT released. They retained slot 60 and alternated EEPROM records 108B4 and 104B4 hex. Synthetic L/C values were 70/170 for antenna 2 and 60/160 for antenna 1. No automatic tuning search was requested.

The first 20 B route write followed the key closure by 34–70 ms toward antenna 2 and 34–64 ms on return. CPU2 also changed its own 21 A/B ports to 5C/C6 hex and back to 1C/E6. Its 21 A change came at 40.5–97.5 ms and 57.5–125.5 ms respectively. The two processors have separate I2C buses. These peer changes correlate with selection but do not establish which relay moves.

Every ANT press issued 20, 22 or 24 EEPROM byte stores. The adjacent steps issued none. Each interband step issued two stores on 18 packages and none on seven. The stores on the keyed crossings are associated with the C7–C8 improper band switch counter. They are distinct from tuning-memory reads.

## Reproduction and interpretation

Use a complete private Menu Lab catalog in the expected order. From the Startup Lab directory run the following commands with Python assertions enabled. The first command produces a large temporary JSONL trace, including repeated I2C writes.

~~~text
python switch_capture.py MENU_LAB_DIRECTORY raw-switch.jsonl
python switch_times.py raw-switch.jsonl
python switch_pulses.py MENU_LAB_DIRECTORY
python switch_isolated.py MENU_LAB_DIRECTORY
python switch_recall.py
python switch_plot.py
~~~

The steady sequence holds PTT, locks on 7140, then steps to 7160, 7140, 14200 and 7140 kHz. It removes RF and PTT for 500 ms before pressing ANT twice at 650 ms spacing. The synthetic input drives the gated counter with fixed ADC levels. The load does not react to a mismatch. The selected firmware runs in both processors. There is no CAT frequency injection. This is a recall study, separate from automatic tuning search, manual stepping, bank changes or external antenna switching.

In the CSV, M and P prefix CPU1 and CPU2 signals. M21A is CPU1 expander 0x21 port A. Values in the event stream are decimal. M21A bits 0–6 carry L, bit 7 is a separate output. M20A carries the low C byte. M20B includes the upper C bits and antenna field in the reference model. The chosen capacitors fit in the low byte. C side did not vary. P21A and P21B only record changed values. The band_op field packs band times ten plus the transmitted OPERATE bit. Read and write addresses in the event log are decimal. Empty fields indicate no matching event observed in that stage. In particular, L and C_low look for the ending slot's target. Check the raw events to see commands for a different slot.

GPIO and I2C callbacks log the beginning of a CPU slice. RAM and counter samples are taken after each half-millisecond step. A GPIO edge can therefore appear 0.5 ms before a related selector sample. Within the same CPU, I2C callbacks retain transaction order even when the times coincide. The sampled timing does not resolve physical skew or exact wire transfer duration. Long delays and repeat patterns can depend on the test phase, hardware identity, stored assignments, operating state and simulator scheduling.
