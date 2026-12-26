# Virtual firmware upload trials

[Startup results](upload-startup.csv) · [Every simulated cut](upload-cuts.csv) · [Placement assumptions](FLASH.md) · [Hardware recovery limitations](RECOVERY.md)

The [virtual loader](virtual_loader.py) tests an independent host recovery design. **We have no SPE bootloader image.** The loader is a Python model, with real application execution in Startup Lab after verified placement. The host keeps the update state and a checkpoint in RAM throughout each experiment, including simulated loss of power to the PIC32s. Closing the host loses both. No serial, USB, ICSP, real reset vector, loader admission, downgrade or physical flash timing is exercised. The test does not establish a recovery path for an amplifier.

## Try a pair of catalogued packages

Run from the Startup Lab source directory with its dependencies and private local files. The package paths are read only. This command does not use the GUI or modify its EEPROM. Use ordinary file paths for the packages.

~~~powershell
$old = "22_10_24_A_V3.pk2"
$new = "08_06_26_A_V3.pk2"
python try_upload.py $old $new
python try_upload.py $old $new --cut 2 1 half
python try_upload.py $old $new --cut 1 0 erase
python try_upload.py $old $new --cut 1 12 half --restore
~~~

The arguments after --cut select CPU 1 or 2, a zero-based local page and the point immediately after erase, half-page programming or full programming (erase, half, program). The default retry starts over on the partial flash. Adding --restore instead recovers the original pair and EEPROM from the host and starts that pair. A failed startup health check triggers a separate checkpoint recovery trial. Exit status reports the first boot, even if recovery succeeds. The catalogue identifies byte-identical packages by the first matching profile. A known hash enables simulation only. It says nothing about model compatibility.

## What is being tested

1. Run the old pair for 1900 simulated ms to initialize the 256 KiB virtual EEPROM. Snapshot both full program memories, boot guard patterns, original package and EEPROM before marking either chip.
2. Program in package order, CPU2 then CPU1. Each of the 42 June pages has 4096 bytes. The midpoint is a deliberately chosen interruption point. Actual physical write granularity is unknown.
3. While pending, block application launch even after the last write. Commit after checking every page, both complete target spans, erased marker words at offset 0x17F4, preserved tails, boot guards and unchanged EEPROM. A retry repeats both images. A host restore replaces both program memories and EEPROM. Damage to the boot guard prevents recovery in this model.
4. Start at the application entry points from the verified readbacks without installing again. Observe interrupts, active traffic in each direction, the checksummed 371-byte remote LCD reply and SETUP OPTIONS through 2670 simulated ms. Reject Wrong Firmware or execution faults. This is a startup smoke test, with no PA or tuning qualification.

## Results on the virtual 1.3K fixture

| Trial | Result |
|---|---|
| April 2026 → June 2026 | Passed. The peer image is identical. |
| October 2024 → June 2026 | Passed. Both images differ. |
| October → June with a cut halfway through CPU2 page 1, after CPU1 page 0 erase or halfway through CPU1 page 12 | All three full retries passed startup. |
| Restore after the CPU1 page 12 cut | October started successfully. |
| June → 09_11_21_B_V3.pk2 | LCD replied with Wrong Firmware. Host restoration started June. |
| October → June with application SPI disconnected | LCD and SET worked and 3837 exchange attempts were counted, but both active counts were zero. The health check failed. With SPI restored and the checkpoint loaded, October passed. |

All ten observed application starts retained identity 41 decimal and showed zero logged EEPROM writes in this interval. This does not generalize to other packages or later operation.

For each source version, [the cut sweep](upload_cuts.py) branches after each of two marker writes and three points per page, giving 128 snapshots. It uses a patterned EEPROM to detect replacement. On all 256 branches the model blocked premature launch, verified a complete retry and independently restored the original snapshot. **202 of 256** had both marker words erased despite incomplete target bytes. These are deliberately selected boundaries, not failure probabilities. Only the selected trials above actually executed applications. Separate tests cover corrupted and truncated inputs, stale writers, a failed page readback, EEPROM restoration and damaged boot guards.

To regenerate the tables, supply the private Menu Lab directory containing emulator.py and its firmware library. Both commands overwrite their respective CSV in the current directory.

~~~powershell
python upload_cuts.py MENU_LAB_DIRECTORY
python upload_trials.py MENU_LAB_DIRECTORY
~~~
