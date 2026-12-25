# Which ATU memory does SAVE overwrite?

**The selected tuning slot determines the write.** A frequency near a boundary can refer to two different stored matches, even on the same amplifier, antenna and bank. The RF frequency counter can retain the previous slot after crossing the nominal boundary. This dependence on the previous state is **hysteresis**.

Both an accepted manual TUNE/SAVE and a successful automatic tune replace the same three-byte record for the selected slot. The last successful save wins. The L and C keys change the working match. DISPLAY requests reload on the manual page. An ordinary automatic failure requests reload too. See [manual SAVE and bypass](../Manual-and-bypass.md) and [automatic completion and aborts](../ATU-report.md) for the conditions. The following tests isolate **where** a write goes once accepted.

## One frequency, two possible writes

All 25 [Menu Lab profiles](profiles.csv) gave these results in the ANT1, bank A or 2K input 1 fixture. The counter started without a selected row, acquired the starting frequency, then received the target repeatedly without a break. Each row shows the destination for **either** save method.

| Target MHz | How the selector got there | Slot | EEPROM bytes |
|---|---|---:|---|
| 28.102 | CAT or first counter acquisition | 99 | 0x10529–0x1052B |
| 28.102 | Counter from 28.080 | 98 | 0x10526–0x10528 |
| 28.098 | CAT or first counter acquisition | 98 | 0x10526–0x10528 |
| 28.098 | Counter from 28.140 | 99 | 0x10529–0x1052B |

Suppose an automatic tune saved slot 98 at 28.080. If the counter still holds 98 at 28.102, saving a manual adjustment there replaces the match you recall at 28.080. Slot 99 stays untouched. With a fresh CAT selection at 28.102, the same edit replaces 99 instead. Reverse the order of manual and automatic saves and the same rule applies.

**For operators and backup tools** record the firmware, antenna and bank/input with the selected slot whenever it is observable. When only the dial frequency is available, flag ambiguous destinations. To verify a change, compare both candidate records before and after. Deduplicate by storage address. Two frequencies or table rows can share storage. Never assume a fixed margin, infer an actual write from a button press or rely on a fixed delay. Examples are simulated measurements, including frequencies outside amateur bands.

## How the hold works

On June 2026 1.3K V3 the table has two inclusive intervals per row. The nominal interval picks a row on fresh lookup. The hold interval belongs to the **current** row and can delay a change when the counter has established that row.

| Row | Slot | Nominal kHz | Counter hold kHz |
|---:|---:|---:|---:|
| 118 | 98 | 27950–28099 | 27935–28114 |
| 119 | 99 | 28100–28199 | 28085–28214 |

- **Going up**, 28114 still holds 98. The first integer outside is 28115. We used 28116 for the even-kHz counter example.
- **Going down**, 28085 still holds 99. At 28084 it can change to 98.
- **Overlap** spans 28085 through 28114. The previous selection matters throughout those 30 integer kHz values. Waiting longer inside the hold interval did not remove the ambiguity in the replay.
- **Persistence outside the interval** is a separate effect. From 28080, 19 consecutive counter calls at 28116 left 98 selected. Call 20 selected 99 on all 25 profiles. These are routine calls, not milliseconds.
- **Source matters.** CAT selecting 98, followed by the counter reporting the same 28080, did not establish the same hold as the counter itself changing to 98. The next stable 28102 selected 99. The reverse case worked the same way. After a counter-held selection, repeated CAT calls at the competing target changed rows on call seven on 24 profiles and call one on the 2011 2K. No counter calls intervened.
- **Active tune** kept the old row even when we moved between 28080 and 28140, outside the hold interval, with 25 counter and 12 CAT calls. We cleared the flag before replaying the commit. This tests the active phase only. Selection can still change before that phase. The manual page alone does not establish that flag in these tests.

These are uninterrupted selector sequences. A fresh lookup, loss of valid RF, re-keying, band changes or interleaved CAT reports can change the history. The tests do not establish that a particular hold survives a break in transmission.

## Why a fixed hysteresis allowance fails

| Profiles | Slot 73 nominal kHz | Hold kHz | From 14020 down to 13960 | From 14020 up via 14050 to 14060 |
|---|---:|---:|---:|---:|
| 21 remaining profiles | 13991–14049 | **13885**–14059 | 73 | 74 |
| 13_08_20_D.pk1, 08_06_26_A.pk1, 14_10_15_A_15s.pk2 | 14000–14049 | 13990–14059 | 72 | 74 |
| 17_05_11_A.pk1 | 14000–14050 | 13990–14060 | 72 | 73 |

All 25 held 73 at 14050 and reached 74 by 14062 on the upward path. In June V3, 73 starts holding **106 kHz below** its nominal lower limit, covering all of slot 72 (13950–13990). The 13885 value comes from the image. We have no evidence about design intent.

Other irregularities matter too. Profiles 9, 10 and 20 have a 7039–7083 nominal row with a 7046–7087 hold interval. A hold interval can omit part of its own nominal range. The 2011 2K has shared nominal endpoints. Use the recorded lookup results at ties. Leaving a hold interval permits another lookup, which can return the same row.

## Cross-check against AmpSuite

