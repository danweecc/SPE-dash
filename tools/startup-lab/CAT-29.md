# CAT settings, EEPROM and recovery research

[Release-by-release changes](../menu-lab/FIRMWARE.md) · [29-file catalog and hashes](firmware-index-29.csv) · [Migration tests](MIGRATION-29.md) · [Recovery primer](#spe-recovery-primer) · [Reproduce](#reproduce-the-experiments)

These results come from the source checkout. The v0.16.0 ZIP predates these experiments. All settings and signals are synthetic. Nothing here establishes hardware compatibility or a safe downgrade. Keep private snapshots, service files and packages outside Git.

## Reading a CAT profile

[All models and choices](cat-choices.csv) · [Selectable CI-V addresses](cat-addresses.csv) · [Saved bytes](cat-saves.csv) · [Kenwood serial probes](cat-cable-29.csv)

One saved number can mean three different things. For example, an interface code of 0 selects NONE on early smaller amplifiers, SPE on the 2K and ICOM on newer smaller models. Code 2 changes from Kenwood to Yaesu. This explains why a preserved block can stop following a radio after an upgrade. Back up the decoded name, model, mode, baud and address for **each** input before changing version. Compare the destination choices and verify actual reception afterwards.

| Code | Early standard PK2/3 | PK1 | Later standard V3, PK4 and PK5 |
|---|---|---|---|
| 0 | NONE | SPE | ICOM |
| 1 | ICOM | ICOM | KENWOOD |
| 2 | KENWOOD | KENWOOD | YAESU |
| 3 | YAESU | YAESU | TEN-TEC |
| 4 | TEN-TEC | TEN-TEC | FLEX-RADIO |
| 5 | FLEX-RADIO | FLEX-RADIO | ELECRAFT |
| 6 | ELECRAFT | ELECRAFT | No observed standalone choice |
| 7 | No observed standalone choice | NONE | NONE |

The first available later standard builds are November 2021 B on PK2 and September 2021 A on PK3. Identify by complete filename and hash in the catalog. The extension alone is ambiguous.

The two 27-byte saved blocks start at 0x8029 and 0x8044. Offsets below are relative to each block. The data includes settings retained for inactive radio families. It should never be copied wholesale between versions.

| Field | Observed representation |
|---|---|
| Interface | Low seven bits of byte 0. On builds with a mode selector, bit 7 distinguishes the two choices on applicable serial radios. Ignore it for model lookup. |
| Yaesu | Byte 1 selects the model. Index 14 represents BAND-DATA even when BAND DATA has its own top-level menu. No serial rate applies. |
| Ten-Tec | Byte 2 selects OMNI VII, ORION I/II, JUPITER or ARGONAUT V at indices 0–3. |
| Baud | Byte at 3 plus the interface code. Indices 0–7 give 1200, 2400, 4800, 9600, 19200, 38400, 57600 and 115200. |
| Icom | Outside these blocks at 0x80E4 and 0x80E5, only on builds with the editor. FF displays DISABLED. Selecting INPUT in the editor returned to DISABLED. 00h did not occur in the selectable cycle. |

Yaesu indices 0–11 cover FT100, FT757 GX2, FT817/847, FT840/890, FT897, FT900, FT920, FT990, FT1000, FT1000 MP1, MP2 and MP3. Indices 12 and 13 mean FT450/950 and FT2000/9000 in the 2011 PK1. Later versions show FTxxxx 2007+ and FT991 or FT991/FTDX. Use the per-file CSV for exact LCD spellings. ALL means there was no separate model selection for that radio.

| CI-V editor | Build IDs | What was observed |
|---|---|---|
| Absent | 3, 4, 5, 9–14, 20, 21, 24, 26, 27 | ICOM led directly to baud |
| 01h–AFh plus DISABLED | 0, 1, 2, 7, 8, 15–19, 22, 23, 28 | 176 choices on each input |
| 01h–BFh plus DISABLED | 6, 25 | 192 choices on each input |

Bit 7 clear selected STANDARD (POLLING) on April and June 2026 standard V3. Set selected PASSIVE (Y-MODE). On June 2026 Taurus PK4 and PK5 the corresponding labels are STANDARD (RTX ONLY) and Y-CABLE (PC OR 3rd PARTY). These options appeared for Kenwood, serial Yaesu, Ten-Tec and Elecraft. FLEX-RADIO did not show them. An Icom editor by itself does not establish two-way CAT. See the [September 2022 transition](../menu-lab/FIRMWARE.md#21-september-2022--a-v3--build-16).

**Coverage.** We drove simulated contacts, read LCD text and highlights, and used in-memory checkpoints to try alternatives. Both inputs agreed on 802 build-specific interface/model/mode choices. The scans walked all 5,344 address states including disabled and verified wraparound. The address CSV expands these measured contiguous cycles. Only DISABLED, minimum and maximum were saved as address samples. The 2,984 captured saves include all eight Icom baud indices and representative rates on the other serial branches. They cover every listed model and mode but do not exhaust the Cartesian product. A menu label does not prove protocol compatibility with a physical radio.

## ATU and EEPROM decoder

[Read-only decoder](eeprom_report.py) · [Frequency and hold limits](atu-ranges-29.csv) · [Shutdown changes](migration-off.csv)

Use a **copy of a full 256 KiB virtual EEPROM**. Supply the source build ID from the catalog. A raw image cannot reliably identify itself. This example interprets the same data as March 2021 PK2 and November 2021 B.

~~~powershell
python eeprom_report.py 14 snapshot.bin inspection.json --compare-as 0
~~~

The report creates a new file and leaves the source intact. Compare radio, mode and per-input rates first. Check the raw setting masks, bank, hardware byte, assignment words, calibration predictions and ATU records separately. The stored antenna grid is reported by physical storage slot. An inactive band or hidden antenna can still have data. Masks are raw observations, not universal ON/OFF labels. Slots with unknown bits, erased records and zero matches need review. The tool does not decode every SET page, define factory-safe values or authorize a restore.

The primary and hold columns are raw table limits in kHz. A frequency already in a hold interval can continue to use the preceding match. A fresh lookup can differ. Table metadata places the selector before the frequency limits. The decoder reads 134 ordinary selectors for 2011 PK1, 171 for PK5 and 154 elsewhere. Two scopes and six antenna positions are storage projections. They do not prove physical access to all positions. The special 65–75 MHz row is excluded. The 1,694 rows marked verified match the earlier Menu Lab lookup data. Candidate rows come from static tables. Do not assume inclusive endpoints for the early PK1, which has shared boundaries.

Review the 7,039–7,083 kHz rows in 2018 PK2, 2019 PK3 and August 2020 A PK1. Their lower hold limit is 7,046. In PK5, 17 rows from 26,300 to 27,999 kHz have hold limits that do not contain their entire nominal interval. The first 12 even have reversed hold bounds. These are table findings. Whether the board enables those frequencies and how the firmware uses those bounds remain open.

## Bias after a band change

[Repeated keying](bias-cycles.csv) · [Settling controls](migration-delay.csv)

On the November 2021 PK2 builds, the Series III branch at CPU1 +0x16B90 checks for a changed band field. The stores at +0x16BA4 and +0x16E78 can arm a pending flag at RAM 0x3F0 in B or 0x3F4 in C. The timed sequence skips its normal early RF1 request when that flag is set. At +0x2FAC it loads 1,000 half-millisecond counts in B or 600 in C. The counter at RAM 0x23C runs down before the call at +0x2FDC and the pending flag clears.

| Simulated sequence after selecting OPERATE | B Series III | C Series III |
|---|---:|---:|
| First PTT at 14.050 MHz after starting on 40 m | 512 ms | 312 ms |
| Repeat at 14.050 and move to 14.150 MHz | 7 ms | 6.5–7 ms |
| Move to 7.100 MHz | 512.5 ms | 312.5 ms |
| Repeat at 7.100 MHz | 6.5 ms | 7 ms |
| Return to 14.050 MHz | 512.5 ms | 312.5 ms |

The measured delay follows a band change in this experiment. It is not a fixed penalty for every transmission. Series I/II did not load that timer in these runs. The September 2022 and June 2026 samples retain a 600-count path but did not arm it in this sequence. We measured the digital RF1 request with no RF drive. Physical relay movement, actual bias and SPE's reason for the change remain unknown.

## SPE recovery primer

![Simulated recovery LCD](primer-lcd.png)

[Startup observations](primer.csv) · [Isolated replay](primer_probe.py)

The owner reported that SPE supplied recovery_nm.pk3 to a user. Its embedded release reads **06_08_18_A/primer**. SHA-256 is 6fd2bb0f1780d503bc46132a04974784053c9eea8b5c3827601f394aaef162fb. All 28 page checksums and the aggregate sum passed. Only CPU1 pages 0–27 are present. This is a separate service artifact, outside the 29 ordinary packages. It supplies neither a CPU2 image nor an identified resident bootloader. The file does not fill the September 2022 PK3 gap.

The isolated replay supplied an existing CPU2 application from each of the 29 labels in turn. All showed the recovery prompt by 2.5 seconds. The instruction blinked off at the 6-second sample and was back at 10.5 seconds. No EEPROM stores occurred with the same populated 2019 PK3 fixture. With erased memory and a 2019 peer, four bytes changed during initialization. The current offset became −3, timer trim became 1 and both initialization flags cleared. Suppressing SPI delivery produced the same observations for the two 2019 fixtures.

The replay sends no keys or upload requests. It does not establish the subsequent transfer procedure, behavior after service inputs or the ability to recover either processor. The ordinary application loader continues to reject this package. Do not install it on an amplifier based on these results.

## Persistent virtual loader

[Source](durable_loader.py) · [Process-loss trials](durable-results.csv) · [Recovery limitations](RECOVERY.md)

Use a private local folder. The SQLite file contains both original packages, virtual flash and a full EEPROM snapshot. Keep it out of Git. Each workspace handles one transition. An interrupted transfer remains pending until retry or restore. Closing the host during a transaction rolls it back to the last committed cut. A complete retry replays the package and verifies each CPU. Restore reconstructs the source from the original package with erased tails and the initial EEPROM. The boot command runs a disposable application preview. Changes made in that preview do not persist.

~~~powershell
python durable_loader.py trial.sqlite create old.pk2 new.pk2 snapshot.bin
python durable_loader.py trial.sqlite retry --cut 2 0 half
python durable_loader.py trial.sqlite status
python durable_loader.py trial.sqlite retry
python durable_loader.py trial.sqlite boot
~~~

For the alternate branch, use a new workspace and choose restore instead of the final retry. The cut arguments are processor 1 or 2, zero-based page, and mark, erase, half or program. Mark uses page 1. Both CPUs and all 256 program pages are checked when reopening. Integrity checks address accidental corruption. Only use workspaces you created yourself.

In 49 transitions we interrupted CPU2 and then CPU1, confirmed blocked launch, abruptly exited a child process during an uncommitted page update, reopened the database and verified its previous state. Retry and restoration each succeeded on independent copies. Removing one CPU2 page was detected. These are host simulation results. Actual power-loss behavior and factory loader recovery are unknown.

## Reproduce the experiments

Use the source checkout with Startup Lab dependencies and Pillow for the LCD image. Supply extracted, correctly named files matching the [index](firmware-index-29.csv) in a separate folder with model subdirectories. The four dashes select this library in place of legacy fixture arguments. Run in tools/startup-lab with fresh output directories. The scans skip existing per-build captures. Keep output paths private.

~~~powershell
$lib = "D:\SPE-private\firmware"
$jobs = @($lib, "-", "-", "-", "-")
New-Item -ItemType Directory results
python cat_scan29.py @jobs results/input1 1
python cat_scan29.py @jobs results/input2 2
python cat_combine.py results/input1 results/input2 results
python bias_cycles.py @jobs results
python atu_ranges29.py @jobs results
python durable_trials.py $lib results
python primer_probe.py @jobs results D:\SPE-private\service\recovery_nm.pk3
python -m unittest test_catalog29 test_migration29
~~~

The final tests check the committed tables and do not require private packages. The primer replay additionally requires that exact service file. The group archive may require membership. User-supplied files may have no public download link.
