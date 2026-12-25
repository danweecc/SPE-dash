# SPE Expert automatic tuning — what gets saved, what gets restored, and why it can take minutes

## What happens when tuning stops?

**A normal firmware abort requests a reload of the saved tuning record.** It discards the search result. If antenna, band, sub-band and bank or input remain unchanged and the tuner started on its stored setting, this normally gets you back to the starting match. It is a fresh lookup, so an unsaved adjustment made before TUNE need not come back. The live relays can remain at the trial setting during the failure indication and while the reload waits in the queue.

**A completed search saves its selected result.** The normal completion path does not compare that result with the original stored match. It can finish at an indifferent SWR, or even worse than an earlier trial, and still request a save. A disappointing match alone is insufficient evidence that the cycle aborted.

These findings cover the [25 profiles in the matrix](matrix.csv). They describe automatic tuning. Manual tuning has a separate SAVE operation. A power interruption, processor reset, external protection or operator cancellation is not equivalent to the automatic failure handler.

| Condition | Firmware action | Effect on the tuning record |
|---|---|---|
| Waiting for TX at start, no TX before timeout | On 24 builds the wait expires after roughly 3 s and selects state 10. The 2011 2K uses a different fixed start delay | Normal failure requests reload |
| SWR ANT at or above its selected 3.50 or 5.00 limit during admission | State 12, high antenna SWR indication | Reload, no new match |
| ATU bypass at admission | State 11, tuning prohibited | No save. Bypass can keep the network out of circuit |
| Band or antenna unavailable, or applicable SO2R conflict | State 14 | Reload for the current context when allowed |
| Forward input stays below the usable threshold during search | State 13, NO INPUT POWER / TUNING HALTED | Reload. Even a completed first pass is discarded |
| Accepted nonzero measurement below 1.02 in states 1–7 | State 9 immediately after measurement qualifies | Save the current match |
| Search reaches the end of both capacitor configurations | State 8 selects between the two endpoints and enters state 9 | Save the selected match |
| Second accepted TUNE key during the receive gap in automatic tuning | In June 2026 V3 the key toggles off the request and clears active tuning | No direct save or reload in this key path. A later normal reload can restore memory. Immediate physical rollback is unconfirmed |
| Hard power loss or unrelated fault | Outside the tested normal exit sequence | No guarantee about live positions or an interrupted write |

### Timing and gates

The 24 newer images use states 15–17 to initialize, wait for the TX indication, then allow about 500 ms before state 0. The 2011 2K image uses a 1500-tick start interval. State 0 checks antenna SWR, bypass and a status mask. The mask is `0x0006` on the four 2K and the 2015 and 2018 1.3K images, and `0x4006` elsewhere. In June V3, bits 1 and 2 cover antenna availability and band validity, and bit 14 denotes an SO2R antenna-selection error. The [SWR study](SWR-report.md) gives the 3.50/5.00 selector rules.

The antenna-side limit is an **entry check**. In all 25 images I injected SWR ANT = 99.99 after leaving state 0 and the next valid 1.01 search result still succeeded. I also injected eight consecutive high search readings above 5.00 and the search continued. The tuner uses its own forward/reflected measurement during the search. A poor trial can change the step size without causing an abort. An initial internal measurement of 5.00 or above can cause reseeding. Other protection outside the search can still intervene.

States 11–14 hold the indication for approximately three seconds, then proceed to state 10. State 10 clears tuning and queues event 4. No TX at startup can reach 10 without another full indication interval. State 9 instead queues event 5. Releasing PTT during a sweep and removing RF are distinct inputs. The active search checks forward signal rather than treating a TX bit transition as immediate completion.

### RF loss is tolerated briefly

The measurement code normally waits 47 periodic calls per decision, collecting 32 sample pairs after settling. The oldest 2K uses 42 calls. If the scaled forward value is below 26 on the smaller models or 21 on the 2K, the ratio becomes zero. These are internal detector units. The 2011 2K also scales forward amplitude by 1.5 before comparison.

After a valid decision the routine permits 80 low-signal retries. The 81st consecutive insufficient window delivers zero to the active search. In replay that gave **3.807 seconds** on 24 builds and **3.402 seconds** on the 2011 2K, followed by about three seconds of failure indication before reload. Actual loss can begin partway through a measurement window. The earlier admission phase can have different timing. A valid window resets the allowance, so intermittent drive can cost a great deal of time without ever timing out. In a synthetic June 2026 run, ten missing windows followed by one usable window repeatedly stretched a 38.9-second search to 426.6 seconds.

## How the winner is chosen

