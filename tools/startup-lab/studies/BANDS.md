# Automatic band and ATU memory selection from RF alone

> Archived offline study. The original workspace scripts and raw files mentioned below are only partly included here. See the [current experiments](../SWITCHING.md) and [safety guidance](../GUIDE.md).

Startup Lab 0.13.0 • paired application execution • no CAT traffic or physical connections

[Results by build](bands-summary.csv) · [19 stages per build](bands-tuned.csv) · [Exact table tests](bands-edges.csv) · [2011 repeat](bands-2011.csv) · [June working memory](bands-working.csv)

## Can a keyed amplifier follow a moving signal?

Yes, at the software level. Holding PTT 1 through a 40 m → 20 m → 40 m sequence allowed both the selected band and the ATU selector to change. No new PTT edge or CAT command was needed. The old selection persisted during the measurement and qualification interval. Selection, reading the stored network, updating the working values and commanding the other processor are distinct events.

**Keep interband changes in STANDBY.** This is the express LCD instruction on the newer images with CAT NONE. The tests deliberately violate that instruction in simulation. They cannot establish safe switching under power, physical relay timing, RF blanking or what a real mismatch would do to protection. No tuning search was requested.

## The 7.150 MHz boundary

All frequencies below are **measured** kHz. On 24 packages the nominal split is between 7149 and 7150.

| Memory | Nominal | Held while active | First eligible reading toward the other memory |
|---|---|---|---|
| 60, row 80 | 7125–7149 | 7121–7153 | 7154 going up |
| 61, row 81 | 7150–7174 | 7146–7178 | 7145 going down |

The same 7150 reading can therefore retain either memory. The firmware checks the active entry first, including both hold endpoints. Only outside that range does it look for a new nominal entry. For the steady keyed case the candidate has to persist. A 36 ms excursion to 7160 followed by 7140 did not change the selection. In June V3 the hold path sets the threshold to 20, clears the pending pointer and the next new candidate starts a fresh count. A different candidate restarts qualification. See CPU1 0x9D0172B0–0x9D017360.

With 2 kHz steps the simulated counter reported 7154 for a 7153 input and 7146 for 7145. The downward change consequently appeared at 7144. Builds with 1 kHz steps could report both odd values. These results use zero trim and the emulator's gate phase. They are not exact dial thresholds for a physical unit.

**17_05_11_A.pk1** uses the selector directly. Its nominal intervals share endpoints and its active memory 60 extends through 7154. At exactly 7150 a fresh lookup returns 61. The exact test found 7155 eligible on the way up. The paired repeat confirmed hold at measured 7154, change at 7156, hold at 7146 and return at 7144.

## Why a fixed margin fails

The isolated tests execute the original MIPS hold comparison and binary search on every populated entry, including odd values the counter can skip. Each entry gets six probes, both inclusive hold edges, one kHz beyond each, and nominal endpoints with a null active pointer. The table covers 3,851 entries and 23,106 probes. The below and above columns give the lookup index or miss. Neither implies an accepted change until qualification completes. The 2011 shared endpoints can resolve to the neighbor.

A useful example is 20 m. Many builds define slot 73 as 13991–14049 but hold it down to **13885**. After entering at 14020, even 13960 can keep slot 73 although a fresh lookup would select 72. Other builds start slot 73 at 14000 and hold down to 13990. In particular the 2K 13_08_20_A has the wide hold and 13_08_20_D has the narrower one. These are literal table values. The reason for the unusually large margin is unknown. The 13960 stimulus is a synthetic test point only.

## Timing and processor coordination

For 08_06_26_A_V3.pk2, a separate run compared STANDBY and OPERATE with the same PTT and ADC stimulus. Times are milliseconds from the RF step, sampled every 0.5 ms.

| Step in kHz | Selector in OPERATE | Working L/C in OPERATE | Working L/C in STANDBY |
|---|---:|---:|---:|
| Initial 7140 | 31 | 161.5 | 229 |
| 7140 → 7160 | 91 | 221.5 | 221.5 |
| 7160 → 14200 | 90 | 280.5 | 241.5 |
| 14200 → 14300 | 92 | 222.5 | 222.5 |
| 14300 → 7100 | 93.5 | 268.5 | 257.5 |

