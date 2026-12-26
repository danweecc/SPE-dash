# ATU request handling, relay timing and detector feedback

[Eight timer traces](switch-race.csv) · [Antenna trials](relay-routes.csv) · [Paired application traces](relay-full.csv) · [ADC window traces](relay-samples.csv) · [Earlier switching study](SWITCH-TIMING.md)

[Switching guards, tuning samples across 25 builds and reference controller](SWITCH-CONTROL.md)

> [!WARNING]
> Run these tests only in the offline simulator. The traces describe firmware instructions and deliberately simplified virtual circuits. Relay timings are examples, not measured specifications. They cannot establish safe RF switching, protection thresholds or suitability for hardware.

## Why the return request disappears

In eight application pairs, CPU1 uses a shared switching request and one busy countdown. The second accepted change wrote 2 to a byte that already contained 2. The active timer prevented rearming. When the timer ended, CPU1 cleared the byte without issuing another event 3. The result was a 7.140 MHz selector with the last network still from 7.160 MHz.

The 160 ms excursion starts at time zero. These are hooks immediately before instructions in the June 2026 1.3K-FA CPU1 application. PC offsets are hexadecimal relative to 9D000000. Execution used the original application logic in Startup Lab.

| Model ms | Site | Live observation |
| ---: | --- | --- |
| 92 | 173A0 | The outgoing change requests 2 at RAM 03B3. Row 80 becomes 81. |
| 92 | 2B38, 2B40, 2BB4 | Busy is zero. The timer arms, sets busy and loads 500 counts. |
| 160 | RF input | The virtual input returns to 7140 kHz. |
| 222 | 2BE0 | With 240 counts left, CPU1 posts event 3 for row 81. |
| 249.5 | 173A0, 2B38 | Request already equals 2. Row becomes 80. Busy is one and 186 counts remain. The branch skips the arm and state reset at 2B40–2B44. |
| 342 | 2C78 | The countdown reaches zero and the routine clears the request. No second post in the observation interval. |

The eight [per-build records](switch-race.csv) contain two requests, one arm, one timer load, one event post and one clear each. The guard column is sampled at the first check after a request. Repeated busy polling is suppressed. The 2023–24 builds post at 2C10 and clear at 2CA8. Taurus uses a distinct timer address and clears at 2C84. These traces are confined to the exercised RF path. The remaining 17 packages did not show this mismatch under the specific earlier test.

For a replacement controller, retain a generation number for each qualified target. Completing one transaction should acknowledge only its own generation. While inhibited, compare the latest qualified target, network commands and estimated contact state. A pending change needs another transaction even when the earlier timer ends.

## Try the contact model

Use the source build with an RF bench profile for the supported June 2026 applications. Pause, open **Power and faults**, set pull, drop and bounce in simulated milliseconds, then enable **Relay feedback**. The defaults are 5, 3 and 0. Toggle off and back on to create a new bank with new delays. This starts with released contacts. Let them settle. Enable the RF source or load model to supply ADC inputs. With the option off the original working-RAM model remains active.

The **Stuck** selector holds a single contact in its current state. Choose None to release the fault. L0 and C0 are the least significant bits. ANT0–5 and F0–7 are command bits, not connector numbers. The readout shows estimated L, C, side, K_OUT, decoded antenna, filter mask and count of pending transitions. The existing Freeze L/C override takes precedence for the L/C values. Disable it for ordinary contact tests.

For per-contact settings in a script, set these before the first step.

~~~python
from relay_bank import Contacts, Timing
rack = rig.board.contacts = Contacts(Timing(5, 3, 0))
rack.overrides["L0"] = Timing(8, 4, 2)
rack.stuck.add("C2")
~~~

The model samples output latches at slice boundaries. Commands that start and end within one slice can be missed. Repeated commands do not postpone an existing transition. A reversal before movement cancels the pending edge. Bounce is a single deterministic reversal halfway through the configured bounce interval, with final settlement at its end. Sub-slice transitions appear in rack.history but can be invisible to the sampled ADC. Power loss commands release. Stuck contacts stay frozen.

## Output map and limits

| CPU1 expander | Interpretation |
| --- | --- |
| 21 A bits 0–6 | Seven inductance commands. Nominal binary weights begin at 0.05 µH. |
| 21 A bit 7 | K_OUT observed separately. It stayed low during the standby tuning trial. The RF calculation uses the firmware bypass flag. |
| 20 A, 20 B bits 0–1 | C0–C9. The existing nominal pF weights are 2.5, 5, 10, 20, 40, 80, 164, 328, 660 and 1320. |
| 21 B bits 0–1 | C_IN and C_OUT. The working side bit tracked C_IN. The shunt orientation remains a hypothesis, reversible with the existing flip option. |
| 20 B bits 2–7 | Antenna field. Contact feedback selects the corresponding load when following assigned antenna profiles. |
| 21 B bits 2–4 on the 2K reference | Decoded filter selection. The bank takes the existing filter model's coil command after its opto and supply faults. |
| 22 A on smaller units | Raw filter commands. The existing [filter model](MOTHERBOARD.md) and this additional contact readout are separate. |

