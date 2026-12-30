# SPE Expert • Virtual EEPROM and read-only menu tests

Open **SPE-EEPROM.html** for a step-by-step comparison. Start with build 7 and repeat-SET-exit. Select the final SET event to see 16 requests for exactly the values already present. Compare DISPLAY-down-up, where two writes also produce a matching image but the byte changes in between. For raw evidence, procedures.csv indexes the build and test folders in evidence.zip. Each folder contains audit.json and numbered 371-byte LCD packets. A load event has no packet.

## What qualifies for an inspection

The HTML viewer retains the original 303 comparisons. Of 1,012 controlled procedures in the expanded CSV, 444 issued no observed writes, 210 issued only same-value writes, 38 changed and restored bytes and 320 ended with different bytes. These counts describe the selected experiments. They do not measure the probability of a safe exit.

| Procedure | Observation | Consequence |
|---|---|---|
| CAT report cycle, SET browse then DISPLAY, CAT selector EXIT, DISPLAY settings SET quit | No observed EEPROM writes in the tested starting states across all 38 profiles | Candidates for further read-only validation. Check the actual page, focus, input and return screen each time. |
| SET top-level EXIT | 5 to 16 byte requests on a repeat EXIT across 38 profiles | Exclude from zero-write inspection. Even a clean repeat called the writer. |
| CONFIG SAVE and TEMP/FANS SAVE where tested | Same-value writes after baseline preparation | Restoring values before SAVE can preserve data while still writing. |
| BEEP toggle then DISPLAY | No write. Reopening SET shows On. Reload before saving returns Off. Later SET EXIT saves On at byte 00001, changing 00 to 02 in this fixture. | DISPLAY can leave an edit in RAM. A later operation can commit it. |
| DISPLAY light down then up | 07FFF changes from 08 to 07 and back to 08 | Two immediate writes. A snapshot comparison alone misses them. |
| Antenna SAVE on 13_05_21_A.pk3 | 24 same-value byte requests on the unchanged grid | Exclude from zero-write inspection. Version 1.0.0 lacked the synthetic band count. |
| CAT NONE on 09_11_21_B_V3.pk2 | 118 byte requests on selection | No confirmation barrier on this path. |
| CAT NONE on builds 1, 2, 6, 7 and 8 | Confirmation appears. NO then SAVE produced no monitored write. YES then SAVE issued 118 requests. | Identify the actual confirmation screen before acting. |

A first EXIT may normalize a synthetic setting. For example build 7 changes 080E2 from 00 to 3F. This does not establish that a configured amplifier will change the same byte. The initial-SET-exit case uses the starting seed. All other cases use independent copies after one virtual SET EXIT and a fresh load. No setup writes are mixed into those comparisons.

## ICOM and the 21_09_22 change

The release boundary comes from the SPE notice supplied with this investigation. The notice applies to 1.3K and 1.5K and describes two-way ICOM CAT beginning with 21_09_22. It calls for re-entering both inputs after that upgrade and restarting afterward. SPE advises DISABLED without a two-way cable or when uncertain. This migration is outside any read-only inspection. A virtual reset does not perform this migration.

| Package indices | ICOM selection in the synthetic test | Interpretation |
|---|---|---|
| 3, 9, 11–14, 20, 21, 29–33, 37 | Earlier 1.3K and 1.5K images go to baud selection | No intermediate address editor on this route |
| 0, 15, 22, 23 | Early V3 firmware has the CI-V editor and DISABLED | Predates the notice. The editor cannot establish two-way behavior. |
| 1, 2, 7, 8, 16–19, 36 | 2022–2026 1.3K / 1.5K samples have the editor | In the two-way generation identified by SPE |
| 6, 25, 28, 34, 35 | Taurus profiles have the editor | Tested separately. No inference about the physical cable |
| 4, 5, 10, 24, 26, 27 | 2011 to 2026 2K go to baud selection | Do not apply the 1.3K date rule to 2K |

The menu executes each package's own handlers. No date rule inserts or hides a screen. Build 16 is the September 2022 1.3K release. See [the comparison](FIRMWARE.md) for the input-specific flag checks. The simulator does not model ICOM serial traffic, cable detection or carrier timing. The original 1K has a separate behavioral simulation without firmware-backed EEPROM tests.

