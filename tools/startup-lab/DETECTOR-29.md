# Antenna SWR, calibration and CAT across 29 application packages

[Detector and guard matrix](detector-29.csv) · [High mismatch experiments](detector-loads.csv) · [TR0003 search](search-29.csv) · [Calibration](selector-29.csv) · [CAT](cat-cable-29.csv) · [Startup compatibility](DOWNGRADE.md)

All tests ran offline. The evidence covers 29 filenames, 28 distinct packages and 59 paired startup fixtures. Some fixtures are representative IDs and others use the default or erased identity. This is not an inventory of every board revision. The software formulas are verified against application code. The analog transfer curves are still synthetic.

## Detector conversion

CPU1 takes two samples per averaging window. For each envelope it shifts the sum right once, multiplies by the percentage below and divides by 100 using integer truncation. Let F and R be the compensated forward and reverse envelopes. Below F=21 the result is zero. Otherwise the output in hundredths is floor(100 × (F + R) / (F − R)) when F exceeds R, or 9999 when it does not. The value is stored as a halfword. The alternate June series-1 OPERATE path clamps to 549. R uses AN3. F normally uses AN2.

| Build IDs | OPERATE clear F / R % | OPERATE set F / R % |
|---|---|---|
| 9, 11 early PK2 | 100 / 100 | 100 / 100 |
| 24, 26 early PK1 | 150 / 100 | 150 / 100 |
| 4, 5, 10, 27 later PK1 | 135 / 100 | 150 / 100 |
| 6 June PK4 series 1 | 165 / 70 | 163 / 70 using AN0 for F |
| 6 June PK4 series 2 and 25 PK5 fixture | 100 / 33 | 100 / 33 |
| Other tested builds including 28 May PK4 | 100 / 108 | 100 / 111 |

**Correction to the first Taurus comparison.** The June substitution at 16768–1676C depends on series 1 and OPERATE (03C0). Tuning enable is 03BF. The original TUNE trial had OPERATE clear. Its low reading came from applying the older generic stimulus to very different forward and reverse gain factors. The former model also reversed the 108 and 111 cases.

The audit locates the conversion and guard from their instruction patterns, finds the ADC buffer using distinct tagged values and replays the original conversion with the first sample in the accumulators and the second in the buffer. All 1,298 comparisons matched across 59 fixtures, two OPERATE states and 11 input vectors. Five further modeled loads per state are recorded in the matrix. The isolated tests use steady samples. They do not characterize transient coupling, component tolerances, saturation on a physical board or detector settling.

The updated plant inverts the gain factors to synthesize a representable pair of 10-bit counts for the desired magnitude of the reflection coefficient. It limits forward scale where needed to leave reverse headroom. The alternate path uses the existing AN0 count, so high drive can still clip AN3. The bench shows the actual CPU1 antenna reading beside the raw ADC inputs. The firmware computes all guard decisions. No SWR RAM value is forced in normal simulation.

## Search and protection

The audit starts each CPU1 tuner at its own entry with paired boot RAM and records its comparison result at 349, 350, 499 and 500 hundredths. Equality rejects. The CSV gives the measured limit per identity. The identity used at boot matters even for identical application bytes. For example IDs 7 and 8 share the same package digest. First-series fixtures used 350 while second and third used 500. All six PK1 fixtures used 350. The June PK4 fixtures used 500 and May PK4 used 350. These are entry comparisons, separate from the PA protection state machines.

| 14.050 MHz resistance | May PK4 | June PK4, both series |
|---|---|---|
| 150 Ω | 161 transitions | 161 transitions |
| 200 Ω | State 12, no writes | State 9, 289 transitions, three writes |
| 300 Ω | State 12, no writes | State 12, no writes |

At 300 Ω all three now read 6.02. The earlier generic run had June proceeding. The new result validates a controlled SWR stimulus, not real equipment limits. On the measured TR0003 point 82.81448 + j27.41153 Ω, 28 labels followed the same ordered 625-transition path. The 2011 2K used PTT first and completed 321 transitions. See [the search analysis](SEARCH-14050.md). A state-9 exit alone does not establish a good match.

## Calibration at startup

The P1 MAX probe samples the selector immediately after the EEPROM read and at two seconds. There are 53 non-PK1 cases. The six PK1 builds use the relay supply model. All raw MAX cells were erased. 37 boots selected 230, 15 selected 235 and one selected 220. The sampled byte differed later in 26 cases, including two early fixed-default builds where the sampled location is simply the loaded value. The conditional loader can choose 245 in isolation. No tested cold start selected it. The inspector now predicts the cold-start fallback rather than using a later RAM snapshot to reconstruct earlier conditions. Accepted EEPROM values retain precedence. Re-entry after startup remains a separate case. The [73-field Taurus comparison](taurus-fallbacks.csv) shows build differences without establishing the engineering reason for them.

## CPU2 CAT polling

The paired menu test chose Kenwood on both inputs and observed UART traffic for 2.2 seconds before supplying FA00014050000; on the corresponding CPU2 port. All 68 cases returned 14050 kHz to CPU1 via SPI2 report 140036E2 or 180036E2. Standard polling produced nine IF; requests in each of 56 trials. The ten passive trials and the two 2011 PK1 trials produced none in that window.

Five labels expose the tested toggle. IDs 1, 7 and 8 say CAT MODE. IDs 6 and 25 say CAT CABLE TYPE. For this selection the menu saves 01 or 81 at 8029 / 8044. CPU1 sends 840301FF or 840381FF on input 1 and 880301FF or 880381FF on input 2. CPU2 extracts bit 15 at 224C / 2310 and stores it separately at 2258 / 231C. The checks at 49E8 / 4BA0 skip polling when the bit is set. The receive path remains active. These results concern Kenwood mode, without assuming the same handling for CI-V, other radio types or the remote USB protocol.

## Reproduction

Use the native backend from [Performance](PERFORMANCE.md). From this directory pass the original Menu Lab directory containing the first 25 packages, June PK5, 2016 PK1, 2017 PK1 and May PK4 in that order. Use an empty private directory for RAM captures. Only synthetic EEPROMs were used. Keep any snapshots private. The scripts below regenerate the corresponding results. Use new CSV filenames where needed.

~~~powershell
$env:SPE_FAST = "native"
$packages = @($menuLab, $pk5, $early2016, $early2017, $may)
python detector_fixtures.py @packages $private
python antenna_audit.py @packages $private detector-29.csv
python selector_capture.py @packages $private selector-29.csv
python cat_cable_audit.py @packages cat-cable-29.csv
python startup_migration.py @packages .
python taurus_loads.py $may $june detector-loads.csv
python search_builds.py $menuLab $pk5 $early2016 $early2017 fresh-search.csv $may
python -m unittest test_antenna_detector
~~~

Use --legacy on taurus_loads.py only to reproduce the original generic stimulus. The tests read the committed tables without requiring firmware.
