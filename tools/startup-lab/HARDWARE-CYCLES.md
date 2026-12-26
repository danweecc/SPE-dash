# Hardware series and application compatibility

[EEPROM migration, OFF saves and recovery across 29 builds](MIGRATION-29.md) · [Per-pair results](migration-summary.csv)

[Interactive matrix](hardware-view.html) · [Cold starts](hardware-matrix.csv) · [Cycles and snapshot hashes](hardware-cycles.csv) · [Independent repeats](hardware-confirm.csv) · [Downgrade background](DOWNGRADE.md)

**Offline application tests only.** Open the HTML file locally and choose a model and series. The labels describe virtual hardware identities. The tests do not establish real loader admission, safe operation, protection calibration, update recovery or support for a physical board. No vendor package was modified. Re-upgrade means starting the newer application in the simulator with the retained EEPROM, even if the prior application rejected it.

## Direct cold starts

The table groups all 29 package names by the earliest and latest identity formats tested. For standard models, each triple is First / Second / Third Series. The same three series are used for 2K. PK4 uses two fixtures. A dash means no second format applies.

* **S** reached Standby and the sampled series matched either an explicit SYSTEM INFO series or the mapped series byte.
* **B** reached Standby without that confirmation. It may simply ignore the identity.
* **W** displayed Wrong Firmware.

| Model and releases, dates as on files | Early or sole format | Later format |
|---|---|---|
| 1.3K 14_10_15 A | B B B | B B B |
| 1.3K 31_07_18 C | B W W | W W W |
| 1.3K 30_09_20 D, 02_12_20 C, 09_03_21 A | B S W | W W W |
| 1.3K 09_11_21 B and C | S S S | W W W |
| 1.3K 21_09_22 A, 19_09_23 A, 26_07_24 A, 22_10_24 A, 15_04_26 A, 08_06_26 A | S S S | S S S |
| 1.5K 29_07_19 A, 13_05_21 A, 01_07_21 A | B S W | W W W |
| 1.5K 28_09_21 A and 18_10_21 B | S S S | W W W |
| 1.5K 24_01_24 A and 08_06_26 A | S S S | S S S |
| 2K 17_05_11 A, 16_03_16 A, 11_10_17 C, 13_08_20 A and D | B B B | — |
| 2K 08_06_26 A | S S S | — |
| 1.5K Taurus 02_05_24 A | S W | — |
| 1.5K Taurus 08_06_26 A | S S | — |
| 1K Taurus 08_06_26 A | B, single fixture | — |

There were 101 Standby and 42 Wrong Firmware results in 143 tests. The June 2026 PK2 and PK3 share a digest but use different model fixtures. The 1.3K March 2021 A file identifies itself as B on the LCD. The June 2K application reads a separate EEPROM field at CPU1 code offset 9344 and selects one of three internal states. Only the third showed an explicit series in the captured LCD. Earlier 2K builds did not confirm those series. PK5 returns internal code 2 but only one supported fixture is established. The original non-Taurus 1K is outside this study.

## Every within-model pair

Each path starts on the earlier application, then runs newer, earlier again and newer again. The baseline uses the earlier application's generation of the series fixture, with all other EEPROM bytes erased. All 256 KiB carry forward at each step, including after Wrong Firmware. Both virtual PIC32 contexts restart from the selected package. Same-day letters are ordered alphabetically for the experiment. No order of hardware revisions is implied.

| Model | Series | Pairs | Both first boots reached Standby | All four reached Standby | Downgrade rejected after two successful boots |
|---|---|---:|---:|---:|---:|
| 1.3K | I | 78 | 78 | 42 | 36 |
| 1.3K | II | 78 | 66 | 36 | 30 |
| 1.3K | III | 78 | 36 | 24 | 12 |
| 1.5K | I | 21 | 21 | 11 | 10 |
| 1.5K | II | 21 | 21 | 11 | 10 |
| 1.5K | III | 21 | 6 | 2 | 4 |
| 2K | I, II, III | 45 | 45 | 45 | 0 |
| 1.5K Taurus | I | 1 | 1 | 1 | 0 |
| 1.5K Taurus | II | 1 | 0 | 0 | 0 |
| **Total** | | **344** | **274** | **172** | **102** |

All 102 downgrade rejections were followed by Standby on the newer application. All involved a changed identity on upgrade. In 92 cases that was the only net change. The other ten also changed two more bytes, in transitions from July 2018 PK2 or July 2019 PK3. The initialized controls identify the additional offsets in the confirmation CSV. Conversely 18 cycles from the 2015 PK2 reached Standby despite a migrated identity. This is weak evidence because the old application did not confirm a series.

The other 70 combinations are excluded from the downgrade denominator. In 56 only the newer build reached Standby, in nine neither did, and in five only the older 2015 PK2 did. Among 83 same-build restart controls, 74 consistently reached Standby and nine consistently rejected the fixture. The single PK5 release supports only a restart control.

Across all 427 paths, both newer snapshots matched byte for byte, with matching main LCD text, startup outcome and sampled series. Zero net difference does not mean zero writes. For example, 46 of the 102 rejected downgrades recorded four writes each. This experiment cannot establish retention of every setting, ATU memory or factory value on an initialized amplifier.

## Verification and reproduction

The main runner executes each distinct combination of package ID and complete incoming EEPROM once and reuses its result for identical cold starts. It performed 418 distinct paired starts. It checks SPI activity and both interrupt counters. LCD sampling starts at 2.1 simulated seconds with a second observation at 9.5 seconds if needed. SYSTEM INFO is collected after freezing the outgoing EEPROM. The CSV hashes and net counts refer to startup only. The writes column counts recorded operations including stores of unchanged values.

The independent runner performed 24 uncached cycles (96 more starts) with populated antenna assignments and selected synthetic calibration fields. All matched the four outcomes from the main table and retained the tested fields. These include 11 all-Standby paths, nine downgrade rejections and four initially incompatible fixtures. No retained state was manually repaired. No RF was applied.

From the lab directory use the native backend and the same five private input arguments as the [detector study](DETECTOR-29.md). The output directory must already exist. Run the viewer generator and tests against the CSVs in this directory.

~~~powershell
$env:SPE_FAST = "native"
$packages = @($menuLab, $pk5, $early2016, $early2017, $may)
python hardware_cycles.py @packages .
python hardware_confirm.py @packages .
python hardware_view.py
python -m unittest test_hardware_cycles
~~~