The working trace uses the Menu Lab profile at RAM 1968 decimal. The hex bytes are L, little-endian C and side. The change from 3ca00000 to 3da10000 verifies recall of the seeded network. Values are synthetic. Timing includes the emulator scheduler and board model.

In the main June V3 crossing, SPI type 35 first advertised the new band with bit 6 clear at 90.5 ms. It advertised the band with bit 6 set at 372.5 ms. **This is not evidence of a latched STANDBY state.** CPU1 sets a temporary flag at 0x9D017540 when calling 0x9D00C648. At 0x9D00C9AC–0x9D00C9CC that flag suppresses the OPERATE bit in the transmitted word. The separate RAM trace still showed OPERATE and TX asserted. The bus column records sampled messages, so gaps do not prove continuous enable or disable.

## Differences across the 25 packages

* All 25 reached slot 77 and read 0x104E7 through 0x104E9 at 14200 and slot 79 at 14300 under continuous PTT. All returned to slot 59 at 7100 after the later re-key. On the first interband step, 19 switched the selector in 89.5–93.5 ms and six 2021 packages took 183.5–184 ms. Their gate cycles are 4.5 and 9 ms respectively. Initial 7140 acquisition took 14–57 ms, so it is a poor estimate for a subsequent change.
* On 40 m the six slower builds changed at measured 7154 up and 7145 down. Eighteen changed at 7154 and 7144. The 2011 exception is recorded separately. In the summary, held in both columns means the primary run never left slot 60 there.
* The wide 20 m hold occurred in 21 packages. The four that moved to 72 at 13960 were 14_10_15_A_15s.pk2, 17_05_11_A.pk1, 13_08_20_D.pk1 and 08_06_26_A.pk1.
* A 300 ms RF gap with PTT high retained the RAM selector in all 25. Resuming at 14100 selected 75. After PTT release the stored selection still read 75, yet re-keying at 14098 selected 74 in all 25, inside 75's normal hold range. Do not assume that seeing the same selector during silence proves the hold is still active. This sequence does not isolate the individual contribution of silence and PTT.
* Nine builds showed the startup warning. Eight sent a clear then set bit 6 in the sampled crossing. Refer to the per-build SPI column for the remaining cases.
* **18 packages wrote a little-endian counter at 0x00C7–0x00C8** on the two keyed band changes. The value went from zero to one and then two. The June V3 increment tests band difference, OPERATE and CAT NONE at 0x9D0173C0–0x9D0173F0. The changed value is persisted at 0x9D019E58–0x9D019E8C. This is distinct from saving an ATU network. No ATU write appeared. The seven with no observed writes were all four pk1 builds, 14_10_15_A_15s.pk2, 31_07_18_C_15s.pk2 and 29_07_19_A.pk3.

## Reproduction and scope

Use these scripts beside Startup Lab 0.13.0 with the local Menu Lab manifest and all 25 matching packages. Run python bands_edges.py PATH_TO_MENU_LAB, python bands_tuned.py PATH_TO_MENU_LAB, python bands_tuned.py PATH_TO_MENU_LAB --2011, python bands_op.py PATH_TO_MENU_LAB and python bands_summary.py. The paired tests boot both applications, wait through the warning where present, press OPERATE, assert PTT and apply fixed ADC codes 250 on channels 0 and 2 with the effective /8 gated counter. The physical divider remains uncertain. No real PA, antenna impedance, CAT traffic or user EEPROM is involved. The two standard June V3 packages share application bytes.

Input 1 uses the firmware-specific NONE code at virtual 0x8029. Antenna assignments were seeded with 01 00 pairs at 0x8100. Check the LCD column for actual bypass indication, especially 1b on the oldest 2K. The experiment concerns memory selection, including where bypass remains active. ANT1 records at 0x10400 + 3 × selector contain L = selector, C = selector + 100, side 0. The read log covers upper EEPROM. The write log includes same-value requests during each stage. Initialization is excluded.

In the raw data, states are (elapsed ms, band, index, selector). The first 0.5 ms sample is baseline, not a transition. For 2011 use the index as selector. Bus entries are (elapsed ms, bit 6, input 1 band). The samples field counts scheduler observations of measured RAM, not independent measurements. During drop PTT stays asserted. During release PTT goes low for 400 ms, then high for 160 ms without signal before rekey.