On all 13 editor builds the virtual byte for input 1 is 080E4 and input 2 uses 080E5. Tests saved 01h on one input and DISABLED on the other and reopened the same file to verify both. INPUT inside the editor selects DISABLED. SET writes FF immediately and advances to baud selection. The initial synthetic 00h is distinct from DISABLED. Decrementing 01h produced DISABLED, so reversing an arrow cannot be relied on to restore 00h. Previewing 01h then pressing DISPLAY before confirmation reopened at 00h. Confirming 01h, reloading and confirming it again generated two requests, the second a same-value write. The baud-confirm test includes the earlier address write where applicable. These are emulated addresses, with no serial address access implied.

## Reproduce and compare

Extract the versioned kit. Supply matching local firmware as described in README.md for firmware tests. From the extracted directory run the following commands with Python 3.10 or later.

    python -m pip install -r requirements.txt
    python panel.py

Select the exact firmware and choose **New EEPROM** for a fresh file or **Open EEPROM** for a previous run. **Temporary** starts a new memory-only image. The active image stays attached to its build during the session. Changing images replaces that build's current audit, so export it first. Files save automatically on successful changes. Use one process per image.

1. Navigate to a known starting point. **Mark before** starts a new comparison without changing working RAM or saved bytes.
2. Perform the procedure and choose **Compare**. This shows requests, transitions and every net byte difference in hex.
3. Use **Reset** to discard volatile state and reload the image. Reopen the page and compare the displayed values. Reset also runs three CAT events in the panel.
4. Choose **Export audit** with a new filename to preserve both snapshots, event order, reads, write sites, old and requested values, LCD text and focus. Marking again clears the comparison history.

For a repeatable build 7 example use new filenames for the image and reports.

    python emulator.py --build 7 --eeprom trial.json --keys "s<s" --report first.json
    python emulator.py --build 7 --eeprom trial.json --keys "s<s" --report repeat.json
    python emulator.py --build 7 --eeprom trial.json --keys "s>>ssisrs>>ss" --report disabled.json
    python verify_eeprom.py new-results

In virtual mode m marks a baseline, ? prints the comparison, r reloads and q exits. The CLI starts at the dispatcher. Use --out with a new directory to preserve the raw screens. With --report alone storage is temporary. With neither flag the CLI preserves the original trace mode. See README.md for the key legend.

## Model boundaries

Images are sparse JSON, bound to package index, filename and SHA-256. Missing bytes mean synthetic zero. The display seed sets 07FFF, 08000, 08001 and 08002 to 08, 6E, 6E and 08 respectively. These are reproducible test values, not factory dumps. JSON byte values are decimal. Addresses are hexadecimal. Source code in eeprom.py identifies the three configuration readers and the additional antenna reader per build. The latter runs for both banks or inputs on each virtual load. For 13_05_21_A.pk3 the emulator seeds RAM 0x1A2 with 12 table positions inferred from related builds. The RAM seed supplies startup context and the working display pair is restored separately. The optional bank B override is synthetic.

At the monitored writer, A0 supplies the logical address and the low byte of A1 supplies data. The aligned fill routine at writer + FC hex expands into 64 byte requests. The reader at writer + 218 hex returns a byte through the A1 pointer. The model assumes success. Unaligned fills are rejected. A failed key rolls back that event in memory, with attempted operations retained in the incomplete audit. Earlier completed keys remain committed. The before and after snapshots count net differences. The ordered log counts each request even if the file contents stay identical.

These are isolated key handlers with selected configuration readers, synthetic peripheral state and a bounded execution interval. They omit full boot, background work, power-loss behavior, real EEPROM wear, hardware interlocks and physical button timing. A single DISPLAY event does not establish long-press behavior. Zero observed writes is necessary evidence for a zero-write route and cannot certify a physical amplifier. Treat an unexpected screen, changed input, unresolved event or unverified SAVE as a reason to stop automatic navigation. This tool has no serial connection or SPE-dash integration.
