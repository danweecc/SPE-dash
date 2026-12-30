# SPE Expert firmware changelog and hardware guide

Unofficial comparison for owners and SPE-dash developers · 38 application labels and one separate recovery utility

[1.3K](#expert-13k-fa--pk2) · [Standard 1.5K](#expert-15k-fa--standard-pk3) · [Taurus 1.5K](#expert-15k-fa-taurus--pk4) · [2K](#expert-2k-fa--pk1) · [1K families](#1k-families)

[Menu Lab 1.4 profile list](MENU-PROFILES.md) covers all 38 labels. Earlier survey and identification limitations below refer to the dashboard version tested at the time. Current SPE-dash source includes exact menu libraries for these profiles. A successful survey alone cannot establish safe restore behaviour.

**Power settings and OFF.** In seeded virtual EEPROM tests, OFF rewrote three bytes at `0x821E–0x8220` on profiles 26, 27, 29, 31 and 37. The observed RAM overlap involved the following three bytes on 26 and 27 and the range `0x8224–0x8226` on the other three. See [the seeded comparisons](memory.csv). Keep an original backup and compare both inputs after shutdown. These results apply to simulation.

[Original 31 package names, sources and SHA-256](../startup-lab/firmware-index-31.csv) · [CAT choices](../startup-lab/CAT-29.md) · [Upgrade outcomes by pair](../startup-lab/migration-summary.csv) · [Hardware series](../startup-lab/HARDWARE-CYCLES.md) · [ATU limits](../startup-lab/atu-ranges-29.csv)

Revisions run from oldest to newest within each model. Same-day variants appear in letter order. Their release sequence is unknown. Build numbers are stable Startup Lab identifiers. The original studies retain their own sample sizes.

> **Simulation limits.** Startup Lab uses theoretical hardware models based on schematics, component data and firmware analysis. They have not been validated against physical amplifiers. A firmware comparison value tells us what the code checks. The actual power, SWR or temperature that triggers it can differ from the simulated reading. Use these estimates for firmware testing only. They cannot establish calibration values or safe operating limits.

### Before comparing releases

1. Record the complete SYSTEM INFO display and the active antenna grids. A missing series label does not establish First Series.
2. Check the two CAT reports after an update. A preserved Kenwood selection can become Yaesu on both inputs. A correct band display alone does not verify both ports.
3. Compare the selected antenna and bypass indication before expecting a saved match to load. Some versions use a different grid address or select a different memory at the same frequency.
4. A successful start does not prove a downgrade is safe. Even a rejected start can write calibration. [Cold-start and shutdown comparisons](../startup-lab/MIGRATION-29.md) describe the tested cases.

The changes below identify the first available sample showing a behavior. There are gaps in the archive. The 29 catalog entries include two identical June binaries under different model names. Where no change was isolated, matching sampled screens or tables do not prove identical firmware.

**Identify the model, full release and hardware series before comparing settings.** Press CAT twice to view SYSTEM INFO on the tested modern models. Record the complete screen. A release date can cover more than one software revision. The series describes the amplifier hardware. The same firmware can display different series on different units.

The dates below use day, month, year. Comparisons use the preceding sample unless a different baseline is named. A feature first observed here may have appeared in an intervening release. These are research notes, not installation instructions. No hardware was flashed or operated.

- **SPE notes** are summaries of documents supplied by the manufacturer.
- **Replay** means the amplifier code ran against a simulated display, clock, memory or serial input. Startup Lab executes the paired applications. Menu Lab also provides focused instruction and menu tests. Neither establishes physical operation or bootloader admission.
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

In the lab, select the model and series, then press CAT twice. Press CAT again to return home before inspecting SET. The V3 profiles with a series selector use the native model and band-count decision after the identity read. The June 2K profile can directly simulate two selector states. No physical hardware identification or bootloader acceptance test is performed.

### Automatic identification for backup and restore

In STANDBY, the SPE-dash settings engine reads the CAT report, then SYSTEM INFO, then returns home. It opens SET → ANTENNA to read the band labels and leaves with DISPLAY. This last check is essential. The same March 2021 firmware showed identical version text on both test fixtures but a different antenna grid. The [55 identification traces](identity.csv) include the grid and observed writes. All 55 returned home without a recorded write in this probe. A full backup can still save a bank selector or temporarily change a lock.

The full backup now stores the model and firmware plus a hardware record with the displayed release (including suffix), explicit series, numeric hardware code when present, and sorted bands in metres. Unknown fields stay null. The check excludes IP addresses. Before restore the application reads the amplifier again and rejects a mismatch before any SAVE or bank change. Older files without this record are refused. Preserve them and take a fresh backup on the original hardware before making changes. A match establishes the observed layout, not the physical identity of the unit. Two units can have identical reports.

| 1.3K sample | Evidence available over serial | What distinguishes the layouts |
|---|---|---|
| 2015 A | Release only | 12 bands including 4 m in the sample |
| 2018 C | Release plus a decimal Hw code | The fixture shows Hw:013 and 12 bands. Keep leading zeroes. |
| September and December 2020, March 2021 | No series in the tested screens | 4 m is present with selector 13 and absent with 23 |
| November 2021 B and C | First, Second or Third Series | 13, 23 and 33 respectively in the fixtures. Only First has 4 m. |
| September 2022 through June 2026 | First, Second or Third Series | 41, 43 and 45 respectively. Again 12, 11 and 11 bands. |

**How the identity changes at startup.** [The identity replay](verify_identity.py) runs all 256 possible byte values through each of the 12 identified 1.3K startup routines using a disposable simulated cell. No corresponding 009C routine was identified in the 2015 sample. The 2018 code converts 3 and 255 to 13. The next five samples also convert 5 to 15. From September 2022 the decision changes again. The table shows decimal values, including fallback cases. A fallback is not evidence of a particular hardware revision.

| Previous values | Normalized value | Branch |
|---|---:|---|
| 3, 13, 14, 255 | 41 | 1.3K First |
| 22, 23, 24 | 43 | 1.3K Second |
| 33 | 45 | 1.3K Third |
| 5, 15, 16 | 42 | 1.5K First |
| 25, 26, 27 | 44 | 1.5K Second |
| 35 | 46 | 1.5K Third |

These are internal paths through the 1.3K images. They do not identify which files the updater accepts. The ordinary serial probe never reads or changes the identity cell directly. The group [archive classifications](https://speexpertamps.groups.io/g/main/files/Firmware%20updates/1.3K%20Firmware) are useful historical labels. They are not manufacturer certification.

## Expert 1.3K-FA · PK2

### 14 October 2015 · A/15s · build 11

The group places this file and July 2018 C under Series 1 only. The grid has 12 bands. STORAGE MANAGEMENT spells out BANK A/B. The main menu has a temperature unit toggle and the Icom route goes directly to baud. The same six power bytes overlap as in 2018. This is our earliest PK2 baseline. On the tested upgrade to July 2018 the newer code treated eleven erased LOW reduction fields as zero. The first OFF saved those zeros permanently.

### 31 July 2018 · C/15s · build 9

**SPE notes.** The [release archive](https://www.spetlc.com/images/download/1.3K-FA/31_07_18_C_15s.zip) describes sub-band changes for digital operation, smoothing of power readings, changes to high duty-cycle protection, quieter fan management and a TEMP/FANS setting for demanding conditions.

**Replay.** Relative to 2015, 35 nominal ATU intervals and 32 hold intervals differ. On 40 m the raw 7039–7083 kHz entry has a lower hold limit of 7046. The tested 12-band layout has a power-setting overlap affecting both the last two slots on input 1 and the first two slots on input 2. Icom goes directly to baud rate. BAND-DATA appears under Yaesu. The timed MAX reduction changes level after 15,000 ticks in the tested case.

### 30 September 2020 · D · build 12

Compared with July 2018, 22 nominal and 22 hold intervals changed. The 40 m hold anomaly is absent. The group labels this and December C for Series 1 and 2. OTHER SETTINGS includes a bank selector. BAND DATA is a top-level CAT choice. Enabling REMOTE ANT SWITCH adds ANT5 and ANT6 to the RX-only page in these samples. The 12-band fixture still has a three-byte overlap. The 11-band fixture passed.

### 2 December 2020 · C · build 13

All 606 common recorded LCD paths outside SYSTEM INFO matched September D. The sampled CAT encodings and raw ATU intervals also agree. The same selector-dependent 4 m row and power overlap remain. There is no confirmed new user control in this comparison.

### 9 March 2021 · B on screen · build 14

The archive and filename say A, while SYSTEM INFO and the embedded release say B/15s. The settings library matches the displayed B. The 606 common non-identity LCD paths match December C. This is our last PK2 sample where code 2 means Kenwood. Preserve the name of each radio before moving to November V3.

### 9 November 2021 · B V3 · build 0

Code 2 now selects Yaesu and Kenwood moved to 1. On Series III the first PTT after a tested 40 m to 20 m move took about 512 ms to request bias. Repeat PTT took 7 ms. Compared with the 2018 sample, SET includes OTHER SETTINGS. BAND DATA is a top-level CAT choice. Yaesu includes FT991/FTDX. Icom has a CI-V address editor. Do not infer two-way operation from the editor alone. The frequency table matches March 2021. The 22 differences relative to 2018 were already present by September 2020. An accessory can announce an IP address using command 94. Some serial-number replies can still be truncated at a zero byte. The 12-band First Series fixture still has one overlapping triplet. The tested 11-band fixtures preserve all active power settings.

### 9 November 2021 · C V3 · build 15

B and C each have 608 recorded LCD paths. Only SYSTEM INFO changed in the text and highlight comparison. Both have the same CI-V controls, identity classification, power overlap and MAX timer. C changes a countdown load from 1000 to 600 at offset 0x2FAC. [The paired trace](../startup-lab/CAT-29.md#bias-after-a-band-change) now ties this to the Series III bias request after a band change. It falls from about 512 to 312 ms. A repeat on the same band takes about 7 ms on both versions. A new periodic branch at 0x19CAC checks a 2000-tick interval. With the flag at RAM 0x395 set and the temperature byte at 0x30C at least 44, it calls the same signalling helper twice. An isolated test confirmed the 43/44 boundary. Two requests do not establish the number of audible tones. The exact operating mode and SPE's reason remain unconfirmed. No evidence here ties B versus C to a different series.

### 21 September 2022 · A V3 · build 16

Startup converts the tested older hardware codes into a new representation. Returning to November B or C can then show Wrong Firmware. The Series III delay seen in November did not recur in the repeated band test. Compared with C, choosing CAT NONE introduces a warning and confirmation. The other 607 common non-identity LCD paths match. The MAX timer changed from 15000 to 3000 ticks on the 1.3K fixture. See [timer results](limits.csv).

The address editor was already present. Both builds load CI-V from EEPROM 0x80E4 and 0x80E5, with FF meaning DISABLED. Confirming an address writes it before baud selection. In B and C the selected-input check writes a shared enable byte. The September code at 0x18208 writes a flag indexed by input. Both tests used 94h and DISABLED on both inputs. A new test at 0x1709C also checks the Icom address when deciding how to update band state. These observations explain why both CAT profiles matter. They do not establish a complete on-wire radio exchange. See [comparison tests](verify_transition.py) and [EEPROM procedures](procedures.csv).

The SPE bulletin supplied for this project covers standard 1.3K and 1.5K models. It describes the transition to two-way Icom CAT, reconfiguration of both inputs and a power cycle, a three-second steady-carrier limit at MAX, and a downgrade restriction. It specifies DISABLED for a CI-V address when the cable lacks two-way support or its capabilities are uncertain. These are bulletin statements. We did not test the update procedure or identify every intermediate release.

### 19 September 2023 · A V3 · build 17

Two 160 m intervals changed since September 2022. Frequencies 1837–1839 kHz now select row 5 instead of 6. A prior match may therefore come from a different slot. The 2022 identity normalization, CI-V address storage, CAT NONE confirmation and series-specific 4 m row remain. The tested CAT selector still has no polling/passive choice.

### 26 July 2024 · A V3 · build 18

The same CAT and band-layout checks passed. The nominal and hold limits agree with September 2023. No new CAT choice was identified relative to the September 2023 sample. The Icom editor still has an AFh upper bound in the tested route.

### 22 October 2024 · A V3 · build 19

The group ZIP is labelled June 2025. Its image reports October 2024. Only three bytes of the mapped application differed from July A, all in the date string. The 612 non-identity LCD paths matched.

### 15 April 2026 · A V3 · build 1

The tested MAX timer changes level after 3,000 ticks. For applicable Kenwood, Yaesu, Ten-Tec and Elecraft choices the CAT menu offers standard polling or passive Y-mode. The 160 m change previously attributed to this comparison was already present by September 2023. SYSTEM INFO can display the Bluetooth accessory indication. Command 94 still has the binary-length bug.

### 8 June 2026 · A V3 · build 7

The confirmed external change is the serial-number reply length. April gave the UART sender incomplete lengths for 766 of 65,536 synthetic serial values. June gave it complete frames for all values. This can improve accessory identification. Both versions already accept an IP announcement. No new remote frequency setter or CAT bridge was identified. The sub-band table is unchanged from April. The TUNE handler rereads a flag, with identical decisions in the stable-state tests. The First Series power-table overlap remains reproducible.

## Expert 1.5K-FA · standard PK3

### 13 February 2019 · B · build 37

The earliest standard 1.5K-FA application in the collection reached Standby with synthetic identities 15 and 25. The original processors ran together in Startup Lab. SPE-dash settings backup and restore remain unverified for this revision.

**SPE-dash settings.** The July 2019 library passed all seven SPE-dash checks for identities 15 and 25. Separate CAT save samples for both inputs and SET probes on both banks matched July.

The simulated input drive fault cleared OPERATE after 501 ms with bank A COMBINER either off or on. The SWR comparator set the fault flag after 101 ms. A separate software check on the tested identities flagged antenna SWR above 5.00 after 501 consecutive qualifying evaluations with the tuner engaged. These are emulator observations. They do not establish safe drive or physical RF cut-off times.

### 29 July 2019 · A · build 20

Both processors changed since February. All 73 mapped calibration fields retained their EEPROM addresses and fallback values. The same simulated drive fault now cleared OPERATE after 81 ms with COMBINER off and 201 ms with it on. The SWR comparator set the fault flag at 51 ms and OPERATE cleared at 69 ms. The February antenna-specific warning path could not be identified in July.

July CPU2 accepted Icom CI-V transmit-frequency reports (`1C 03`). After the first such report it ignored ordinary `00` and `03` frequency updates in the replay. The preference carried over to input 2. A fresh boot using the same EEPROM restored ordinary reception. February followed ordinary reports throughout. This distinction concerns incoming CAT traffic and does not imply a change to the menu's address editor.

This [message attachment](https://speexpertamps.groups.io/g/main/attachment/8824/0/29_07_19_A.pk3) has 11 bands, a separate BAND DATA interface and direct Icom baud selection. The RX-only page expands with the remote switch. OFF overwrites the 60 m power triplet on input 1 with input 2's 160 m triplet. The May 2021 sample passes this test. Both accepted 2019 series fixtures took 757 ms to request bias when keyed 500 ms after OPERATE, but 7 ms after a 1600 ms settling interval. This is a different effect from the November 2021 PK2 band-change delay.

### 17 April 2020 · A · build 31

Compared with July 2019, 29 P0 and 30 RF entries changed. Revision A already carries the P5/R5 tables seen later on V3. Cold MAX correction fell to seven counts. The drive countdown retained progress through clear intervals of up to 40 simulated ms in the paired test.

**SPE-dash settings.** SPE-dash selected July 2019. The active-page survey and separate CAT and SET samples matched that library's reference build.

### 17 April 2020 · E · build 29

[Detailed 2019–2021 comparison and simulator trials](../startup-lab/PK3-31.md)

The normal drive gap timer fell from 40 in revision A to 2 in E. In a simulated trial with a 3 ms clear interval after 45 active ms, A flagged the fault at 81 ms and E at 129 ms.

The synthetic identity 15 displayed /15s. Identity 25 displayed /8m and Second Series. The seven-page dashboard survey matched July 2019. CPU2 matches April and May 2021 byte for byte. The normal input-power countdown loaded 80 and the separate SWR countdown loaded 50. The LOW, MID and MAX P1 fallback codes were 80, 166 and 230.

### 30 September 2020 · D · build 32

The P3/R3 tables match April E. Cold MAX correction rose to 20 counts and P1 changed from 80/166/230 to 95/175/235. This package shares its bytes with the September PK2.

**SPE-dash settings.** SPE-dash selected May 2021 and the read survey passed. The CONFIG save probes matched July 2019. May 2021 additionally reset an RX setting in these tests.

### 2 December 2020 · C · build 33

The defaults, cold correction and drive timers match September D. This package shares its bytes with the December PK2.

**SPE-dash settings.** As in September, the survey passed with the May 2021 library, but CONFIG saves had different RX side effects.

### 9 April 2021 · B · build 30

The same two identities reached Standby. The dashboard survey matched May 2021. Both countdowns now loaded 100 and the P1 defaults changed to 95, 175 and 235. The CAT NONE improper band switches message is already present here. Neither April image displayed the IP line seen in May. Neither accepted synthetic identities 35, 42, 44 or 46.

### 13 May 2021 · A/15s · build 3

The 2019 power-table overlap was absent in the tested layout. The 22 changes to nominal or hold intervals since 2019, including the correction to the 40 m hold anomaly, were already present in April 2020. Icom leads to baud rate. The Yaesu list includes FT991. BAND DATA is available separately. Command 94 and the IP display path are present. The normal lab fixture changes from MAX after 15,000 ticks. The timer also has another selector-dependent path described below. Menu Lab 1.2 sets the band count before loading the table. Earlier versions could save zeros because the synthetic startup initialized the count too late.

### 1 July 2021 · A · build 21

The tested second-series configuration displays Second Series and /8m. The first fixture displays /15s without a series label. Icom still opens baud directly. The ATU limits match May. This is the last sampled standard PK3 using code 2 for Kenwood.

### 28 September 2021 · A V3 · build 22

SYSTEM INFO distinguishes three hardware series and all retain 11 bands. The Icom CI-V editor and FT991/FTDX appear here. The interface numbers move. The old Kenwood value now selects Yaesu, so both inputs require review. CAT NONE saves immediately in this sample.

### 18 October 2021 · B V3 · build 23

All 607 non-identity LCD paths matched September A. The radio choices, address limits and ATU ranges also matched. The hardware decision now derives model and series flags. January 2024 adds a confirmation for CAT NONE relative to these early V3 builds.

### 24 January 2024 · A V3 · build 2

This is the first available standard PK3 in our later identity format. It can leave October 2021 B unable to identify the unit. The Icom address editor and the FT991/FTDX label are present. The tested MAX timer changes level after 3,000 ticks. As on the 1.3K, 1837–1839 kHz moves from row 6 to 5. The serial reply can still stop at a binary zero. All three simulated series retain separate power-table storage in the tested layouts.

### 29 July 2025 · A V3 · build 36

The P0 and RF defaults, P1 codes, cold MAX correction and accepted identity samples match January 2024. The Icom editor still reaches AFh.

**SPE-dash settings.** SPE-dash selected June 2026 V3. The active-page check passed even though July lacks its polling/passive menu. The sampled CAT choices match January 2024 V3.

### 8 June 2026 · A V3 · build 8

Compared with January 2024, the CAT mode screen offers polling or passive operation for applicable radio families. The Bluetooth indication is present. The serial reply uses the corrected binary length. The frequency ranges are unchanged. This package is byte-identical to build 7, while the model and band-count branches depend on hardware identity.

## Expert 1.5K-FA Taurus · PK4

### 2 May 2024 · A T · build 28

This earlier [Taurus comparison](../startup-lab/TAURUS-DIFF.md) provides our PK4 baseline. The first identity fixture reached Standby. The second displayed Wrong Firmware. The Icom editor reaches AFh. Applicable radios proceed without a cable-choice screen. At 14.050 MHz with the TR0003 sweep the simulated search issued 625 relay configurations including repeats.

### 28 March 2025 · A T · build 34

Compared with May 2024, **58 of 73 defaults changed**. These include 29 P0 and 26 RF entries, current gain 69 to 108, P1 MID 175 to 195 and voltage gain 1010 to 995. P0 index 4 changed from 55/100/160 to 61/91/128. T7 holds 110 through input 20 and reaches 120 by 30, unlike the July 2019 PK3 curve with the same ten-count cold reduction.

**SPE-dash settings.** SPE-dash could not select a library for this Taurus release. The sampled CAT choices match January 2024 standard PK3. The June 2026 Taurus cable selector is absent.

### 29 April 2025 · A T · build 35

CPU1 now accepted both 61 and 62 in the identity trials. CPU2 was byte-identical to March. Calibration remained P7/R7 with curve T7.

**SPE-dash settings.** Neither tested identity selected a library. This release retains the March CAT layout and AFh address limit.

### 8 June 2026 · A T · build 6

Both simulated series still start, as in April 2025. The CAT cable screen offers standard RTX-only or Y-cable operation on applicable radios and the Icom editor extends to BFh. The serial-number reply now preserves binary zeros. The accessory IP display refreshes immediately and a Bluetooth indicator is present. The sampled MAX timer uses 60,000 ticks.

The ATU intervals and 625-transition replay agree with May. Detector scaling and admission of mismatched loads changed. With identical ADC samples the two June series reported SWR 1.40 and 1.19. Use the [corrected detector results](../startup-lab/DETECTOR-29.md) for mismatch comparisons.

## Expert 2K-FA · PK1

### 17 May 2011 · A · build 24

The oldest sample has ten bands without 60 m, three antenna slots per band, and two input tables starting at 0x8001 and 0x8015. SPE appears in the CAT choices. The SET layout includes POWER-SUPPLY FAN and lacks the later COMBINER menu. Input selection is volatile in the cold-start simulation. The two 30-byte tables at 0x809D and 0x80BB survived the patterned OFF test.

### 16 March 2016 · A/3s · build 26

**SPE notes.** The supplied notes describe an Elecraft CAT fix, compatibility improvements and minor corrections. The notes header and embedded suffix disagree. See the [2016 and 2017 study](../startup-lab/EARLY2K.md).

**Replay.** The previous 134-selector table is now 154 entries. The older shared boundaries were replaced by separate integer intervals. The 2011 grid at 0x8001 no longer supplies the expected assignments. With ANT2 previously selected, all three tested upgrades showed ANT1 bypass. Recheck both antenna grids. Yaesu slots 12 and 13 change from FT450/950 and FT2000/9000 to FTxxxx 2007+ and FT991.

### 11 October 2017 · C/3s · build 27

**SPE notes.** The [recovered package](https://www.spetlc.com/images/download/2K-FA/11_10_17_C_3s.zip) describes overcurrent protection and alarm handling improvements. ANT can temporarily suspend an RX-only antenna. SPE cautions about rechecking settings on units coming from very early firmware. The sampled CAT labels and ATU ranges agree with 2016. Startup Lab ran the actual 2017 pair. In the service experiment opening the main calibration editor marked the unit without a confirmation.

### 13 August 2020 · A/3s · build 10

**SPE notes.** The [official archive](https://www.spetlc.com/images/download/2K-FA/13_08_20_A_3s.zip) lists CO1-2 combiner support, the AMB-01 matrix and new Icom antenna-output messages.

**Replay.** Relative to 2017, 45 nominal intervals and 43 hold intervals changed. The 40 m hold anomaly is present. The power-table load overlaps input 1 on 60 m with input 2 on 160 m. A separate sample-buffer write can damage input 2 on 60 m. The steady-power routine reduces MAX to MID. The POWER key handler can change levels with TX set.

### 13 August 2020 · D/3s · build 4

The raw nominal and hold limits match the 2017 sample again. The firmware separates both power tables and moves the sample buffer. It blocks POWER changes during simulated TX. Sustained high readings can now take MAX to MID and then MID to LOW. The MID display ceiling rises from 10,400 to 12,400 internal units. For example, an injected 11,500 now displays 1.1 kW instead of 1.0 kW. This is a display change, with no evidence of increased rated output.

The tuner changes 45 records across ten bands. At 7075 kHz the selector changes from 57 to 58. At 4995–4999 kHz the old lookup matched and the new one does not. In total 281 integer kHz values select a different record and five lose a match. Compare intervals before migrating ATU data. The 512 remote parser tests agreed and the SET screens matched. No intermediate B or C image was available to date the individual fixes.

### 8 June 2026 · A · build 5

The accessory IP and Bluetooth display paths and a complete binary serial reply are now present. The ATU intervals match 2020 D. The timer again arms only at MAX in these tests. The Third Series selector displays that label and uses a different threshold. The other tested selector does not display a series label. Do not infer a physical serial-number cutover for the 2K from the standard 1.3K and 1.5K manuals.

## 1K families

See the [original CPU board and program memory notes](SPE-1K-behavior.md#program-memory). The original **1K-FA** remains a behavioral model based on documentation and STATUS samples. No original image was located.

### 8 June 2026 · A T · build 25

The distributor's **1K Taurus** 08_06_26_A_T.pk5 runs in Startup Lab. Only one build is available. It has the BFh Icom limit, standard/Y-cable selection and 171 ordinary tuning selectors. At 14.050 MHz the observed selector is 94 instead of 74 on the June standard PK2. Seventeen raw hold intervals require further investigation. See the [PK5 lab results](../startup-lab/TAURUS1.md). It contains the 1.0K TAURUS display label. The [separate PK5 study](../../docs/swr-atu/hold/README.md#pk5-reference) tests ATU selection and EEPROM writer calls only. Menu Lab has no firmware-backed 1K profile.

## Power-setting reliability

The [memory tests](memory.csv) trace EEPROM reads into working RAM, then execute OFF in the emulator using three patterns of valid nonzero bytes. A shared stack temporary can be legitimate. The test looks for multiple EEPROM sources in the same persistent RAM destination and separately checks what OFF saves. It excludes stack destinations at or above E000. This samples the startup loaders and power persistence path. It cannot rule out every overlap or asynchronous update.

| Tested layout | Observed shared settings | What to do with a backup |
|---|---|---|
| 2015 and 2018 1.3K, 12 slots | Input 1 slots 11–12 overlap input 2 slots 1–2. Six bytes change at 821E–8223. | Verify 60 m and 4 m against 160 m and 80 m independently. |
| 1.3K September 2020 onward, tested 12-slot fixtures | Input 1 slot 12 shares RAM with input 2 slot 1. Three bytes change at 8221–8223. | Verify 4 m and 160 m. The two sets cannot hold different values in shared RAM. |
| 2019 1.5K A | Three bytes change at 821E–8220. | Check input 1 on 60 m against input 2 on 160 m. |
| 2020 2K A | Input 1 slot 11 overlaps input 2 slot 1. Three bytes change at 821E–8220. | Also check input 2 on 60 m for the separate sample-buffer effect. |
| Remaining default and supported series fixtures | No active power-table mismatch in the patterned tests. | Treat this as a scoped result. It does not mean OFF is read-only. |

The ranges above are hexadecimal firmware EEPROM arguments. The 2018 loader normalizes values above 50 in the tested path. Patterns use 1–49 to avoid confusing normalization with RAM overlap. On smaller models the second input starts at EEPROM 8224 even when only 11 slots are active. Likewise, a bank can save 22 antenna bytes while bank B still starts 24 bytes after bank A. On the 2020 and 2026 2K the two input antenna tables start 22 bytes apart.

**For backups**, preserve an independent original image. The Python CAT/SET prototype now checks profile identity and guards unrelated power bytes in the simulator. Neither CAT/SET backup nor a successful same-RAM reread recovers independent values already lost. Power settings and ATU memories are outside its snapshot. The physical amplifier and the Rust application do not have this virtual EEPROM guard.

## Steady-power tests

[Timer traces](limits.csv) use injected internal readings at the threshold and one unit below. They check LOW, MID and MAX at initialization, the exact elapsed interval and the following tick. The table reports the first level change for sustained readings in one eligible screen state. Output actions are stubbed where needed. Ticks are firmware clock counts, not independently timed seconds. The thresholds are internal measurement values, not recommended RF operating limits.

| Firmware | Trigger value | Interval in ticks | Starting levels that reduce |
|---|---:|---:|---|
| 1.3K 2018 C | 11000 | 15000 | MAX |
| 1.3K 2021 B and C | 11000 | 15000 or 60000 | MAX |
| Standard 1.3K September 2022, April/June 2026 and 1.5K January 2024/June 2026 | 10500 | 3000 | MAX |
| 1.5K May 2021 | 11000 | 15000 or 480000 | MAX |
| 1.5K Taurus June 2026 | 10500 | 60000 | MAX |
| 2K 2020 A | 12000 | 3000 | MAX |
| 2K 2020 D | 11200 | 3000 | MAX and MID |
| 2K June 2026 | 12000 or 16000 | 3000 | MAX |

The alternate 2021 intervals come from synthetic branch tests. The November image uses the longer interval with a separate model flag set. The May image uses it for selector values 25 and 26. Neither establishes the physical configuration of an owner's amplifier. The June 2K Third Series path uses 16000. The other tested state uses 12000. All tested transitions occur after the endpoint.

## Evidence and open questions

The [firmware index](SPE-firmware-index.csv) identifies the 38 Menu Lab inputs. For the original 11 profiles, the [changes between sampled releases](frequency-changes.csv) list every affected range. The [ATU table](atu-bands.csv) gives the model-specific records. The [EEPROM procedures](procedures.csv) and [DISPLAY tests](SPE-DISPLAY-tests.csv) cover menu behavior. The bundled atlas uses a single capture context per profile and can show a different band count. Use live simulated screens when series matters. A graph capture can omit unsupported transitions, including INPUT on DISPLAY SETTINGS.

The [29-build index](../startup-lab/firmware-index-29.csv) extends the Menu Lab archive. The [EEPROM recovery primer](../startup-lab/CAT-29.md#spe-recovery-primer) is separate. It reports 06_08_18_A/primer and contains only CPU1 pages. We still lack the normal 21_09_22_A_V3 standard PK3, intermediate 2K revisions and additional Taurus releases. The [owners' group](https://speexpertamps.groups.io/g/main/files) requires a signed-in member session. Preserve the original package, model, release shown on SYSTEM INFO, hardware series, source and SHA-256 when contributing evidence. Do not infer installation compatibility from a filename, an archive listing or successful emulation.