The filter and K_OUT indicators are observational. No measured filter transfer, contact resistance, arc, RF suppression or transient response is inferred. Unknown antenna profiles disable modeled RF when following antenna assignments. Neither or both capacitor-side bits active also disable modeled RF while the tuner is in circuit. This is a simulation fallback. The actual electrical consequence is unknown.

### Antenna encoding

| Connector | CPU1 field, decimal | CPU2 21 word in RX | CPU2 21 word in TX |
| --- | ---: | --- | --- |
| ANT1 | 0 | E61C | E63C |
| ANT2 | 3 | C65C | C67C |
| ANT3 | 5 | C61C | C63C |
| ANT4 | 9 | A65C | A67C |
| ANT5 | 17 | A61C | A63C |
| ANT6 | 33 | 865C | 867C |

The [synthetic assignments](relay-routes.csv) use the June 2026 2K-FA for all six and the June 2026 1.3K-FA for the first four. The two buses are separate. These are electrical command patterns as represented by expander latches. A zero field therefore cannot automatically be treated as no antenna. No physical connector continuity or external remote switch was verified.

## What the tuner measures

The June 2026 PK2 application calls the tuner at +3B68. The routine at +CC18 decrements a counter. At +CD28 the code accumulates only while the remaining count is 32 down to 1. It reads detector channels 0 and 1 via +CD34 and +CD48. When the counter reaches zero, +CC3C begins calculating the result using the sums shifted right by five. The [instruction hooks](relay-samples.csv) record +CD34 and +CC3C at the start of each execution slice. Negative times precede PTT. ADC values are synthetic.

In a 100 ohm fixture at 7140 kHz the virtual TUNE key was pressed in standby before PTT. During the search, many successive network commands were 47 ms apart. A new command is not guaranteed every window. At 563 ms after PTT, L remained at 4 while C changed from 22 to 38. The 32 forward/reflected pairs were collected at 577.5 through 608.5 ms. The first sample was **14.5 ms after the observed command**, within the half-tick resolution of the experiment. Treating the entire 47 ms as relay settling time would be incorrect.

| Equal operate and release time, bounce off | Samples still at C=22 | Samples at C=38 | First state 9 after PTT | Final working L/C | Final model SWR |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5 ms | 0 | 32 | 10.952 s | 2 / 8 | 1.989 |
| 35 ms | 21 | 11 | 7.474 s | 26 / 104 | 1.309 |
| 60 ms | 32 | 0 | 9.119 s | 64 / 384 | 71.955 |

These rows are three independent executions. The sample counts describe one shared early step. Later search paths diverge. State 9 marks completion, not a good match. The extreme last value is a calculation for ideal reactive components in a deliberately adverse simulation. It is not an observed amplifier reading. The better result at 35 ms does not mean slower relays improve matching. A search can take a different path when it evaluates a mixture of two networks. No calibrated output power, real load or measured relay specification was used.

On the same image in the manual page, each of L+, C+, L− and C− changed its working code and expander command at 36 ms after virtual key closure. With the 5 ms travel setting the first observed matching contact was at 41.5 ms. The keys were spaced by 350 ms. This trial had no transmit drive and did not exercise SAVE. There is no evidence from it of a firmware-enforced minimum contact dwell between repeated manual actions.

## The stale selection reaches the ADC

In a separate 50 ohm fixture we seeded slot 60 with 4/22 and slot 61 with 12/90. Both used side zero. The 160 ms frequency excursion was repeated with gated counter input, paired applications, contact feedback, 5 ms travel, a 6 W synthetic source at zero added gain and no analog trip model. These codes deliberately differ from the selector-only experiment.

| End of stage | Selected | Contact L/C | Forward ADC | Reverse ADC | Calculated SWR |
| --- | ---: | --- | ---: | ---: | ---: |
| 7140 before excursion | 60 | 4/22 | 122 | 4 | 1.062 |
| 7140 for 2 s after return | 60 | 12/90 | 122 | 17 | 1.319 |
| Following virtual PTT cycle | 60 | 4/22 | 122 | 4 | 1.062 |

This demonstrates a detector consequence in the model while physical load and returned frequency stay fixed. It does not establish that a particular warning or shutdown will occur on a real unit. The simulation does not include a measured PA inhibit envelope.

## Replay

Use the embedded evidence without any firmware by running the first two commands from this directory. The remaining scripts take a private Menu Lab directory containing emulator.py and the full package set. They overwrite only their local CSV reports. Running the instructional traces requires Unicorn and Capstone.

~~~text
python verify_relay.py
python test_contacts.py
python switch_race.py MENU_LAB_DIRECTORY
python relay_routes.py MENU_LAB_DIRECTORY
python relay_live.py MENU_LAB_DIRECTORY
python relay_samples.py MENU_LAB_DIRECTORY
python verify_relay.py
~~~

The optional panel regression takes a private June 2026 V3 PK2 file as the argument to test_contacts.py. The full trial table records changes and stage ends. The command and actual columns use digital codes. The ratio column is the firmware's internal ratio field, distinct from instantaneous model SWR. The sample trace stops 1250 ms after PTT. Full auto trials stop 250 ms after a terminal state, subject to a 20 s observation limit.
