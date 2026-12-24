# SPE Expert firmware changelog and hardware guide

Unofficial comparison for owners and SPE-dash developers · 24 December 2026

**Identify the model, full release and hardware series before comparing settings.** Press CAT twice to view SYSTEM INFO on the tested modern models. Record the complete screen. A release date can cover more than one software revision. The series describes the amplifier hardware. The same firmware can display different series on different units.

The dates below use day, month, year. Each comparison uses the preceding available sample for that model. A feature first observed here may have appeared in an intervening release. These are research notes, not installation instructions. No hardware was flashed or operated.

- **SPE notes** are summaries of documents supplied by the manufacturer.
- **Replay** means the amplifier code ran against a simulated display, clock, memory or serial input. The emulator does not reproduce the physical amplifier or its full startup.
- **Reference only** means a package was checked but has no Menu Lab profile. A listed package does not establish that a particular amplifier should install it.

## Hardware series and firmware compatibility

| Owner question | What the evidence supports |
|---|---|
| Does V3 require Third Series hardware? | No general requirement of that kind appears in the standard 1.3K and 1.5K documentation. Both Third Series manuals describe continued software support for earlier hardware. The V3 firmware itself displays all three series in replay. |
| What changed with Second Series? | SPE describes revised output filtering, a different output transformer and improved heat transfer from the power device. The 1.3K Second Series manual gives the starting serial pattern as 18xxx1366. |
| What changed with Third Series? | SPE added circuitry to suppress the brief drive spike some transceivers produce at the start of transmission. A software update cannot add this circuit. |
| Do A, B, C and D identify hardware? | The same-date 2K A and D files contain different software. Preserve the letter. There is insufficient evidence for a universal letter-to-hardware rule. |
| Can packages be exchanged between models? | Use the model named by the supplier. The June 2026 standard 1.3K and 1.5K files happen to have identical SHA-256 hashes. That does not authorize renaming or substituting files. Standard and Taurus are distinct product families. |
| Is the original 1K-FA the 1K Taurus? | No. The original 1K-FA remains a behavioral simulation. The recovered PK5 belongs to the newer 1K Taurus. |

