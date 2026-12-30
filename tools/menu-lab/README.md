# SPE Expert offline menu lab

See [VERSION](VERSION) and [CHANGELOG.md](CHANGELOG.md) for the installed version and release history. The desktop title and both CLI programs support version identification. The emulator runs separately from the SPE-dash application.

Start with the [chronological profile list](MENU-PROFILES.md) to match your file. Set `SPE_MENU_FIRMWARE` to an existing local firmware directory to reuse it across installations. The simulator checks file digests. All results describe simulated menu behaviour. Hardware thresholds and levels are theoretical estimates and have not been qualified on physical amplifiers.

## Firmware changes and hardware series

Read [the model-by-model changelog](FIRMWARE.md) before comparing backups. The panel offers simulated hardware series for supported models. Each choice has its own temporary image. Use separate disk files for different series. The model and date alone do not identify the simulated band layout.

Run `python emulator.py --build 7 --series 1 --keys cc` to inspect the simulated SYSTEM INFO screen. Compare with `--series 3`. The menu lab uses synthetic selectors and does not test firmware installation. Run `python verify_memory.py` and `python verify_limits.py` with the matching images installed to regenerate the audit CSVs on stdout.

Run `python verify_identity.py` for serial identification and isolated startup migration tests. Run `python verify_transition.py` for the November 2021 and September 2022 comparisons. Profiles 11–37 support CAT, SET and virtual EEPROM. See [the hardware guide](FIRMWARE.md) for scope and limitations.

## ATU memory lab

Select one of the original profiles 0–10 and open **ATU memory…** to browse stored matches, experiment with MANUAL TUNE or simulate a differential restore. See [the ATU guide](ATU.md) for synthetic inputs, validation limits and examples. Requires a recognized local firmware image.

## Quick start

From a checkout, open tools/menu-lab. From a versioned ZIP, open its extracted directory. Run these commands there.

    python one_k.py --version
    python -m pip install -r requirements.txt
    python panel.py

The public tools package contains no amplifier firmware. Both 1K-FA behavioral models, the recorded comparisons and the menu atlas work without firmware. Open the local HTML files in a browser. For firmware replay, create a folder named firmware here and put an exact matching .pk1, .pk2, .pk3, .pk4 or .pk5 file directly inside it. See [the filename and hash index](SPE-firmware-index.csv). Alternatively, keep an existing private SPE-firmware-reference.zip next to panel.py. A loose image takes precedence. Only select builds for which you have the matching package. The panel starts on the later 1K behavioral profile when build 7 is unavailable.

The original SPE-EEPROM.html viewer contains 303 interactive comparisons. The expanded procedures.csv and evidence.zip cover 1,012 procedures across 38 profiles. SPE-EEPROM.md describes the findings, CI-V firmware generations and the virtual storage controls. The desktop panel starts with a temporary EEPROM per build. Select New EEPROM to persist changes across sessions. Reset reloads the current image, including both antenna tables. In virtual mode a TUN ANT or RX ANT save can rewrite both tables, even when only one bank is being edited. Keep a backup before experimenting. Mark before and Compare isolate an experiment. Export audit before replacing an image.

Open SPE-menu-atlas.html in a browser for the firmware trees and screen examples. No installation, serial port, server or amplifier is required. The reference markdown explains how to interpret the rows, scope, restoration and SAVE hazards.

## Run the actual event handlers

Extract this outer kit to a new directory and open a terminal there. Use Python 3.10 or newer with Tk and Unicorn. The tests used Windows Python 3.12 and Unicorn 2.1.4. On macOS or Linux the command may be python3.

    python -m pip install -r requirements.txt
    python panel.py

Select a release. The panel initializes a synthetic standby context using three simulated CAT events. Try CAT for the report, or SET and the two arrow buttons. A tick denotes a checked value. The inverse area is focus. Reset creates a fresh virtual machine. Bank B is an optional synthetic startup setting where available. Export LCD writes the current 371-byte example. No program in this kit opens a serial port. The application never runs a firmware installer. Firmware runs only as emulated MIPS instructions in memory.

## Command line

    python emulator.py --list
    python emulator.py --build 7 --keys "s>>s" --out samples
    python emulator.py --build 6 --keys "s>>s>s"
    python emulator.py --build 5
    python verify_events.py
    python verify_graph.py
    python verify_eeprom.py results
    python emulator.py --build 7 --eeprom trial.json --keys "s<s" --report first.json

The CLI starts at the simulated event loop entry. Type s for SET, c for CAT, d for DISPLAY, i for INPUT, > or < for arrows, l or L for L− or L+, k or C for C− or C+, and t for TUNE. Lowercase r resets and q quits. Use --bank-b with a supported package to start on bank B. Export directories must be new. These examples run only in the offline tool. They are not serial instructions.

## Evidence and limitations

Each build is hash-checked against builds.json. The application pages are mapped at the PIC32 flash address. Execution starts at a recovered key dispatcher and stops at a main-loop boundary. The LCD packet builder runs after each event. The original atlas and default CLI use stubbed storage. The panel and CLI with --eeprom or --report run selected configuration loaders and emulate reads and writes. The older atlas may show peripheral stalls resolved by virtual mode. Synthetic RAM initialization is listed per package. A missing call cannot exclude a write. STORING DATA can remain on screen until Reset. A failed virtual key restores its previous snapshot.

The first two panel choices are behavioral models for the original 1K-FA Series I and Series II/III. Press CAT and Inspect to see settings from both inputs. See SPE-1K-behavior.md for the independent STATUS decoder, model files and sample captures. The 212 static examples remain available below the log. No 1K firmware is required or included. Its model commits provide no physical EEPROM evidence.

Firmware keys include x for OFF, - and + for BAND down and up, a for ANT and o for OPERATE. OFF saves pending settings. Use Reset to start a new simulated session after shutdown. See the DISPLAY table near the start of SPE-menu-reference.md and SPE-DISPLAY-tests.csv. Run python verify_display.py new-display.csv to reproduce the separate 1,262-case study. The original 303-case EEPROM viewer remains a separate test set.

## Reproduction

The graph files are offline reference traces for builds 0–37. Each frames entry contains a replay string, LCD hex and focused text. A leading B denotes a bank B seed, not a key. Action entries map a starting label and one event to a page result, focus and monitored call count. The table describes the reference branch, not every possible combination of values. verify_graph.py replays stored paths against the images using shared prefixes, checks byte equality and checks counts. verify_events.py exercises two inputs, CAT cycles, BEEP restoration, bank B, top-level EXIT and selected CI-V paths. graph.py can regenerate one trace with e.g. python graph.py 7 in a disposable copy. The atlas embeds a static copy of the published traces.

## Making a release

Run python verify_1k.py and python test_selector.py for the behavioral models and available profiles. The full firmware suites use 38 menu profiles. The ATU suite uses the original 11. Update VERSION and add a dated heading to CHANGELOG.md for every release. Use a patch increment for fixes, minor for compatible features and major for incompatible changes. Keep old ZIPs and checksums.

    python package_lab.py dist

The public build uses an explicit file list. The optional --local-firmware path to a matching 38-image reference ZIP produces a separate private local kit. Never publish the local kit. Save personal model files, traces and EEPROM images outside the checkout. The packager will not overwrite a versioned ZIP or checksum.

Keep firmware separate from any public distribution. Matching binaries under two model names do not imply that the hardware is interchangeable. This kit does not provide flashing or service procedures.
