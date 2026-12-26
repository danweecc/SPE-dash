# Known SPE firmware packages

This inventory covers 31 application packages in the research collection, grouped by model and sorted by release date. SPE may have issued other versions. The [CSV](firmware-index-31.csv) includes full SHA-256 checksums and provenance. The [firmware changelog](../menu-lab/FIRMWARE.md) describes observed differences.

**How to interpret menu support**

The [built-in index](../../core/menu-libs/index.json) contains 25 exact menu libraries. The [downloadable list](../../core/menu-libs/cleared.json) records tested matches to other libraries. A missing entry there says nothing about built-in support. SPE-dash can also infer a match between identical neighbouring libraries. The table describes SPE-dash 0.5.16 and the current reference list. Menu matches do not establish that a package can be installed on a particular amplifier.

## 1.3K-FA

| Date | Package | Lab ID | SPE-dash settings |
|---|---|---:|---|
| 2015-10-14 | `14_10_15_A_15s.pk2` | 11 | Built in · 14_10_15_A |
| 2018-07-31 | `31_07_18_C_15s.pk2` | 9 | Built in · 31_07_18_C_15s |
| 2020-09-30 | `30_09_20_D.pk2` | 12 | Built in · 30_09_20_D |
| 2020-12-02 | `02_12_20_C.pk2` | 13 | Built in · 02_12_20_C |
| 2021-03-09 | `09_03_21_A.pk2` | 14 | Built in · 09_03_21_B |
| 2021-11-09 | `09_11_21_B_V3.pk2` | 0 | Built in · 09_11_21_B_V3 |
| 2021-11-09 | `09_11_21_C_V3.pk2` | 15 | Built in · 09_11_21_C_V3 |
| 2022-09-21 | `21_09_22_A_V3.pk2` | 16 | Built in · 21_09_22_A_V3 |
| 2023-09-19 | `19_09_23_A_V3.pk2` | 17 | Built in · 19_09_23_A_V3 |
| 2024-07-26 | `26_07_24_A_V3.pk2` | 18 | Built in · 26_07_24_A_V3 |
| 2024-10-22 | `22_10_24_A_V3.pk2` | 19 | Built in · 22_10_24_A_V3 |
| 2026-04-15 | `15_04_26_A_V3.pk2` | 1 | Built in · 15_04_26_A_V3 |
| 2026-06-08 | `08_06_26_A_V3.pk2` | 7 | Built in · 08_06_26_A_V3 |

## 1.5K-FA

[Detailed 2019–2021 comparison, including the two April builds](PK3-31.md)

| Date | Package | Lab ID | SPE-dash settings |
|---|---|---:|---|
| 2019-07-29 | `29_07_19_A.pk3` | 20 | Built in · 29_07_19_A |
| 2020-04-17 | `17_04_20_E.pk3` | 29 | Survey passed · 29_07_19_A |
| 2021-04-09 | `09_04_21_B.pk3` | 30 | Survey passed · 13_05_21_A |
| 2021-05-13 | `13_05_21_A.pk3` | 3 | Built in · 13_05_21_A |
| 2021-07-01 | `01_07_21_A.pk3` | 21 | Built in · 01_07_21_A |
| 2021-09-28 | `28_09_21_A_V3.pk3` | 22 | Built in · 28_09_21_A_V3 |
| 2021-10-18 | `18_10_21_B_V3.pk3` | 23 | Built in · 18_10_21_B_V3 |
| 2024-01-24 | `24_01_24_A_V3.pk3` | 2 | Built in · 24_01_24_A_V3 |
| 2026-06-08 | `08_06_26_A_V3.pk3` | 8 | Built in · 08_06_26_A_V3 |

## 1.5K-FA Taurus

| Date | Package | Lab ID | SPE-dash settings |
|---|---|---:|---|
| 2024-05-02 | `02_05_24_A_T.pk4` | 28 | No match in the live survey |
| 2026-06-08 | `08_06_26_A_T.pk4` | 6 | Built in · 08_06_26_A_T |

## 1K Taurus

| Date | Package | Lab ID | SPE-dash settings |
|---|---|---:|---|
| 2026-06-08 | `08_06_26_A_T.pk5` | 25 | No settings library |

## 2K-FA

| Date | Package | Lab ID | SPE-dash settings |
|---|---|---:|---|
| 2011-05-17 | `17_05_11_A.pk1` | 24 | Built in · 17_05_11_A |
| 2016-03-16 | `16_03_16_A_3s.pk1` | 26 | Partial · 13_08_20_D |
| 2017-10-11 | `11_10_17_C_3s.pk1` | 27 | Partial · 13_08_20_D |
| 2020-08-13 | `13_08_20_A.pk1` | 10 | Built in · 13_08_20_A |
| 2020-08-13 | `13_08_20_D.pk1` | 4 | Built in · 13_08_20_D |
| 2026-06-08 | `08_06_26_A.pk1` | 5 | Built in · 08_06_26_A |

## Exceptions and service files

- The March 2021 PK2 filename ends in A but the application reports B. Display suffixes can vary with hardware identity.
- The 2016 and 2017 2K-FA menu surveys differed on OTHER SETTINGS. That also blocked verification of the dependent antenna pages. Neither version is cleared for unrestricted use.
- The 2024 PK4 and 2026 PK5 reached the dashboard, which could not select a settings library in these tests. The original non-Taurus 1K-FA has no firmware image in this collection.
- The separate 1.5K-FA service file `recovery_nm.pk3` identifies itself as `06_08_18_A/primer`. It is a single-processor EEPROM recovery utility and is excluded from the 31 application packages.