Sources include the [Second Series announcement](https://rfsolutions.com.au/wp-content/uploads/2017/05/SPE-Second-Series.pdf), [Third Series announcement](https://rfsolutions.com.au/wp-content/uploads/2017/05/SPE-Expert-Amplifiers-3rd-Series.pdf), page 4 of the [1.3K Second Series manual](https://www.spetlc.com/images/download/1.3K-FA/User.Manual.EXPERT.1.3K-FA-EN-rev.2.1.Second.Series.pdf#page=4), [1.3K Third Series manual](https://www.spetlc.com/images/download/1.3K-FA/User.Manual.EXPERT.1.3K-FA-EN-rev.3.2.Third.Series.pdf#page=4) and [1.5K Third Series manual](https://www.spetlc.com/images/download/1.5K-FA/User.Manual.EXPERT.1.5K-FA-EN-rev.3.2.Third.Series.pdf#page=4). The distributor's [model and package list](https://expertamps.com/products/SPE-LAN-Box-Download-Info-c204641758) assigns PK1 to 2K-FA, PK2 to 1.3K-FA, PK3 to standard 1.5K-FA, PK4 to 1.5K Taurus and PK5 to 1K Taurus. All inspected files start with the same internal .PK1 signature, so the header alone cannot identify the product.

### A visible example

With the same June V3 firmware, switching the representative 1.3K fixture from First to Second Series removes the 4 m row in SET → ANTENNA. First Series exposed 12 band positions. Second and Third exposed 11. The tested 1.5K V3 fixtures exposed 11 in all three series. These are simulated configurations, not a guarantee that every unit in a series has a particular band enabled. Regional and factory options were not inventoried.

In the lab, select the model and series, then press CAT twice. Reset before inspecting SET. The five V3 profiles with a series selector use the native model and band-count decision after the identity read. The June 2K profiles directly simulate two selector states. No physical hardware identification or bootloader acceptance test is performed.

## Expert 1.3K-FA · PK2

### 31 July 2018 · C/15s · build 9

**SPE notes.** The [release archive](https://www.spetlc.com/images/download/1.3K-FA/31_07_18_C_15s.zip) describes sub-band changes for digital operation, smoothing of power readings, changes to high duty-cycle protection, quieter fan management and a TEMP/FANS setting for demanding conditions.

**Replay.** The tested 12-band layout has a power-setting overlap affecting both the last two slots on input 1 and the first two slots on input 2. Icom goes directly to baud rate. BAND-DATA appears under Yaesu. The timed MAX reduction changes level after 15,000 ticks in the tested case.

### 9 November 2021 · B V3 · build 0

Compared with the 2018 sample, SET includes OTHER SETTINGS. BAND DATA is a top-level CAT choice. Yaesu includes FT991/FTDX. Icom has a CI-V address editor. Do not infer two-way operation from the editor alone. The frequency table changes 22 primary ranges. An accessory can announce an IP address using command 94. Some serial-number replies can still be truncated at a zero byte. The 12-band First Series fixture still has one overlapping triplet. The tested 11-band fixtures preserve all active power settings.

### 21 September 2022 · policy milestone, image unavailable

The SPE bulletin supplied for this project covers standard 1.3K and 1.5K models. It describes the transition to two-way Icom CAT, reconfiguration of both inputs and a power cycle, a three-second steady-carrier limit at MAX, and a downgrade restriction. It specifies DISABLED for a CI-V address when the cable lacks two-way support or its capabilities are uncertain. These are bulletin statements. We did not test the update procedure or identify every intermediate release.

### 15 April 2026 · A V3 · build 1

The tested MAX timer now changes level after 3,000 ticks. For applicable Kenwood, Yaesu, Ten-Tec and Elecraft choices the CAT menu offers standard polling or passive Y-mode. Two 160 m boundaries changed. Frequencies 1837–1839 kHz now select row 5 instead of 6. SYSTEM INFO can display the Bluetooth accessory indication. Command 94 still has the binary-length bug.

### 8 June 2026 · A V3 · build 7

The confirmed external change is the serial-number reply length. April gave the UART sender incomplete lengths for 766 of 65,536 synthetic serial values. June gave it complete frames for all values. This can improve accessory identification. Both versions already accept an IP announcement. No new remote frequency setter or CAT bridge was identified. The sub-band table is unchanged from April. The TUNE handler rereads a flag, with identical decisions in the stable-state tests. The First Series power-table overlap remains reproducible.

## Expert 1.5K-FA · standard PK3

### 13 May 2021 · A/15s · build 3

Icom leads to baud rate. The Yaesu list includes FT991. BAND DATA is available separately. Command 94 and the IP display path are present. The normal lab fixture changes from MAX after 15,000 ticks. The timer also has another selector-dependent path described below. Menu Lab 1.2 sets the band count before loading the table. Earlier versions could save zeros because the synthetic startup initialized the count too late.

### 24 January 2024 · A V3 · build 2

The Icom address editor and the FT991/FTDX label are present. The tested MAX timer changes level after 3,000 ticks. As on the 1.3K, 1837–1839 kHz moves from row 6 to 5. The serial reply can still stop at a binary zero. All three simulated series retain separate power-table storage in the tested layouts.

### 8 June 2026 · A V3 · build 8

Compared with January 2024, the CAT mode screen offers polling or passive operation for applicable radio families. The Bluetooth indication is present. The serial reply uses the corrected binary length. The frequency ranges are unchanged. This package is byte-identical to build 7, while the model and band-count branches depend on hardware identity.

## Expert 1.5K-FA Taurus · PK4

### 8 June 2026 · A T · build 6

Only one verified package is available. The CAT cable screen offers standard RTX-only or Y-cable operation. The CI-V editor reaches BF hex in the lab, compared with AF in the standard V3 fixtures. Command 94 uses the corrected reply length. The MAX timer uses 60,000 ticks. The static 2024 Taurus label on SPE's download page was not sufficient to recover a matching earlier package. No version-to-version attribution is possible yet.

## Expert 2K-FA · PK1

### 11 October 2017 · C/3s · reference only

**SPE notes.** The [recovered package](https://www.spetlc.com/images/download/2K-FA/11_10_17_C_3s.zip) describes overcurrent protection and alarm handling improvements. ANT can temporarily suspend an RX-only antenna. SPE cautions about rechecking settings on units coming from very early firmware. No emulator profile has been inferred from the 2020 files.

### 13 August 2020 · A/3s · build 10

**SPE notes.** The [official archive](https://www.spetlc.com/images/download/2K-FA/13_08_20_A_3s.zip) lists CO1-2 combiner support, the AMB-01 matrix and new Icom antenna-output messages.

**Replay.** The power-table load overlaps input 1 on 60 m with input 2 on 160 m. A separate sample-buffer write can damage input 2 on 60 m. The steady-power routine reduces MAX to MID. The POWER key handler can change levels with TX set.

### 13 August 2020 · D/3s · build 4

The firmware separates both power tables and moves the sample buffer. It blocks POWER changes during simulated TX. Sustained high readings can now take MAX to MID and then MID to LOW. The MID display ceiling rises from 10,400 to 12,400 internal units. For example, an injected 11,500 now displays 1.1 kW instead of 1.0 kW. This is a display change, with no evidence of increased rated output.

The tuner changes 45 records across ten bands. At 7075 kHz the selector changes from 57 to 58. At 4995–4999 kHz the old lookup matched and the new one does not. In total 281 integer kHz values select a different record and five lose a match. Compare intervals before migrating ATU data. The 512 remote parser tests agreed and the SET screens matched. No intermediate B or C image was available to date the individual fixes.

### 8 June 2026 · A · build 5

The accessory IP and Bluetooth display paths and a complete binary serial reply are now present. The ATU intervals match 2020 D. The timer again arms only at MAX in these tests. The Third Series selector displays that label and uses a different threshold. The other tested selector does not display a series label. Do not infer a physical serial-number cutover for the 2K from the standard 1.3K and 1.5K manuals.

## 1K families

The original **1K-FA** remains a behavioral model based on documentation and STATUS samples. No original image was located. The distributor's **1K Taurus** 08_06_26_A_T.pk5 is a separate reference-only package. It contains the 1.0K TAURUS display label. No 1K-FA or 1K Taurus timer, memory or restore results are claimed.

## Power-setting reliability

The [memory tests](memory.csv) trace EEPROM reads into working RAM, then execute OFF in the emulator using three patterns of valid nonzero bytes. A shared stack temporary can be legitimate. The test looks for multiple EEPROM sources in the same persistent RAM destination and separately checks what OFF saves. It excludes stack destinations at or above E000. This samples the startup loaders and power persistence path. It cannot rule out every overlap or asynchronous update.

| Tested layout | Observed shared settings | What to do with a backup |
|---|---|---|
| 2018 1.3K, 12 slots | Input 1 slots 11–12 overlap input 2 slots 1–2. Six bytes change at 821E–8223. | Verify 60 m and 4 m against 160 m and 80 m independently. |
| 1.3K V3, tested 12-slot First Series | Input 1 slot 12 shares RAM with input 2 slot 1. Three bytes change at 8221–8223. | Verify 4 m and 160 m. The two sets cannot hold different values in shared RAM. |
| 2020 2K A | Input 1 slot 11 overlaps input 2 slot 1. Three bytes change at 821E–8220. | Also check input 2 on 60 m for the separate sample-buffer effect. |
| Remaining default and supported series fixtures | No active power-table mismatch in the patterned tests. | Treat this as a scoped result. It does not mean OFF is read-only. |

The ranges above are hexadecimal firmware EEPROM arguments. The 2018 loader normalizes values above 50 in the tested path. Patterns use 1–49 to avoid confusing normalization with RAM overlap. On smaller models the second input starts at EEPROM 8224 even when only 11 slots are active. Likewise, a bank can save 22 antenna bytes while bank B still starts 24 bytes after bank A. On the 2K the two input antenna tables start 22 bytes apart.

**For backups**, preserve an independent original image. The Python CAT/SET prototype now checks profile identity and guards unrelated power bytes in the simulator. Neither CAT/SET backup nor a successful same-RAM reread recovers independent values already lost. Power settings and ATU memories are outside its snapshot. The physical amplifier and the Rust application do not have this virtual EEPROM guard.

## Steady-power tests

[Timer traces](limits.csv) use injected internal readings at the threshold and one unit below. They check LOW, MID and MAX at initialization, the exact elapsed interval and the following tick. The table reports the first level change for sustained readings in one eligible screen state. Output actions are stubbed where needed. Ticks are firmware clock counts, not independently timed seconds. The thresholds are internal measurement values, not recommended RF operating limits.

| Firmware | Trigger value | Interval in ticks | Starting levels that reduce |
|---|---:|---:|---|
| 1.3K 2018 C | 11000 | 15000 | MAX |
| 1.3K 2021 B | 11000 | 15000 or 60000 | MAX |
| Standard 1.3K April/June 2026 and 1.5K January 2024/June 2026 | 10500 | 3000 | MAX |
| 1.5K May 2021 | 11000 | 15000 or 480000 | MAX |
| 1.5K Taurus June 2026 | 10500 | 60000 | MAX |
| 2K 2020 A | 12000 | 3000 | MAX |
| 2K 2020 D | 11200 | 3000 | MAX and MID |
| 2K June 2026 | 12000 or 16000 | 3000 | MAX |

The alternate 2021 intervals come from synthetic branch tests. The November image uses the longer interval with a separate model flag set. The May image uses it for selector values 25 and 26. Neither establishes the physical configuration of an owner's amplifier. The June 2K Third Series path uses 16000. The other tested state uses 12000. All tested transitions occur after the endpoint.

## Evidence and open questions

The [firmware index](SPE-firmware-index.csv) identifies the eleven Menu Lab inputs. The [changes between sampled releases](frequency-changes.csv) list every affected range. The [ATU table](atu-bands.csv) gives the model-specific records. The [EEPROM procedures](procedures.csv) and [DISPLAY tests](SPE-DISPLAY-tests.csv) cover menu behavior. The bundled historical atlas predates the series selector and can show a different band count. Use live simulated screens when series matters. A graph capture can omit unsupported transitions, including INPUT on DISPLAY SETTINGS.

Missing releases include 21_09_22_A_V3 for both standard models, intermediate 2K revisions and an earlier 1.5K Taurus. The [owners' group](https://speexpertamps.groups.io/g/main/files) requires a signed-in member session. Preserve the original package, model, release shown on SYSTEM INFO, hardware series, source and SHA-256 when contributing evidence. Do not infer installation compatibility from a filename, an archive listing or successful emulation.
