# SPE Menu Lab changelog

Menu Lab has its own version, independent of SPE-dash, the protocol revision and the amplifier firmware date. The panel title, VERSION file and command-line version identify the installed code.

## 1.4.0 (2026-12-30)

- Added profiles 25 through 37, including February 2019 standard 1.5K-FA, both early 2K-FA third-series images and 1K Taurus. The [inventory](MENU-PROFILES.md) groups all 38 package labels by model and date. Three labels duplicate other images by SHA-256.
- Rebuilt CAT and SET trees and replayed 23,466 LCD frames. SPE-dash source now includes matching libraries for all profiles, with Taurus identification and separate Icom choices for the 2025 and 2026 menus.
- Expanded the EEPROM study to 1,012 procedures and the DISPLAY study to 1,262 checks. OFF can rewrite power settings on profiles 26, 27, 29, 31 and 37 as well as previously documented versions. See [the firmware guide](FIRMWARE.md).
- Verified both banks or inputs in simulation. The 2016 and 2017 2K profiles return to input 1 on a simulated cold start. Some older 1.5K menus retain an expanded RX page when the remote switch is enabled.
- ATU replay remains limited to profiles 0 through 10. Profile 6 uses a separate temporary RAM seed for manual adjustments. The package contains no vendor firmware.

## 1.3.0 (2026-12-24)

- Add 14 historical CAT and SET profiles, including the 2011 2K and 2015 1.3K. The original 11 retain ATU replay. The original 1K remains a behavioral simulator.
- Add identity migration and LCD identification tests, a November B/C comparison and September 2022 transition tests. Document additional power overlaps.
- Expand stored evidence to 678 EEPROM procedures and 834 DISPLAY cases. The interactive HTML viewer and atlas retain their historical samples.
- Keep private images outside public kits. Use a separate virtual EEPROM file per build and simulated series.

## 1.2.0 (2026-12-24)

- Add a simulated series choice on supported V3 and June 2K profiles, hardware notes and firmware comparisons in FIRMWARE.md.
- Match the default 11-band count to the simulated model and series. Set the May 2021 count before loading settings. Rebuild affected LCD graphs and EEPROM traces. The 2018 profile retains 12 slots.
- Add offline power-table overlap and timer tests. The lab intentionally reproduces firmware side effects. The separate backup prototype guards unrelated power bytes.
- Keep old virtual images separate. Recheck antenna, CAT and power settings after moving from a prior lab. Existing bytes are never silently migrated.

## 1.1.0 (2026-12-22)

- Add an offline ATU browser for all 11 firmware profiles with simulated CAT frequency selection, both banks or 2K inputs, six synthetic antenna positions and 154 independent sub-bands.
- Decode L/C masks and Lo/Hi, exercise coarse and fine MANUAL TUNE keys, and simulate TX and the SWR check through the firmware SAVE handler.
- Export profile-specific ATU records, preview optimized differential restores and apply verified changes to virtual EEPROM. Compare before and after values and retain byte-level audits.
- Keep the existing virtual EEPROM format. The 1K-FA behavioral models remain unchanged.

## 1.0.1 (2026-12-19)

### Virtual EEPROM fixes

- Reload both antenna assignment tables on reset and when reopening a saved image across all 11 firmware profiles. This also supplies the opposite table when TUN ANT or RX ANT saves both.
- Initialize the missing band count for the May 2021 1.5K-FA profile (13_05_21_A.pk3). The emulator uses 12 table positions inferred from related builds. ANTENNA SAVE now records 24 byte requests.
- Add disk persistence tests for distinct assignments in both banks or inputs. Refresh the 303 EEPROM comparisons, LCD evidence, interactive viewer and 379 DISPLAY and shutdown checks.

### Upgrading

The virtual EEPROM format is unchanged. Extract into a fresh folder and supply your matching firmware locally. Keep a backup of existing images. The fix reloads stored assignments but cannot recover bytes overwritten by a previous save. The 1K-FA behavioral models are unchanged.

## 1.0.0 (2026-12-19)

First numbered release. Earlier copies named SPE-menu-lab.zip had no reliable version identifier.

### Changes since the last unversioned package

- Display the release number in the panel title and with the --version option.
- Support firmware-free startup with the Series II/III behavioral model. Load individual supported firmware files from a local firmware folder or use the existing reference archive.
- Publish the simulator as a standalone SPE-dash tool. Keep local firmware, saved models and EEPROM files out of the public package.
- Build versioned ZIP files with SHA-256 checksums and refuse to replace an existing release.

### Features carried forward

- Two behavioral 1K-FA profiles with STATUS decoding, 212 reconstructed examples and 541 synthetic test frames.
- Firmware replay for 11 builds covering 1.3K-FA, 1.5K-FA, Taurus and 2K-FA. Includes 6,876 LCD reference frames.
- Virtual EEPROM snapshots, same-value and restored-write detection, 303 comparison procedures and 379 DISPLAY and exit tests.
- OFF, BAND down/up, ANT and OPERATE controls on the firmware panel. OFF can save pending edits.

### Compatibility

Existing virtual EEPROM and 1K model files retain their formats. Extract into a fresh folder. No hardware or SPE-dash runtime connection is required. The 1K models cannot establish physical EEPROM behavior.
