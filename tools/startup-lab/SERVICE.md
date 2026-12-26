# Hidden settings, resets and PA response

> [!WARNING]
> [Undocumented functions and hidden menus](UNDOCUMENTED.md) can leave persistent service flags or change calibration immediately. Accepting the warning alone can mark the unit. Use recorded screens or disposable virtual copies only.

Startup Lab 0.10.0 · 25 application pairs · offline experiment

[Access and live edits](service-access.csv) · [Exact reset write sets](service-reset.csv) · [LCD and write history](service-steps.csv) · [Overdrive edges](observer-edges.csv) · [Calibration loader and limits](PROTECTION.md)

For the later cold-start marker tests, separate timer editor and inspector, see [Calibration and hidden settings](CALIBRATION.md).

## Which reset table applies

The original reset trials below left 009C erased on the seven standard pk3 builds. With a 1.5K virtual identity all seven skipped 80B1, 8116–8117 and 812E–812F, as also seen on Taurus. The [model-specific reset ranges](boot-summary.csv) and [paired controls](POWER-UP-KEYS.md#reset-ranges-and-model-identity) distinguish this profile effect from the timing of the reset chord.

## What a reset means

**The ordinary factory reset preserved the tested calibration but destroyed tuning memories on 24 of the 25 images.** The same LCD wording can accompany a different operation. A hidden log maintenance path can rewrite calibration from live RAM even when the ordinary reset leaves it untouched. A factory reset cannot substitute for a complete unit-specific backup.

These are laboratory observations of applications executing on two virtual PIC32s per package. No physical connection, loader execution, real EEPROM acquisition or equipment change was involved. The 1K-FA is outside the sample. Identical June standard V3 pk2 and pk3 application bytes count as two packages. The tested board IDs and EEPROM values are synthetic. The records show software decisions, not the legal effect of a warning or the electrical consequences of a command.

The key descriptions below identify **virtual matrix stimuli** for reproducibility. Use disposable EEPROM copies. The firmware itself warns of loss of warranty. No real-unit procedure is recommended.

### Ordinary factory reset

In the initial STANDBY screen the virtual INPUT and OFF contacts were held simultaneously for 1,250 lab ticks. All 25 displayed RESTORING FACTORY DEFAULTS. For June standard V3 the scanner returns A0, the low six bits become event 120 hex and the dispatcher requires page zero at +18F88. At +18FAC it selects the message. The code calls the byte writer and later fills 512 pages of 64 bytes twice at +19200 and +1922C. These are application offsets relative to 9D000000. Hex addresses below are logical EEPROM byte offsets with inclusive ends.

* **First run.** Start with erased memory and selected sentinels, boot to tick 1950, record each transport write including equal-value writes, sample after the chord and again at tick 6100. Boot a new pair with the resulting memory for 1950 ticks.
* **Second run.** Start again, seed the actual model's service marker where applicable, then fill every cell in the first reset write set with 55 hex after startup. Repeat the operation, extending observation to tick 7400. Compare all 262,144 bytes before starting a fresh pair. Every target ended at FF. No byte outside that set changed. Both runs touched the same unique addresses. See [patterned trials](service-verify.jsonl) and [original trials](service-pair.jsonl). The fresh pair is a simulated power cycle, independent of the LCD's STORING DATA indication.
* **24 packages from 2015 onward.** Both 10000–17FFF and 18000–1FFFF were completely filled with FF, including tuning records, gaps and reserved space. Scope interpretation depends on firmware. These are not necessarily two user-selectable banks. The 20000 sentinel survived. Also erased were selected low settings bytes and model-specific assignment tables, not the whole low EEPROM. Use the CSV to avoid rounding across gaps.
* **17_05_11_A.pk1.** Only 59 unique addresses were erased, at 0000–0003, 8001–8029, 802D, 8040–8044, 8048, 805B–805E and 80DA–80DC. Sentinels at 8100, 10000, 18000 and 20000 survived. This does not prove that this older application uses the newer tuning format or that all surviving data will be recalled.
* **After reboot.** 31_07_18_C_15s.pk2, 29_07_19_A.pk3, 30_09_20_D.pk2, 02_12_20_C.pk2 and 09_03_21_A.pk2 wrote 00C0–00C3 without changing their values. The other twenty had no additional observed EEPROM writes in the reboot window. Initial startup writes are tabulated separately.

For example, the June standard V3 reset touched 65,628 unique bytes. Outside 10000–1FFFF it wrote 0000–0003, 002C, 003E, 0040, 0042, 0044, 0046, 00B2–00B3, 8029, 802D, 8040–8044, 8048, 805B–805E, 80A6–80B1, 80DB–80DC, 80E2–80E7 and 8100–812F. Taurus leaves gaps at 8116–8117 and 812E–812F and stops at 80B0 in the preceding table. June 2K instead touches **00B1–00B2**, 809D–80A7 and 8100–812B among other fields. Do not confuse 00B1 with 80B1, or interpret 80A3 as a supply trim on 2K.

### Hidden settings

From OPERATE receive, the virtual DISPLAY and C+ contacts were held together for 1180 ticks. June V3 produces key 95 hex and event 115 hex. The low key byte 15 hex indexes the page handlers for pages 15 and 16 hex. The entry branches at +14378 and +146E8 compare the loaded marker with FF. The prompt at +113D4 sets page 1E hex. The saved return page determines which panel opens. The page dispatch and the key code are separate quantities.

| Packages | Erased-marker behavior | Persistent byte |
|---|---|---|
| Standard smaller models from 2018 and Taurus | Warranty prompt | 00B1 |
| Both August 2020 2K revisions | Warranty prompt | 00AD |
| June 2026 2K | Warranty prompt | 00B0 |
| 2011 2K and 2015 1.3K | Direct POWER_IN SETUP | No equivalent acceptance write observed |

The prompt initially showed NO. Moving right to YES and pressing SET selected it without writing. Moving right again to SAVE and pressing SET wrote 01 at the indicated address on all 23 prompted images. June +12554 writes that byte, +12558 sets a separate volatile permission flag. A preloaded 01 admitted the editor without the prompt in a new run. Ordinary reset preserved the marker. A marker is not a calibration value. The observed behavior of FF and 01 does not classify every possible corrupt marker.

Calibration changes take effect at the key press. **There is no deferred SAVE protecting these edits.** The [access table](service-access.csv) lists every tested destination, including blank cells where no store occurred. Tests used the default band and power level, so the addresses are examples of indexed fields. See [the loader study](PROTECTION.md#factory-calibration) for defaults, clamps, signed current encoding and voltage scale.

The smaller units showed POWER_IN SETUP and MUL. L+ incremented the first code and right incremented the detector multiplier. DISPLAY toggled to I_PA, where L+ changed the signed offset and right changed the multiplier. For example, June V3 wrote 8061, 8082, 80A1 and 80A2 respectively. Starting instead on the second operating screen (DISPLAY before entering), L+ raised the selected PSU code and right incremented the voltage multiplier in 80DD–80DE. The single-step 1007 → 1008 test rewrote both bytes even though only the low byte changed. OPERATE returned the tested editors to standby. [First screen](service-controls.jsonl) · [Second screen](service-volts.jsonl).

On all four **2K** builds C+ raised POWER_IN (806B in this test), right changed its multiplier (8089), L+ changed the current offset (809B) and BAND+ changed the current multiplier (809C). The later 2K voltage panel used BAND+ for 80DD–80DE. The 2011 image did not show that editor. In the longer sequence that included an extra C+ edit before leaving and re-entering OPERATE, the same final BAND+ produced no voltage write even though the later builds displayed the voltage field. The cause is unresolved. Treat a visible field as insufficient evidence that an edit was accepted. Compare [BAND+ trials](service-band.jsonl) and [mixed trials](service-mixed.jsonl). The short and long sequences differ in elapsed time as well as the edit. These are separate fresh runs.

### Other operations that look similar

* **SET → DISPLAY → INPUT.** With the display defaults prompt visible, this action wrote only 7FFF and 8000 in all 25 trials. The decimal values were 16 and 113 on Taurus and the three later 2K builds, 16 and 108 elsewhere. The normal factory reset left both locations untouched. [Display captures](service-display.jsonl).
* **July 2018 only in this sample.** A separate STANDBY trial with virtual OFF and C− produced the identical reset message and erased 805F–807F, the 33 power codes, without the normal bank erase. Event 121 hex branches at +13C1C to +14180. The three stores starting at +141BC cover 11 entries each. All 33 were preloaded with distinct non-FF values. The other 24 trials had no writes during the chord observation. [Alternate trials](service-alt.jsonl).
* **Alarm log maintenance.** In 23 builds with a bulk calibration writer, the harness seeded the RAM page byte directly from the adjacent dispatch check, then applied virtual OFF and ANT. A later [key-only comparison](CALIBRATION.md#what-clears-the-service-marker) reached this page through SET on all 23 virtual boards and confirmed the marker change after a fresh boot. The displayed TUNE + OPERATE clear-history command preserved the marker. All 23 displayed ERASING EEPROM LOG or ERASING LOG EEPROM. June event 122 hex checks page 13 hex at +18DF4 and the bulk call at +18EAC runs **inside this path**. Page 1D hex is a separate operating-time path. The older suggestion that this call belonged to ordinary defaults is superseded.
* **Effect on stored trims.** The log path wrote FF over the observed service marker and serialized runtime calibration. Valid sentinels can be rewritten unchanged. Erased cells can become numeric defaults. June standard V3 writes 805F–80A0 plus 80A3–80A5. Later 2K writes 805F–809A. Taurus skips unused positions, and 2018 has no three-byte P1 write in this helper. Inspect [log details](service-log.jsonl) for actual before/after values, low-address housekeeping and reboot writes. The 2011 and 2015 runs were boot-only controls for this test. No conclusion about an equivalent log action is implied.
* **Initialization is independent.** The experiments deliberately cleared 80DF and 80E0. Nonzero flags can initiate writes at startup even when the reset itself bypasses the current trim. A stored out-of-range value may also be replaced only in RAM and later written back by maintenance. Preserve the complete device-specific image, not just visible settings or the calibration spans. See [recovery prerequisites](RECOVERY.md).

## Reproduction

From this directory, use the same configured Menu Lab library as the earlier study. The library and all firmware are external. Run `python service.py PATH_TO_MENU_LAB` or supply one or more case names after the path. Run pair before verify. Cases entry and accept differ at SAVE. Controls and volts start with seeded acceptance. Log uses the guard calibration map. Then run `python observer_runs.py PATH_TO_MENU_LAB` and `python service_summary.py`. Only the last command and `python test_observer.py` work without firmware. JSON line order follows the manifest. Time restarts on a fresh pair. The CSV lists unique spans separately from raw store counts. The low-address detail dictionary contains changes below 8100 only. Full-space write and change ranges include upper addresses. The LCD separator is | and ~ represents non-text glyphs.

## Heat and monitor tab

Open RF & I/O and choose **Heat / monitor**. Both features start off. Use **Observe** to start a new passive comparison without changing any input. Export before stopping. Export events saves the last 512 transitions, with ADC snapshots, times and CPU1 image hash. A change in ADC alone does not create an event. Start after boot for comparable results. **Start / reset heat** separately claims temperature ADCs, resetting the model to ambient. Release sensors restores the captured values until the next active producer updates them.

The four simulated thermal masses are PA, sink, combiner and supply. A first-order fan follows the existing plant cooling signal or the peer command proxy with a half-second time constant. Sensor lag is 1.5 accelerated seconds. PA and sink exchange heat at 18 W/K. RF loss comes from simulated DC input less RF output, or from RF power and assumed efficiency. Extra PA watts are continuous test heat, including in standby. The 2K combiner uses 3% of output and the supply uses 9% of DC input as illustrative heat sources. Supply temperature is telemetry only. CPU1 AN5 receives the PA sensor, with peer AN0 and AN8 used for sink and combiner on 2K. Forced temperature faults take precedence. Coefficients, heat capacities, ADC conversion and mapping are hypotheses. Standard June V3 pk2 and pk3 use one shared thermal preset because their application hashes coincide. Thermal acceleration does not accelerate firmware timers.

**Independent comparison.** Reference receives only time, requested PTT, two active-low pins and six ADC counts. It has no processor handles and cannot change the amplifier state. It predicts a thermal cap with hysteresis, sustained drive and qualified SWR pin trips, a zero-forward current condition and a 2K combiner limit. It uses default timers and simplified input qualification. It does not reproduce every selector, slope test, detector conversion, fan failure, latching or recovery path. The observer separately reads CPU1 fault, TX and OPERATE state, level, K7 and bias. It flags command overlaps, release more than 32 ticks after PTT drops, bias or OPERATE continuing 350 or 600 ticks after a predicted trip, and power above the cap for over 500 ticks. These tolerances are review heuristics. A flag is not a physical fault diagnosis.

**Overdrive experiment.** At tick 2650 while keyed, RA14 was asserted low and kept there through 4200. All 25 applications posted mask 02 and released bias and OPERATE. In 24 builds K7 fell before the bias command released. The gap was 0.5 tick in six runs, 9 in thirteen, 10.5 in two and 11 in three. On 2011 2K, TX and K7 were still asserted with PTT held at the end, even though bias and OPERATE had cleared. The difference from normal release is observable at the chosen half-tick sampling interval. Command order is not a measurement of relay travel, analogue inhibit or RF energy. [Captured events](observer-runs.jsonl) · [Per-build times from injection](observer-edges.csv).

Run the observer separately from the stimulus if checking for observer effects. The pairing trials exercised the drive path with accelerated heat, and the firmware-free tests check fan response, hysteresis, timing flags, release and UI controls. Other reference decisions remain predictions until independently exercised.