1. The tuner starts from working L, C and capacitor side unless it reseeds. The side determines whether L or C is explored first. States 1–3 search L and 4–6 search C. The routine tries increasing, reverses or backs up after a worse score, and stops at range limits. L runs from 0 to 127 and C from 0 to 1023, with unavailable C codes skipped. The newer routines vary step sizes by band and measured mismatch.
2. **Every local comparison divides the SWR hundredths by three, truncating both results.** Only a higher quotient is worse. For example, 150, 151 and 152 all score 50. In a June 2026 replay the tuner continued in the same direction through 1.50, 1.51 and 1.52 and backed up at 1.53. The reference gets updated as the search moves. It does not preserve a global minimum.
3. A valid 1.01 ends the search at once. Exactly 1.00 has an additional confirmation rule, up to three repeats before accepting the fourth identical window. Zero indicates insufficient input. A constant 1.02 does **not** qualify for early success.
4. State 7 counts complete L/C rounds. After eight rounds per side on 24 builds, or four on the 2011 2K, state 8 stores the first endpoint, changes capacitor side and reseeds for the second pass. An early success skips the remaining rounds.
5. At the second endpoint the comparison uses the raw recorded ratios. It restores the first endpoint only if its value is strictly lower. With equal values the second stays selected. The code uses the available measurement, so it need not have remeasured a just-restored relay combination. No final comparison against the pre-tuning record was found.

I forced the first endpoint to L=12, C=80, side 0 at 1.50 and the second to L=15, C=90, side 1. Every image kept the second at 1.40 and 1.50 and restored the first at 1.60. The firmware then selected the success path.

## Why a cycle can look endless

The number of rounds is limited, but each round can contain a very large number of trials. I found no overall elapsed-time cutoff in the search itself. The following controlled replays began at L=10, C=100, side 0, with an accepted initial 1.50. The simulated detector then reported 1.50 for every trial. These deliberately extreme tests measure algorithm behavior, not typical durations or safe transmission times.

| Band selector | Approximate band | 24 newer images | 2011 2K |
|---|---|---:|---:|
| 0 | 160 m | 39 s | 2 min 52 s |
| 1 | 80 m | 1 min 15 s | 2 min 52 s |
| 2 | 40 m | 4 min 51 s | 4 min 17 s |
| 3 | 30 m | 28 min 48 s | 12 min 50 s |

The June V3 selector 3 case took 36,756 further decisions after the initial measurement. At 1.50 the step on that selector can be one relay code. A synthetic 1.02 plateau took just as long. In contrast, a fixture that made each attempted directional step clearly worse completed in about 5.36 s. A second June V3 experiment gave the detector a shallow minimum near the starting position. Widening that low-change region lengthened the search from about 26 s to almost 29 minutes. See [slope.csv](slope.csv). The reflected sample was 50 plus the integer part of (5 × absolute L deviation + absolute C deviation) divided by width, capped at 140, with forward sample 250. This is a controlled score surface, not an RF network model.

**A genuine non-progress loop is also possible under forced conditions.** After entry I asserted the internal bypass flag while providing a valid steady 1.50. The setter refused the requested change but its caller continued as if the step had been taken. All 25 remained in state 5 at C=100 for 1,000 windows. On June V3 I separately ran every sampling call, observed the stall, then cleared the injected flag and saw C advance again. The same flag already set at entry rejects the tune. A [follow-up replay](Manual-and-bypass.md) reproduced the stall without forcing the flag when TX moved to an input whose antenna had bypass selected. Whether a particular installation permits this transition remains unverified.

### How to distinguish these cases in an existing recording

* Frequent relay activity with little change in SWR ATU suggests a broad or quantized score plateau. A slowly changing load or a radio changing its own matching network could complicate the measurements. These are hypotheses to check.
* Long gaps with intermittent forward power suggest the retry counter. Continuous loss should eventually show the no-input message during active search.
* Steady usable RF with no apparent movement could indicate a blocked change. Audio alone cannot prove that L and C are stationary. Check a recording for changes of antenna, band, bypass, TX or a renewed TUNE command.
* A return to the old stored match after a warning fits an abort. A different stored record after an apparently poor tune fits a completed search. Record the exact warning and both SWR values. Do not keep transmitting simply to wait out the simulated durations.

## Evidence and scope

June 2026 V3 code offsets relative to `0x9D000000` include measurement `0xCC18`, comparison `0xCE4C`, state machine `0xD288`, admission `0xD434`, round counter `0xD860`, endpoint selection `0xD894`, success `0xD34C` and failure `0xD370`. Event 4 enters the reconfiguration path at `0x198C8`, calling the L and C/side readers at `0xC19C` and `0xBCA4`. Event 5 at `0x19AA4` calls the C and L save routines. The TUNE toggle is at `0x18D30`. The 2020 and 2026 2K bypass branch can skip the reader calls. The stored match and actual energized network are distinct.

[atu-cases.csv](atu-cases.csv) contains 253 firmware replays. [exits.csv](exits.csv) records event arguments and reader tests for every build. To regenerate, run `python atu.py "path/to/menu-lab"` and `python exits.py "path/to/menu-lab"` beside tuning.csv with Unicorn and Menu Lab v1.3.0 plus the original images. Leave Python assertions enabled. The scripts check image hashes. They execute the actual decision and relay-code logic in memory, substituting detector inputs and intercepting physical relay outputs. Most tests jump to the end of each sampling window. One June V3 check runs all the sampling calls. Timing estimates multiply decision windows by nominal tick duration and omit startup, queue delays and small state transitions.

The exit test captures the event passed to the queue and separately executes the load routines with mocked EEPROM bytes for L=35, C=342, side 1, replacing working values 3, 4, 0. Address selection helpers and peripheral calls are stubbed. The dispatcher connection was traced in code. This is not a full power-cycle test, a physical relay observation or evidence that every fault reaches the queue. No live RF was transmitted.
