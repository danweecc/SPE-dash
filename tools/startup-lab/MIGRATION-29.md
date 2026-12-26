# EEPROM migration, hardware series and interrupted updates

[One row per path](migration-summary.csv) · [Four-stage evidence](migration-29.csv) · [Series and PA](migration-series.csv) · [Recovery](migration-recovery.csv) · [Identity matrix](HARDWARE-CYCLES.md)

**Keep this experiment offline.** No amplifier, real USB updater or resident bootloader was involved. A successful application start cannot establish electrical compatibility or a viable rollback. The original 1K-FA is outside the PIC32 suite. PK5 is the 1K Taurus.

## What survived a cold start?

We ran both original PIC32 applications on 29 package labels (28 distinct packages), with the older application's synthetic EEPROM retained through older → newer → older → newer. The 344 same-family cross-version paths include series that cannot start one of the applications. There are also 83 same-release controls. Series 1 for PK5 denotes the sole fixture. Same-day letters are ordered alphabetically. S means Standby and W means Wrong Firmware.

| Model | Version pairs × series | Both first starts S | Kenwood still works on both inputs | Both now YAESU | Older rejected after both started |
|---|---:|---:|---:|---:|---:|
| 1.3K | 234 | 180 | 100 | 80 | 78 |
| 1.5K | 63 | 48 | 24 | 24 | 24 |
| 2K | 45 | 45 | 45 | 0 | 0 |
| 1.5K Taurus | 2 | 1 | 1 | 0 | 0 |
| Total | 344 | 274 | 170 | 104 | 102 |

The last column overlaps the two CAT columns. There were 172 SSSS, 102 SSWS, 56 WSWS, nine WWWW and five SWSW. On **all 427 paths** the two newer snapshots matched across 262,144 bytes, sampled panel text, CAT results and monitored ATU reads. No downgrade or re-upgrade stage introduced another net change. The 102 SSWS cases remain incompatible on the return leg.

* **Stored settings.** The only net changes at any cold start were at 0x9C (standard hardware representation), 0xBE–BF and 0xC7–C8 (erased pairs initialized to zero). There were also same-value writes including 0xC0–C3. No cold-start write touched the seeded CAT, antenna grids, calibration region or ATU records. Wrong Firmware can still write EEPROM. A byte comparison alone misses those writes.
* **CAT interpretation.** Each source used its own [menu-saved Kenwood blocks](cat-cable-29.csv), assembled from separate input captures. After snapshotting we sent a Kenwood FA report at 14.050 MHz on input 1, selected input 2 and sent 7.100 MHz there. We sampled each corresponding RAM frequency. Both LCDs said YAESU and both readings stayed zero in the 104 affected paired upgrades. Including 52 sources that could not start, there were 156 such destination cases. Direct controls with the destination's own records worked on all 74 accepted fixtures.
* **Where CAT changes.** In the available 1.3K collection the boundary falls between 09_03_21_A and 09_11_21_B_V3. On the 1.5K it falls between 01_07_21_A and 28_09_21_A_V3. This predates the September 2022 identity migration. Among the 104 failures, 50 could still start the older application and 54 could not. Store the radio name and per-input options, select them again using the destination menus and verify actual reports. This test does not establish migration of other radios, baud rates or Icom CI-V options.
* **Calibration.** The inspector compared mapped live RAM against stored values at Standby, omitting aliases without a defined prediction. In 31 paired upgrades from the 2015 PK2, previously unpopulated LOW reductions read as zero in RAM. In 15 from the 2011 PK1, erased voltage gain read as 1006. Those cells stayed erased. No other differences were reported in the accepted paired upgrades. Values accepted by software may still be inappropriate for a board.
* **Initialization exception.** [Separate controls](migration-init.csv) armed both initialization flags on 83 disposable fixtures. All except the three 2011 PK1 fixtures cleared both and changed timer trim from 3 to 1. Of these 80, 59 changed the current offset from −3 to −1 and 21 wrote −3 back unchanged. All nine rejected starts wrote calibration in this experiment. Never assume a failed startup preserves factory data. The normal matrix used cleared flags.

## Which tuning memory is used?

The fixture fills all 1,848 three-byte records in the [Menu Lab reference layout](../menu-lab/atu-bands.csv) with distinct nonzero patterns across two scopes, six antennas and 154 selectors. Every record survived all 1,708 stage comparisons. These are storage checks. They do not prove that each firmware exposes or recalls every reference slot.

[ANT2 trials](migration-ant2.csv) used one assigned antenna, permissive receive masks and uncached boots across 71 adjacent series transitions plus the PK5 control. On all three 2011 → 2016 PK1 paths, the assignment changed from ANT2 to **1b** (ANT1 bypass) and the target made no upper-memory read in the window. Returning to 2011 restored ANT2. The 2011 grid starts at 0x8001, later fixtures use 0x8100. The primary test also showed 1b for all 15 upgrades from 2011. Preserve both input grids by band and slot, including bypass and receive policy.

At 14.050 MHz the 2011 PK1 ANT2 trial read 0x108DB (selector 73), later native PK1 trials read 0x108DE (74), and the PK5 control read 0x1091A (94). A different address can represent the same frequency. The main PK1 fixture deliberately includes receive policy that can suppress reads. A blank read list does not mean an erased tuner. Compare actual frequency, antenna, bank or input and capacitor side before considering a transfer.

## Recovery boundary

