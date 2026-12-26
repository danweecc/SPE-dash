# Virtual update and wrong-version tests

[What happens when older applications see migrated EEPROM data](DOWNGRADE.md)

[Simulated dual firmware uploads, interrupted writes and recovery trials](UPLOAD.md)

**0.8.0** — [25-build PA and calibration study](PA.md) · [Recovery prerequisites and virtual EEPROM editing](RECOVERY.md). New 256 KiB snapshots and automatic pre-install and pre-edit checkpoints. Earlier results below predate bank correction.

[Power sequencing and CPU resets](MOTHERBOARD.md) in 0.7.0 exercise application startup only. Bootloader recovery is still unverified.

**Offline only.** The experiment answers what both applications do if the specified pages arrive intact. It cannot establish that the real updater accepts the package, that the processor starts from reset or that an interrupted installation is recoverable. No separate bootloader image was identified in the available files. No amplifier connection is needed or used.

## Repeat an experiment

Launch Start.cmd with your own June 2026 V3 PK2 and wait for Standby. Save a copy of the virtual EEPROM if you want to repeat the exact starting conditions. Choose **Flash → Install virtual package** and select a second catalogued package. This keeps the current virtual EEPROM, writes the two simulated flash memories, verifies the application bytes and starts fresh CPU contexts. Watch the LCD and press SET. Reinstall the June package to compare. Restart retains EEPROM. Restart with blank EEPROM deliberately discards it and retains the selected package. Closing loses in-memory changes. Each test in startup.csv started independently.

![November 2021 firmware on the June fixture](wrong.png)

For headless tests, supply your own files. The two-path comparison starts the old pair for 1900 ticks unless you supply a 262144-byte or legacy 65536-byte snapshot with --eeprom. It prints JSON with the LCD samples, SPI, interrupt and EEPROM counters. --identity takes a decimal or hex byte. --peer substitutes the second processor's image at execution only. Neither option changes a package.

```powershell
$jun = "08_06_26_A_V3.pk2"
$nov = "09_11_21_C_V3.pk2"
python flash_test.py $jun
python compare_flash.py $jun $nov
python compare_flash.py $jun $jun --peer $nov
python compare_flash.py $jun $jun --identity 0
python test_install.py $jun $nov
```

The audit accepts structurally matching files. Execution requires a known digest from builds-lab.json. Filenames alone do not identify the code. June V3 PK2 and PK3 are byte-identical, giving 24 unique packages for 25 labels. The GUI test checks June Standby, November Wrong Firmware and June SET again. This last step is a fresh simulated placement. It does not test downgrade authorization.

## Where writes go

The reference is [Microchip PIC32MX3XX/4XX family data sheet, Figure 4-6](https://ww1.microchip.com/downloads/en/DeviceDoc/61143h.pdf#page=49). The simulator assumes a 512 KiB part per CPU. Neither exact board part nor resident loader location was confirmed. Each processor has its own physical address space.

| Area | Inclusive physical range on that chip | June V3 result |
|---|---|---|
| Main program flash | 0x1D000000–0x1D07FFFF | First 35 pages through 0x1D022FFF |
| Peer program flash | 0x1D000000–0x1D07FFFF | First 7 pages through 0x1D006FFF |
| Boot flash on each | 0x1FC00000–0x1FC02FEF | Synthetic check pattern unchanged |
| Configuration on each | 0x1FC02FF0–0x1FC02FFF | Synthetic check pattern unchanged |

flash.py checks the .PK1 header, page sums, terminator, total payload sum and page sequence. It models peer records starting at 64 and main records starting at zero, each as a 4096-byte page indexed relative to its processor. It checks capacity and optional reserved half-open regions before erase. Programming requires aligned words and cannot set cleared bits without an erase. Application readbacks, untouched tails and boot patterns are checked separately. See [placement.csv](placement.csv) and [30 negative checks](faults.json).

**Page zero is overwritten on both chips.** The first page contains data including vector stubs despite erased padding. Any resident code in the rewritten program pages would be lost unless supplied again. A loader entirely above those pages or in dedicated boot flash would survive these modeled writes. This separation is enforced by the simulator. The check patterns cannot reveal other writes made by a real loader. All 25 inputs fit this map, spanning 22–36 main pages and 6–7 peer pages.

## Interrupted April to June update

The simulator starts with April V3 and sets both local words at program offset 0x17F4 to zero to represent update entry. It replays the June records in file order. [interruptions.csv](interruptions.csv) compares both full target spans after every erase and program. The two releases have identical peer images. Physical erase order, timing and additional validity checks remain unknown.

**At 67 of the 83 boundaries before the final program operation both words already read 0xFFFFFFFF while at least one target image was incomplete.** Erasing main page 1 at record 9 removes the last zero marker. The 84th observation matches both targets. These are boundary counts, not failure probabilities. Checking the markers alone cannot certify completion. No interrupted image was assumed bootable. There is no evidence here that a real loader relies on those words alone.

## What ran

The harness starts each application at +0x1000 from the verified readback with CPU emulation substitutions in separate execution copies. It maps the remaining program bytes read-only, including any previous image tail. Guest flash or reset requests stop the run. The harness skips loader entry, transfer, acceptance, configuration fuses, watchdog recovery and reset vector execution.

[Startup matrix](startup.csv) uses zero-based package IDs in placement.csv order. Each June-to row uses the same initialized June 1.3K fixture with EEPROM 0x009C = 41 decimal (0x29). The harness samples the LCD at ticks 1550, 1800 and 2100, requests the remote display, sends SET at 2360 and samples again at 2670. Each run-*.json holds four screens. A tilde can represent a custom LCD cell.

* All 25 pairs generated SPI and interrupts and returned a 371-byte LCD response with valid header and checksum. Thirteen displayed SETUP OPTIONS. Twelve showed Wrong Firmware (IDs 0, 3, 6, 9, 12–15 and 20–23). Five of these (9, 12–14, 20) logged four virtual EEPROM byte writes each. A write need not change the value. Do not treat the warning as a read-only state.
* The June 2K PK1 opened SET on this fixture. The January 2024 PK3 showed 1.3K. Neither the extension nor a functioning screen establishes board compatibility.
* Nine extra cases ran through the same probe. April to June opened SET. June accepted identity bytes 42, 43 and 45 while zero produced Wrong Firmware. Substituting each of four peers also allowed SET.
* [Peer functional tests](peer-probes.csv) use the June main. Original June, November 2021 PK2, June 2K, June Taurus and 2011 2K peers all passed the PTT press/release sequence for both inputs. Only original June and Taurus produced the expected 0x140037AA and 20 m indication within the same 14250 kHz ICOM test. UART mapping, timing and configuration differences could explain a miss. The peer RAM temperature offset is only established for June.

## Recreate the whole matrix

These batch scripts expect the original Menu Lab research directory with emulator.py, the same ordered first 25 build entries and locally supplied firmware. They overwrite the respective CSV and JSON evidence. The GUI and two-file comparison are standalone.

```powershell
$lab = "path/to/menu-lab"
python flash_test.py --suite $lab
python startup.py $lab
python peer_test.py $lab
```
