# Hidden LCD capture index

[Return to the illustrated guide](../UNDOCUMENTED.md)

Startup Lab renders the paired applications’ LCD character and attribute memory. Times are simulator ticks since startup. Rows marked Menu Lab use its checked LCD response and the same font and reverse-video rendering. The emulator used disposable settings. Model-specific fixtures included identity 46 for June standard 1.5K, 25 for May 2021 1.5K and 61 for Taurus. The signed trim examples started at +003. The marked-board examples used a seeded service byte. Empty slots and readouts are test data.

| Capture | Firmware package | Tick or source |
|---|---|---|
| [Wrong Firmware, standard](13K-identity.png) | `08_06_26_A_V3.pk2` and identical pk3 capture | 1950 |
| [Wrong Firmware, Taurus](Taurus-identity.png) | `08_06_26_A_T.pk4` | 1950 |
| [Missing EEPROM, 1.3K](09-no-ee.png) | `31_07_18_C_15s.pk2` | 2200 |
| [Missing EEPROM, 2K](05-no-ee.png) | `08_06_26_A.pk1` | 2200 |
| [Missing EEPROM, older 2K](24-no-ee.png) | `17_05_11_A.pk1` | 2200 |
| [1.3K startup detector](07-gate.png) | `08_06_26_A_V3.pk2` | 2400 |
| [2K startup power setup](05-gate.png) | `08_06_26_A.pk1` | 2400 |
| [2011 2K standby meter](24-gate.png) | `17_05_11_A.pk1` | 2400 |
| [1.3K display settings](07-idle-lcd.png) | `08_06_26_A_V3.pk2` | 5550 |
| [1.3K storing defaults](07-action-lcd.png) | `08_06_26_A_V3.pk2` | 6450 |
| [2K unchanged editor](05-action-lcd.png) | `08_06_26_A.pk1` | 6450 |
| [1.3K V3 · Marked standby](07-star.png) | `08_06_26_A_V3.pk2` | 1950.0 |
| [2K · Marked standby](05-star.png) | `08_06_26_A.pk1` | 1950.0 |
| [1.3K V3 · Warning in the title](07-marked-info.png) | `08_06_26_A_V3.pk2` | 9350.0 |
| [2K · Warning below the model](05-marked-info.png) | `08_06_26_A.pk1` | 9350.0 |
| [1.3K · July 2018](09-marked-info.png) | `31_07_18_C_15s.pk2` | 9350.0 |
| [1.3K V3 · November 2021 C](15-marked-info.png) | `09_11_21_C_V3.pk2` | 9350.0 |
| [1.5K V3 · June 2026](08b-star.png) | `08_06_26_A_V3.pk3` | 1950.0 |
| [Taurus · June 2026](06-star.png) | `08_06_26_A_T.pk4` | 1950.0 |
| [1.5K V3 · SYSTEM INFO page](08b-marked-info.png) | `08_06_26_A_V3.pk3` | 9350.0 |
| [Taurus · SYSTEM INFO page](06-marked-info.png) | `08_06_26_A_T.pk4` | 9350.0 |
| [1.3K V3 · Input power](07-power.png) | `08_06_26_A_V3.pk2` | 3850.0 |
| [2K · Input power](05-power.png) | `08_06_26_A.pk1` | 3850.0 |
| [1.3K V3 · Current](07-current.png) | `08_06_26_A_V3.pk2` | 4400.0 |
| [2K · Current](05-current.png) | `08_06_26_A.pk1` | 4400.0 |
| [1.3K V3 · Voltage](07-volts.png) | `08_06_26_A_V3.pk2` | 7400.0 |
| [2K · Voltage](05-volts.png) | `08_06_26_A.pk1` | 7400.0 |
| [1.5K V3 · Input power](08b-power.png) | `08_06_26_A_V3.pk3` | 3850.0 |
| [Taurus · Input power](06-power.png) | `08_06_26_A_T.pk4` | 3850.0 |
| [1.5K V3 · Current](08b-current.png) | `08_06_26_A_V3.pk3` | 4400.0 |
| [Taurus · Current](06-current.png) | `08_06_26_A_T.pk4` | 4400.0 |
| [1.5K V3 · Voltage](08b-volts.png) | `08_06_26_A_V3.pk3` | 7400.0 |
| [Taurus · Voltage](06-volts.png) | `08_06_26_A_T.pk4` | 7400.0 |
| [1.3K · October 2015](11-power.png) | `14_10_15_A_15s.pk2` | 3850.0 |
| [2K · May 2011](24-power.png) | `17_05_11_A.pk1` | 3850.0 |
| [2015 · Voltage editor](11-volts.png) | `14_10_15_A_15s.pk2` | 7400.0 |
| [2011 · No voltage editor](24-volts.png) | `17_05_11_A.pk1` | 7400.0 |
| [1.5K · May 2021](03b-power.png) | `13_05_21_A.pk3` | 3850.0 |
| [1.3K V3 · November 2021 C](15-power.png) | `09_11_21_C_V3.pk2` | 3850.0 |
| [YES selected · Warning still on screen](07-yes.png) | `08_06_26_A_V3.pk2` | 5050.0 |
| [SAVE highlighted · Next SET commits](07-save.png) | `08_06_26_A_V3.pk2` | 5650.0 |
| [1.3K V3 · Input detector](07-xctr.png) | `08_06_26_A_V3.pk2` | 3790.0 |
| [Taurus · Input detector](06-xctr.png) | `08_06_26_A_T.pk4` | 3790.0 |
| [2K · Direct editor after standby shortcut](05-direct.png) | `08_06_26_A.pk1` | 3990.0 |
| [2K · MEASUREMENTS REPORT after shortcut](05-report.png) | `08_06_26_A.pk1` | 5270.0 |
| [1.3K V3 · Before the shortcut](07-manual.png) | `08_06_26_A_V3.pk2` | 3930.0 |
| [1.3K V3 · Timer trim visible](07-trim.png) | `08_06_26_A_V3.pk2` | 5280.0 |
| [2K · May 2011](24-trim.png) | `17_05_11_A.pk1` | 4920.0 |
| [2K · June 2026](05-trim.png) | `08_06_26_A.pk1` | 5280.0 |
| [1.5K V3 · June 2026](08b-trim.png) | `08_06_26_A_V3.pk3` | 5280.0 |
| [Taurus · June 2026](06-trim.png) | `08_06_26_A_T.pk4` | 5280.0 |
| [1.3K V3 · Before coarse step](07-lc.png) | `08_06_26_A_V3.pk2` | 3930.0 |
| [1.3K V3 · After coarse step](07-coarse.png) | `08_06_26_A_V3.pk2` | 4350.0 |
| [1.3K V3 · Ordinary log](07-log.png) | `08_06_26_A_V3.pk2` | 6155.0 |
| [1.3K V3 · CAT counter](07-carrier.png) | `08_06_26_A_V3.pk2` | 8255.0 |
| [1.3K · September 2020 D](12-switch.png) | `30_09_20_D.pk2` | 6430.0 |
| [1.3K V3 · June 2026](07-switch.png) | `08_06_26_A_V3.pk2` | 6855.0 |
| [1.3K V3 · Forced empty slots](07-forced.png) | `08_06_26_A_V3.pk2` | 10355.0 |
| [2K · Forced empty slots](05-forced.png) | `08_06_26_A.pk1` | 9930.0 |
| [1.3K · September 2020 · AFTER format](12-packet.png) | `30_09_20_D.pk2` | Menu Lab |
| [1.3K V3 · June 2026 · Time ranges](07-packet.png) | `08_06_26_A_V3.pk2` | Menu Lab |
| [2K · June 2026 · AFTER format](05-packet.png) | `08_06_26_A.pk1` | Menu Lab |
| [1.3K V3 · SYSTEM INFO after sound shortcut](07-sound.png) | `08_06_26_A_V3.pk2` | 7490.0 |
| [1.3K V3 · Hidden log maintenance](07-maintenance.png) | `08_06_26_A_V3.pk2` | 7180.0 |
| [1.3K V3 · Later in the same operation](07-maintenance-end.png) | `08_06_26_A_V3.pk2` | 9180.0 |
| [June 2026 · OFF + INPUT](07-reset.png) | `08_06_26_A_V3.pk2` | 3400.0 |
| [July 2018 · OFF + C−](09-alternate.png) | `31_07_18_C_15s.pk2` | 3400.0 |
| [1.3K V3 · CONFIG](07-time.png) | `08_06_26_A_V3.pk2` | 2850.0 |
| [July 2018 1.3K · BANK](09-time.png) | `31_07_18_C_15s.pk2` | 6450.0 |
| [June 2026 2K · FAN NOISE](05-time.png) | `08_06_26_A.pk1` | 6810.0 |
| [July 2018 1.3K · Voltage page](09-inhibit.png) | `31_07_18_C_15s.pk2` | 4500.0 |
| [After DISPLAY + INPUT in standby](07-lcd.png) | `08_06_26_A_V3.pk2` | 3320.0 |
| [Ordinary history clear on an empty log](07-ordinary.png) | `08_06_26_A_V3.pk2` | 6930.0 |
| [Technical drive alarm](05-paired-long.png) | `08_06_26_A.pk1` | 12600.0 |
| [Ordinary drive alarm](07-paired-log.png) | `08_06_26_A_V3.pk2` | 10625.0 |
| [Technical drive alarm](07-paired-long.png) | `08_06_26_A_V3.pk2` | 13025.0 |
| [Technical drive alarm](12-paired-long.png) | `30_09_20_D.pk2` | 11400.0 |