[Instruction replay](migration-handoff.csv) tested each package's update handoff in isolated CPU windows. CPU1 queued a request and waited 500 firmware counts. CPU2 rejected a one-bit altered request in this probe. The accepted path had a further 1,000-count wait on the five PK1 builds from 2016 onward and no such wait in the other 24. Both processors requested a zero marker write at their own program-flash offset 0x17F4 and still requested reset with a simulated error return. Helper calls and time were modeled. This establishes neither a completed write nor what executes after reset.

[Independent host simulation](migration-recovery.csv) exercised both directions for each adjacent release and one PK5 reinstall. Across 49 transfers and 5,852 cut points the virtual host blocked launch, successfully retried from each partial state and independently restored its checkpoint. At 4,596 cuts both marker words were erased, yet **4,482** of those still lacked at least one complete target payload. Marker state is insufficient as a commit test in this model. This count describes the modeled write order and cut points, not a real failure probability.

The host retained its checkpoint and target package. Its boot areas are synthetic sentinels. The test never executes an SPE resident loader or demonstrates independent rescue with a dead CPU, lost host state or failed update. See [recovery prerequisites](RECOVERY.md) and [virtual upload design](UPLOAD.md). Hardware tests remain on hold.
## What OFF changes

[Shutdown evidence](migration-off.csv) covers a separate 72-path adjacent suite with power sequencing enabled. At each Standby boot we pressed virtual OFF and retained the resulting image. At Wrong Firmware we recorded the state without an OFF press. All 250 Standby stages generated writes and reached virtual power-down. Net OFF changes occurred on 63 initial and 18 upgrade stages, none on downgrade or re-upgrade. The two post-newer snapshots matched in all 72 cases. No upper-memory ATU byte changed.

On the accepted 2015 → 2018 PK2 path, OFF in 2018 committed the eleven LOW reductions at 0x80A6–B0 from erased to zero. The previous RAM fallback became persistent. The 2011 PK1 saved a repeating pattern at 0x809D–D8 where a different family can have calibration. Do not interpret offsets without a model and release. OFF also normalized other lower-memory fields. The CSV separates startup differences from subsequent OFF differences and counts OFF writes including same-value stores. These tests did not exercise menu edits, factory reset, every SET choice, fault logs, or newly saved matches.

## Hardware-series behaviour

[Series runs](migration-series.csv) cover 83 source-native fixtures including nine rejected starts. We selected input 2 then input 1, issued the same frequency reports, entered OPERATE, waited 500 simulated ms and keyed virtual PTT. At 180 ms we supplied ADC counts 111, 22, 155, 43. At 630 ms we sampled the antenna detector. Where RF1 was low we asserted the modeled SWR alarm line and observed the next 200 ms for RF1 going high. RF1 is a digital bias request in the model. All delays are simulator time with 0.5 ms sampling.

* [Longer observation](migration-delay.csv) confirmed 1.3K 09_11_21_B_V3 Series III requested bias at 512.5–513 ms and C at 312.5–313 ms. Series I and II took 6.5–7 ms. The difference persisted with no RF ADC stimulus and a longer OPERATE settling interval. This test establishes timing, not the cause or a physical relay delay.
* The 1.5K July 2019 Series I and II took 757 ms when keyed 500 ms after OPERATE, but only 7 ms when keyed after 1,600 ms. A blank in the original 630 ms observation window here is a late event. The two were excluded from the alarm injection.
* The same stimulus yielded antenna SWR 1.40 and 1.19 respectively on the two June 2026 PK4 series. Both sampled P0/P1 at 129/85. Within each accepted build the sampled pot codes agreed across series. PK1 produced no P1 in this test. Codes reflect synthetic trims, power level and temperature. See [detector formulas and comparison thresholds](DETECTOR-29.md).
* 50 of 72 injected alarm cases raised RF1 within 200 ms. The 22 without an observed edge comprised all 18 PK1 cases and four early PK2 cases (2015 and 2018). The simulated pin mapping, input amplitude, application path and time window limit this result. It cannot establish missing hardware protection. This is one digital trip stimulus, not a sweep of analog protection limits. No real RF was applied.

## Reproduction and interpretation

From the source checkout run the following in tools/startup-lab with local private packages. Use the same six arguments on each run. The first directory is the Menu Lab installation that resolves the original 25 images. The last argument is an existing output directory. Use the lab directory for the bundled report tests. The scripts replace their own CSV outputs.

~~~powershell
$inputs = @($menuLab, $june2026PK5, $march2016PK1, $october2017PK1, $may2024PK4, ".")
python migration29.py @inputs
python migration_ant2.py @inputs
python migration_off.py @inputs
python migration_series.py @inputs
python migration_delay.py @inputs
python migration_handoff.py @inputs
python migration_recovery.py @inputs
python test_migration29.py
~~~

The primary script reused 454 distinct starts keyed by build ID and full input bytes. The 1,708 rows represent logical stages. Its snapshot precedes any CAT probes or key presses. The separate antenna and OFF paths run uncached. The path summary uses unpaired when either of the first two starts failed. The 29 labels include the identical June V3 PK2/PK3 payloads. Results depend on the simulated board, not a physical inventory of series. Scripts use synthetic values only and require normal Python assertions. The offline checks can run from the saved CSVs without the packages.

For backup design, retain original raw snapshots privately with a source profile, alongside decoded settings. Compare both inputs, active antennas, bypass and tuning addresses after a change. Verify again after shutdown and restart. Treat unknown fields, missing series support or unverified protection and calibration as unresolved. A reliable physical restore still requires a separately demonstrated recovery path.
