# Startup faults, keys and recovery limits

[REMOTE ON during SPI2 loss and recovery across 25 builds](SPI-LOSS.md)

[By model](UNDOCUMENTED.md#find-your-amplifier) · [Standby star](UNDOCUMENTED.md#what-the-star-means) · [Normal power-up keys](POWER-UP-KEYS.md) · [150 starts](fault-starts.csv) · [50 reconnects](fault-reconnect.csv) · [71 confirmation runs](fault-confirm.csv) · [4,538 isolated key tests](fault-keys.csv)

> [!CAUTION]
> **No fault-only recovery menu was found.** A working LCD or remote reply can coexist with missing calibration, an unavailable peer or an incompatible identity. Factory reset still erased tuning data on a Wrong Firmware screen. Do not try these experiments on equipment.

## Findings by model

These experiments start the two applications in software. The original bootloader, board-level watchdog and physical power ramp are outside this test. A simulated stop does not tell us whether a real unit would reset, hang or take another exception path. The 1K-FA behavioral profile cannot answer these questions.

| Model | Packages | Identity byte FE | EEPROM not acknowledging requests |
|---|---:|---|---|
| 1.3K-FA | 13 | 12 Wrong Firmware. October 2015 opened SET. | October 2015 and July 2018 displayed a power meter. September 2020 waited. December 2020 and March 2021 displayed Wrong Firmware. The remaining eight trapped. |
| Standard 1.5K-FA | 7 | All seven Wrong Firmware | July 2019 and the four V3 builds trapped. May 2021 waited. July 2021 showed Wrong Firmware and ANTENNA NOT AVAILABLE. |
| 1.5K-FA Taurus | 1 | Wrong Firmware | Arithmetic trap. The standard identity fixture also produced Wrong Firmware. |
| 2K-FA | 4 | All four opened SET | All four reached a power meter. DISPLAY + C+ led to the warning on three and directly to an editor on May 2011. |

### Identity mismatch

Two separate fixtures used FE at 009C or the decimal identity 61 on standard packages and 41 on Taurus. These test values need not identify real board series on every model. Both experiments gave the same split. All 25 returned a valid 371-byte virtual USB LCD reply. On the 20 that displayed Wrong Firmware, SET reached the event handler and did not open the setup menu. An accepted key event does not imply its requested function is available.

| June standard 1.3K and 1.5K | June Taurus |
|---|---|
| ![Standard wrong firmware LCD](hidden-lcd/13K-identity.png) | ![Taurus wrong firmware LCD](hidden-lcd/Taurus-identity.png) |

In separate paired starts with FE, **ANT still wrote 22 bytes on 19 builds and 24 on July 2018**. INPUT + OFF wrote FF to 65,618–65,623 locations including 10000–1FFFF. The invalid identity survived every reset. All 20 subsequently displayed Wrong Firmware again on a new pair of virtual CPUs. These write sets can differ from those of the correctly identified model. The key experiment establishes a destructive operation, with no recovery benefit in these cases.

### Calibration, marker and peer link

* **Invalid calibration.** We supplied deliberately rejected P0 and RF values, an invalid offset, gains and timer trim where those fields exist. Initialization flags 80DF and 80E0 were cleared in this fixture to separate fallback from intentional initialization. All 25 reached SET and returned valid LCD packets. See [per-field fallback and overwrite behaviour](CALIBRATION.md) and [startup writes](fault-starts.csv). Passing startup does not validate the stored calibration.
* **Persistent marker.** A different experiment with 92 cold starts shows how ordinary acceptance and unusual stored values can yield the same [standby asterisk](UNDOCUMENTED.md#what-the-star-means).
* **Disconnected SPI2.** Both CPUs ran, with delivery disabled in both directions. SET and a virtual USB LCD request worked on all 25. After reconnection, bidirectional exchanges resumed within the observation window. Separate held-OFF runs while disconnected made 93–134 EEPROM stores on all builds. With a working link and the default remote-held simulation, OFF had been refused. These are simulated state differences. We did not establish that a real amplifier would safely shut down or transmit.

### Missing EEPROM

The model makes I2C2 transfers complete with the acknowledgement-status bit high, suppresses writes and supplies FF on data-register reads. This represents a device that does not acknowledge. It differs from an acknowledging erased EEPROM, a stuck bus or a damaged file. A counter of rejected transmit bytes includes individual bytes, not just whole transactions.

| Observation | Packages | Effect of restoring communications |
|---|---:|---|
| Arithmetic exception before ordinary key dispatch | 14 | Also stopped with no key held and the device restored at tick 100. In the 2,250-tick experiment execution stopped before reconnection. |
| Kept issuing requests before key scanning | 2 | September 2020 1.3K and May 2021 1.5K continued when the device returned, at both 100 and 2,250 ticks. A fresh SET opened setup. |
| Wrong Firmware | 3 | The three builds remained in that state during the reconnect tests. |
| Power-meter page rather than normal standby | 6 | Restoring the device did not return the tested applications to normal standby during observation. No actual PA state is implied. |

In the June standard CPU1 trace, the caller at +5A94 passes a scale computed by dividing by 40. The helper at +1B1AC executes DIVU and a zero-divisor check at +1B1C4. Both operands to TEQ were zero at the emulator stop. The [reconnect table](fault-reconnect.csv) records equivalent locations and the final LCD including partial drawings. We did not skip the trap. The no-key controls and held SET runs both stopped before dispatch on those builds. We found no evidence of a conventional panel key handler running beforehand.

The six meter-page cases merit particular caution. On separate starts DISPLAY + C+ opened the following screens. No editor adjustment or acceptance was made. A rejected write cannot change the disconnected EEPROM in this model.

| July 2018 1.3K | May 2011 2K | June 2026 2K |
|---|---|---|
| ![Direct power editor](hidden-lcd/09-no-ee.png) | ![Legacy editor](hidden-lcd/24-no-ee.png) | ![Later warning](hidden-lcd/05-no-ee.png) |

### What was tested

* [Paired starts](fault_boot.py) use the same identity fixtures as the [normal study](POWER-UP-KEYS.md), except for deliberate overrides. SET was held for the first 180 ticks. A virtual USB LCD request was issued at 1,950. A blank reply field means execution stopped before the request. SPI and EEPROM transport were restored at 2,250 when execution permitted. The [reconnect cases](fault_nack.py) independently start without keys, restore the device at a selected tick and test SET later.
* [Isolated replay](fault_keys.py) uses CPU1 RAM and virtual EEPROM saved at the first delivered key. It submits each distinct nonzero key from the [scanner table](boot-masks.csv) to the ordinary dispatcher with Menu Lab transport substitutions. RAM changes are relative to an unused reference event and exclude the key byte. Addresses are requested writes, not evidence of completed physical writes. This test covers one event per snapshot without auto-repeat, ongoing peer traffic or a live bus failure. No snapshot is available if the key never reaches dispatch. [Paired confirmations](fault_confirm.py) exercise the significant paths with faults still active.
* Application offsets are relative to 9D000000. The paired results log virtual writes including equal-value writes. A field such as 80A1=FF>FF means a store of the existing value. Times are virtual ticks. None of the experiments installed firmware on hardware.

Run from Startup Lab with its dependencies and your own matching Menu Lab firmware. Use fresh directories. The captures include local RAM and EEPROM snapshots for offline replay. Keep them private.

```text
python fault_boot.py ../menu-lab starts clean id cross spi cal absent
python fault_nack.py ../menu-lab reconnect
python fault_confirm.py ../menu-lab confirm
python fault_keys.py ../menu-lab starts
python fault_report.py starts reconnect confirm
python fault_star.py ../menu-lab stars
```
