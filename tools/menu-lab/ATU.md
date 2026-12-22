# ATU memory lab

This tool runs offline. It shares the selected panel's virtual EEPROM and uses a separate emulated CPU. It opens no serial port. A recognized firmware file is required. The 1K-FA behavioral models have no ATU firmware handlers.

## Try an experiment

1. Run `python panel.py`, choose a firmware profile and select **Temporary** for a disposable experiment. To keep changes, select **New EEPROM** or **Open EEPROM** before opening the ATU window.
2. Select **ATU memory…**. Choose Bank B or Input 2, ANT6 and 60 m. Enter **5487** in the simulated CAT field and press Enter. Selector 275 should be highlighted at 0x1D039. Frequencies are integer kHz. The field invokes the firmware frequency routine directly. It does not parse radio serial packets.
3. Choose **Mark before** and **Export ATU** to a new JSON file. This exports all 1,848 stored records including zeros. A zero cannot distinguish an unused slot from a saved zero match.
4. Try **L +10**, **C +50** and **Hi**. Working values show the nominal inductance, capacitance, binary masks and number of set bits. Selecting another row, changing a filter, marking, recalling or closing discards pending edits.
5. With **Virtual TX** unchecked, press **TUNE / SAVE**. Expect no writes and a recall of the previous values. Repeat the edits with virtual TX checked and the simulated reading at zero. The firmware should save three bytes. **Compare** lists the changes across all scopes. The main panel's **Export audit** also includes the adjustment key codes and actual byte requests.
6. Select **Import & simulate** and open the original backup. Review the record differences, close the preview and choose whether to apply them. Choosing No leaves the current virtual EEPROM unchanged. After applying, compare against the baseline. Import the same file again to check that unchanged records are skipped.

Normal TUNE / SAVE affects the selected virtual EEPROM immediately. Apply after a simulation also updates its file if attached. Use a copy when experimenting. The browser does not update the main panel's working RAM. Reset that panel to reload the image after closing the browser.

## What the test represents

- The two scopes are banks A and B on 1.3K, 1.5K and Taurus, or inputs 1 and 2 on 2K. Synthetic RAM assignments expose ANT1–6 without changing stored switch, CAT or SET settings. Actual installed antennas and enabled bands may differ.
- The browser enters MANUAL TUNE and uses snapshots. It selects a frequency, checks the index and selector, supplies an assignment and calls firmware recall. On banked models it restores the edit flag from the manual snapshot after recall. This substitutes for part of the normal menu loop. Readouts are decoded working RAM and stored records, independent of the LCD refresh loop.
- Virtual TX supplies a simulated peripheral notification for the selected input at SAVE time. The SWR field supplies the firmware's comparison value in hundredths, so 150 means 1.50 and zero represents a zero reading. Four profiles lack that local check and disable the field. This is not an RF circuit, ADC or relay timing simulation. Firmware acceptance cannot establish physical match quality or whether zero-drive saving works on real equipment.
- Import uses a separate scratch image, virtual TX and zero reading regardless of the manual controls. For each changed record the planner searches the shortest sequences of ±1, ±5 and ±10 for L and ±1, ±10 and ±50 for C, including endpoint saturation. It selects Lo or Hi when needed. Each key runs the firmware handler. TUNE must write the expected three addresses and values, then the record must recall correctly. The full image is compared against the recorded writes before applying. Cancellation discards the batch. A persistent image modified externally must be reopened.
- ATU JSON uses format `SPE-ATU-1`, the current EEPROM profile metadata and a records array. Each row contains six integers in order — zero-based scope, antenna 1–6, selector, L 0–127, C 0–1023, side 0 for Lo or 1 for Hi. Import accepts a nonempty subset of unique slots for the identical firmware profile. Missing slots stay unchanged. Unknown bits, duplicate slots and incompatible profiles are rejected.
- The CSV includes the firmware-specific frequency limits. The browser uses only independent rows. The extra 65–74.999 MHz row on some builds shares selector 133 or is unavailable. Selector 256–275 covers 60 m. Never infer a selector from the table index alone.

## Reproduce

Run from the kit directory with matching firmware in the normal local location.

    python verify_atu.py
    python verify_atu.py --full
    python test_atu_panel.py

The quick test samples slots and checks all interval endpoints. The full test uses deterministic random source and target values in every independent slot, verifies a reopened image byte for byte including unrelated storage, recalls each record on a new CPU and checks that repeating the restore needs no writes. Tests use temporary images. The Tk test exercises the browser and both import decisions. Check how many profiles were available before interpreting results.
