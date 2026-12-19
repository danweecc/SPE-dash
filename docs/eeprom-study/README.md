# EEPROM dependencies across SPE amplifier models

[Amplifier serial protocol](../amp-protocol.md) · [Recommended restore order](../amp-protocol.md#recommended-sequence) · [Firmware profiles](#build-coverage) · [Study data](#study-data)

Establish which ports are available in both banks before saving either bank's TUN ANT or RX ANT page. Then restore port policies and write the ordered antenna assignments last. On the 2K-FA, finish and verify INPUT 2 before enabling COMBINER.

**62 of 62 paired restores** matched both the reloaded screens and the modeled EEPROM. These tests changed both banks or inputs, including one bank using ANT5/6 and the other using RX-only where supported. The target came from the same firmware and emulator. The trials covered antenna dependencies. Full CAT and SET restoration on physical hardware remains unverified.

## What changed what

| Change | Observed consequence | Implication |
|---|---|---|
| REMOTE ANT SWITCH, SO2R MATRIX or COMBINER | All 102 directed replacements selected the new option and cleared the prior one. All-off was reachable. | Store one mode per applicable scope, with an off state. |
| Any of those modes on seven banked profiles | Four ports became six. RX ANT remained listed but could not be entered. After returning to off, seeded ANT2 RX Also returned to RTX, or RX-only Yes returned to No on the 2021 1.5K. All 42 round trips lost the seeded receive choice. | Reapply RX after returning to four ports. A temporary enable can destroy a prior value. |
| Same modes on three 2K profiles | Six ports remained. ANT2 RX-only Yes survived all nine mode round trips. COMBINER prevented INPUT 2 selection on all three. | Keep one shared policy and two assignment grids. Do not infer erasure from an INPUT 1 title. |
| TUN ANT Yes | A local bypass disappeared. Returning to No did not restore it in 50 of 50 slot probes. | Set tunability first. Reapply local bypass after assigning the port. |
| RX Only on the selected second antenna | On all 11 profiles the active slot returned to first in the 160 m test. An RX label can mask a stored bypass. | Restore the selector last. Never infer all policy bits from the suffix. |
| ANT key with populated slots | Changed the selected slot and next editor focus while the grid numbers stayed the same. | Read the help line, even after reopening the editor. |
| Changing an assigned port | The previous bypass did not follow the replacement port in the tested moves. | Compare number and suffix separately. |
| Changing bank | Changed the stored bank selector at 0x002C on eight banked profiles. | Bank selection itself can be persistent. |

## When hidden ANT5 and ANT6 assignments disappear

For each of seven profiles, two banks and three modes, the test assigned 5 and 6 on 160 m, switched to four ports and then re-enabled six ports. While hidden, the assignment appeared empty. The intervening action determined whether the original pair came back.

| Intervening action while restricted | Original 5/6 pair recovered |
|---|---|
| No save | 42 / 42 |
| ANTENNA SAVE in the restricted bank | 0 / 42 |
| ANTENNA SAVE in the other bank | 42 / 42 |
| TUN ANT SAVE in either bank | 0 / 84 |
| RX ANT SAVE in either bank | 0 / 84 |
| CONFIG SAVE or SET EXIT in the other bank | 84 / 84 |

In a separate 5b/6t test, direct replacement of one six-port mode with another preserved the displayed grid in 84/84 trials. OFF from standby also preserved that grid in 42/42 trials, despite issuing EEPROM writes. These are results for the tested starting screens only. Once a hidden pair was erased, restoring the mode before reassigning 5b/6t recovered the grid in 42/42 attempts. Trying assignment before mode recovered 0/42. In the successful cases a receive mask still differed from the synthetic target (63 versus 255). LCD recovery and byte identity are separate checks.

## Which orders passed

C means change CONFIG from COMBINER to off. T changes ANT1 tunability to No. R restores ANT2 receive policy. A repairs a rotated 160 m assignment and sets ANT1 bypass. The 2018 profile omits C. Each order starts from the same altered state within that scope.

| Test | Result |
|---|---|
| Every order, fixed starting cursor | 492 attempts. C → T → A → R passed 22/22. C → T → R → A passed 12/22. |
| Every order, title and help-line check | 492 attempts. Both orders above and C → R → T → A passed 22/22 each. |
| RX Only variant on six three-state profiles | 288 attempts. Each of those three orders passed 12/12. |
| Randomized band assignments | Six seeded cases per profile. Both C → T → R → A and C → T → A → R passed 66/66 each, with equal modeled bytes. |
| Both grids changed | 62/62 exact restores using policy before grids and final mode gating on 2K. |
| Whole-grid swaps | 46/46 nonidentity permutations of ports 1/2 or 1/2/3 returned exactly. 1,346 editable positions in each direction. The opposite grid stayed intact. |

The strongest general constraints are availability before assignment and tunability before bypass. RX and assignment were interchangeable in several tests. Putting RX first lets the final grid check catch policy effects. If an existing implementation assumes fixed focus, moving RX later only hides that defect. The ten unguarded failures of C → T → R → A occurred on profiles 3, 4, 5, 9 and 10, both sides.

## How to interpret the antenna editor

- **Focus matters.** After ANT selected slot 2, the help line read `SET 2nd ANTENNA ON 160m BAND`. On every two-slot profile, one right arrow followed by SET then changed the 80 m byte at 0x8102. On 2K the same action changed slot 3 on 160 m. Track the displayed ordinal and band on every step. Bound the search and stop on repeated choices.
- **Example swap.** For [1,2] → [2,1], free 1 and 2 to N or NO in the editor, choose 2 then 1, verify and save once. The tests freed all slots of a changed band. Freeing only the blocking slots is a possible optimization that needs separate testing. Avoid committing intermediate empty grids. Do not reuse offline key strings on equipment.
- **Suffixes depend on policy.** The same number can appear as 1t, plain 1, 1b or with an r indication depending on port and slot. TUNE set bypass on eligible plain entries. In the RX-only round trip, 2b appeared as 2r and recovered as 2b in both tested orders. Only 12/22 per order matched every byte. The ten other cases had a 63 versus 255 receive mask difference. All 12 RX Also round trips matched the original bytes.
- **4 m needs a capability check.** Only profile 9 reached 4 m by arrow in these starting states. The other banked units displayed it but skipped it. The tested 2K screens had eleven bands. Never count static rows to navigate. On profile 9, 4 m SET changed the stored port and TUNE left the tested value unchanged.

## EEPROM evidence

These addresses describe the virtual EEPROM traces. They are useful for regression tests only. The study used the firmware menu handlers for changes.

| Observed field | Evidence |
|---|---|
| Banked grid | A starts at 0x8100, B at 0x8118. Each SAVE requests 24 bytes, including the last band position. |
| 2K grid | INPUT 1 starts at 0x8100, INPUT 2 at 0x8116. Each SAVE requests 22 bytes. |
| First byte per band | Low nibble is slot 1, high nibble slot 2. In the 160 m test 0x21 encoded 1 and 2. Bypass changed it to 0x29 or 0xA1 respectively. |
| Second byte per band | On 2K the low nibble held slot 3, with 0x03 → 0x0B for bypass. ANT advanced the upper nibble through 0,1 on banked units or 0,1,2 on 2K. Preserve unrelated bits. |
| TUN ANT or RX ANT SAVE | Both grids were rewritten. Total byte requests were 64 on profiles 0,1,2,6,7,8, 62 on 3, 56 on 9 and 52 on 4,5,10. Identical visible values can still result in writes. |
| Port and receive masks | PORT rate changed 0x80DB. RX-only changes involved 0x80E2/E3 by bank or 0x80DA on 2K. RX Also involved 0x80E6/E7. Synthetic starting masks matter. |
| Global preferences | BEEP, START and temperature toggled bits 0x02, 0x04 and 0x08 of 0x0001. Fan changed 0x20 there on banked units and 0x80DC on 2K. Recheck sibling values after changing preferences. |
| LCD and exits | Light and contrast wrote 0x7FFF and 0x8000 immediately. SET EXIT requested 8, 14 or 16 bytes. OFF requested 107–134 bytes from standby. Neither is a read-only exit. |

**CAT.** The study exercised ICOM, KENWOOD, YAESU and NONE from both inputs on every profile. None of the 88 paths requested writes in 0x8100–0x812F or changed the observed antenna pages. Some NONE paths started at NONE. The six profiles presenting the tested CI-V address step wrote 0x80E4 or 0x80E5 before rate selection. The CAT summary covers both inputs. Its appearance in both comparison columns does not demonstrate a change to both inputs. These tests do not establish independence of every radio-specific subsetting or serial behavior.

## Build coverage

| ID | Model | Firmware | Ports | RX page | Paired exact |
|---|---|---|---|---|---|
| 0 | 1.3K-FA | `09_11_21_B_V3.pk2` | 4 or 6 | RTX / Also / Only | 6 / 6 |
| 1 | 1.3K-FA | `15_04_26_A_V3.pk2` | 4 or 6 | RTX / Also / Only | 6 / 6 |
| 2 | 1.5K-FA | `24_01_24_A_V3.pk3` | 4 or 6 | RTX / Also / Only | 6 / 6 |
| 3 | 1.5K-FA | `13_05_21_A.pk3` | 4 or 6 | Yes/No | 6 / 6 |
| 4 | 2K-FA | `13_08_20_D.pk1` | 6 | Yes/No | 6 / 6 |
| 5 | 2K-FA | `08_06_26_A.pk1` | 6 | Yes/No | 6 / 6 |
| 6 | 1.5K-FA Taurus | `08_06_26_A_T.pk4` | 4 or 6 | RTX / Also / Only | 6 / 6 |
| 7 | 1.3K-FA | `08_06_26_A_V3.pk2` | 4 or 6 | RTX / Also / Only | 6 / 6 |
| 8 | 1.5K-FA | `08_06_26_A_V3.pk3` | 4 or 6 | RTX / Also / Only | 6 / 6 |
| 9 | 1.3K-FA | `31_07_18_C_15s.pk2` | 4 | Yes/No | 2 / 2 |
| 10 | 2K-FA | `13_08_20_A.pk1` | 6 | Yes/No | 6 / 6 |


The two June 2026 V3 profiles numbered 7 and 8 have identical SHA-256 digests. The eleven labeled lab profiles represent ten distinct images. The 1K-FA behavioral model is outside this study.

## Method and limits

The stock Menu Lab 1.0.0 EEPROM reload omitted antenna-table initialization. In the two-slot assignment smoke test, zero of eleven stock profiles reloaded a focused 1t. The study adapter invokes the native antenna loader for both tables and sets a synthetic band-count byte at RAM 418 to 12 on profile 3, inferred from related builds. All eleven then reloaded 1t. [Menu Lab 1.0.1](../../tools/menu-lab/CHANGELOG.md) incorporates both fixes. Use that version or later for virtual EEPROM comparisons.

The harness uses synthetic masks, fresh emulated CPUs between page operations, and sparse EEPROM copies. It pins bank A or B for independent comparisons. The paired test unlocks a copy for post-checking INPUT 2 behind COMBINER. LCD comparisons cover decoded text from grid, tunability, receive, CONFIG or bank, temperature, CAT and setup views. They omit some indicators, cursor state and inaccessible settings. Byte equality treats absent cells as zero. The emulator does not emulate a complete cold boot, live radio, relay hardware, external input races or delayed writes.

The study covers targeted interactions, not every possible value, radio model, power state, hardware option, tuning memory or pair of settings. No amplifier was connected.

## Study data

These tables contain the recorded results of dependency study 1.0.0. The study
version is independent of the Menu Lab release number. The recorded key strings
are offline test inputs. Never replay them as macros on equipment.

| Results | What to compare |
| --- | --- |
| [Build manifest](builds.csv) | Profile numbers, image hashes and loader offsets. The two June 2026 V3 filenames with identical hashes still have separate profile IDs. |
| [Controlled changes](matrix.csv) | 1,142 actions. Compare total write requests with net changes from the starting image and from an unchanged SAVE control, where available. |
| [Same-bank](hidden.csv) and [cross-bank](cross.csv) saves | Look for 5 and 6 in the final 160 m row after restoring access. For 2K, the cross-bank table checks INPUT 2 after an INPUT 1 or shared operation. |
| [Mode and RX transitions](edges.csv) and [additional controls](extra.csv) | CA enables six ports before assignment. AC tries assignment first. AR and RA probe masked bypass. RR cycles RX Also. The two INPUT 2 rows per mode on 2K repeat a shared-mode probe. |
| [Slot flags and focus](flags.csv) and [permutations](swap.csv) | Local bypass, active selection, cursor movement and full-grid swaps. |
| [Fixed cursor](order.csv), [verified cursor](guardorder.csv) and [RX Only](strictorder.csv) | Compare identical order strings across the first two runs. The third uses the six profiles with three-state RX options. |
| [Seeded assignments](stress.csv) and [paired grids](paired.csv) | The 132 seeded rows represent 66 cases run in two orders. The paired test changes both grids. Check both the visible result and the byte differences. |

**Reading a row.** Side 0/1 means bank A/B on banked profiles and INPUT 1/2
for 2K grids. Shared settings can affect both. In the action matrix the CAT
action name identifies the requested input. Keep the ID column as text so
that IDs such as `0.1` and `0.10` remain distinct. The `pages` and `otherPages`
columns refer to changed LCD summaries. A title change alone can indicate
an access restriction.

In the save probes, `slot:0:` means an unchanged ANTENNA SAVE, `tun` and
`rx` are policy saves, `raw:s<s` is SET EXIT and `raw:x` is OFF. Slot offsets
in actions start at zero and are relative to the initial cursor. A `match`
checks the stated condition or screen. A false value is expected in deliberately
blocked tests. A `diff` maps hexadecimal addresses to decimal
`[reference, observed]` byte pairs. An empty object means equal modeled bytes.
An empty field means the comparison does not apply.

For example, filter [cross.csv](cross.csv) to build 7, side 0 and REMOTE ANT
SWITCH. Compare `slot:0:` with `tun` and `rx` in the other bank. All three
start with the same hidden pair. Only the assignment save preserves it among
those three operations.