We independently extracted the coarse band identifiers and the finer ATU records and ran both lookups. The June layouts agree with [M9XDT AmpSuite's verification notes](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/blob/4ffd5aed58bbb4617c846d004a83dccf1e808797/docs/VERIFICATION.md#june-2026-package-details). Offsets are relative to their respective program images. Program images here are separate from the user's A/B antenna banks.

| June 2026 package | Coarse table | ATU table | Bytes per row | Rows | First 10 m slot / filter tag |
|---|---:|---:|---:|---:|---:|
| PK1 | 0x5908 | 0x18764 | 18 | 154 | 98 / 1 |
| PK2 and PK3 V3 | 0x635C | 0x1E108 | 28 | 155 | 98 / 8 |
| PK4 | 0x636C | 0x1E950 | 28 | 155 | 98 / 8 |
| PK5 reference | 0x636C | 0x1E7DC | 28 | 172 | 118 / 8 |

A coarse identifier alone cannot specify a tuning memory. Filter tags are stored numbers, with no physical relay test here. The older 2011 PK1 has 134 rows of 12 bytes. Never select a layout by extension alone. The June V3 PK2 and PK3 files share a digest, so 25 profiles represent 24 distinct images.

## PK5 reference

The [distributor's model list](https://expertamps.com/products/SPE-LAN-Box-Download-Info-c204641758) identifies 08_06_26_A_T.pk5 as **1K Taurus**. It is separate from the original 1K-FA and is included as ID 25 only in this study. Its digest matches the catalogue. We did not add an emulator profile or test hardware compatibility.

The same directional test used slots **135 and 136** at 0x10595 and 0x10598. Slot 135 spans 27998–28099 and holds 27985–28114. Slot 136 spans 28100–28199 and holds 28085–28214. The timing in calls matched the newer profiles. The table includes 35 rows for 10 m and 18 for 6 m. Raw rows 134 and 135 overlap at 27998–27999. Lookup at 27999 returned 135. Rows 118–129 have reversed hold limits. We preserved these values.

Table presence does not establish operational availability. CAT left the unselected sentinel at the midpoints of rows 117–134 and 171 in this fixture. Of 570 separate PK5 edge tests, one diverged from the interval prediction. From row 116 at a target of 25015 kHz the raw lookup returned 117 but the selector stayed on 116. We retained the discrepancy in the data. Additional selection conditions apply.

## Reproduce and inspect

- [Profiles](profiles.csv) gives filenames, SHA-256 and offsets. Code uses 0x9D000000 as base and RAM uses 0xA0000000. IDs 0–24 follow the [study matrix](../matrix.csv).
- [ATU ranges](ranges.csv) contains 3,851 rows plus 172 PK5 rows. Row is a zero-based table index. Slot identifies storage. Low and high are nominal kHz. The endpoint columns record the firmware's actual lookup. CAT_mid_row is the result at the integer midpoint. 65535 means no row selected. Blank addresses indicate no matching ordinary midpoint save tested. Band 11 is diagnostic here.
- [Counter edges](edges.csv) tests both hold endpoints and one integer kHz beyond each where the raw target stayed in the same band. Each trial restores the state after counter acquisition at the origin midpoint and feeds 25 identical measurements. All 14,182 main-profile trials matched the hold-or-lookup prediction. **7,088 differed from fresh lookup.** These deliberately selected boundary tests do not estimate how often this happens on air. Odd kHz values test the selector directly, independent of sensor resolution.
- [Save cases](cases.csv) records manual and automatic starting addresses. The next two bytes contain the low C byte and high C bits with configuration. [Coarse CAT table](cat.csv) records 295 rows plus 12 PK5 rows. Each row was tested at both limits, its midpoint and one kHz outside each limit.
- [Replay script](replay.py) runs the original PIC32 instructions under Unicorn with synthetic RAM, ANT1, first bank/input and default hardware flags. It intercepts event and peripheral calls and captures the EEPROM writer arguments from the two commit paths after admission. For identical working values it checks all three address/value pairs and consecutive addresses. It does not simulate a complete radio, write physical EEPROM, verify all hardware series, patch firmware or establish transmit permission.

From the repository root use a disposable checkout, Python with Menu Lab's dependencies and matching packages in `tools/menu-lab/firmware/`. Run with assertions enabled. The optional last argument includes the reference. Omitting it regenerates only the 25 main profiles. The four result CSVs are replaced in place.

```sh
python docs/swr-atu/hold/replay.py tools/menu-lab /path/to/08_06_26_A_T.pk5
```

## Firmware still wanted

The [pinned AmpSuite catalogue](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/blob/4ffd5aed58bbb4617c846d004a83dccf1e808797/firmware_index.json) lists 35 packages. We matched 25 distinct digests including PK5 and excluded four modified candidates. [Six missing references with SHA-256](missing.csv) remain, three older 2K PK1 files and three 1.5K Taurus PK4 files. The catalogue describes user or owner supply and gives no download links for these six. A digest match identifies a file, without certifying its origin or suitability.

The [SPE 2K page](https://www.spetlc.com/en/download-2kfa-uk.html) had a historical reference to 19_10_15_A_3s.pk1.zip that returned HTTP 404 when checked. The [Taurus page](https://www.spetlc.com/en/download-taurus-uk.html) and [group file archive](https://speexpertamps.groups.io/g/main/files) did not yield matching copies. No firmware images are distributed here.
