# Recovery before any hardware experiment

**Hardware work remains on hold.** This lab only simulates the application pair. It has no physical EEPROM, USB programmer or bootloader readout implementation. It cannot certify that any amplifier is recoverable.

## Required order

1. Inventory the exact board, serial number, hardware series, MCU markings, external memories and documented read interfaces. Confirm each memory map independently. The eight logical EEPROM banks used by the simulator do not establish physical capacity.
2. Before any programming, obtain two independent, complete read-only acquisitions using a verified existing read path. Cover both CPUs individually, including whole program flash, boot flash, configuration words and IDs. Include the complete external EEPROM, factory trims, user configuration, ATU memories and any additional nonvolatile devices on that board. Document overlaps, unreadable parts and immutable fields. A delivered package only supplies portions of program flash.
3. Preserve the two reads unmodified with device identifiers, firmware names, address ranges, read tool versions and timestamps. Retain a second offline copy and the comparison report. Review any differences, including live counters. Keep unit-specific data private.
4. Demonstrate on an independent fixture that both CPUs can be restored from outside the applications after interrupted programming, loss of the peer and failed boot. Verify the restored images, device-specific calibration and boot behavior. Neither an identical file hash nor a simulated boot proves a physical restore path.
5. Only after this evidence exists should a hardware experiment be reconsidered. Any future upload package should include independent readout and recovery tooling and check for an existing verified pre-write backup. A dumper in the application being tested cannot preserve bytes overwritten during its own installation.

If read access is protected, missing or uncertain, record an incomplete backup and stop. No destructive read-unlock operations. A running application dump alone cannot cover inaccessible regions. No experiment on the sole CPU board.

## File-only checks

Copy [recovery-template.json](recovery-template.json) to a private folder. Enter actual model details, source of the memory map, locations, byte counts and two raw files per region. Add rows for any additional memories. The template deliberately contains no assumed sizes. Run

~~~text
python recovery_check.py path/to/inventory.json
~~~

Missing, wrong-size, mismatching, reused, all-zero or all-FF files trigger review. The checker prints SHA-256 values for matching pairs. It cannot establish read provenance, inventory completeness or restorability. The hardware restore field always remains false. No automatic programming follows.

## Virtual settings access in 0.8.0

Use **Memory** with EEPROM selected. Read a five-digit hex offset from 00000 through 3FFFF. **Save copy** exports all 262144 virtual bytes. Pause before editing. **Write paused** previews changed bytes. **Preview toggle** changes only one mask at 00001, based on the [earlier Menu Lab study](https://github.com/danweecc/SPE-dash/blob/main/docs/eeprom-study/README.md). BEEP is 02, START 04 and temperature units 08. These are toggle masks, not universal on/off values. This is a lab experiment. The bit assignments have not been confirmed for every hardware series. Erased FF is rejected by the toggle tool.

The panel saves a full verified pre-edit copy under ~/SPE-Startup-Lab/checkpoints, checks for stale data, changes only the requested range and compares the full image. **Restart** reloads settings into firmware RAM. Running with stale RAM or issuing OFF first may overwrite edits. Verify again after startup and shutdown. **Load EEPROM** restarts on a chosen snapshot. Save the current image before loading a different one or explicitly selecting blank EEPROM. Firmware writes during execution remain unconstrained for research. The panel also checkpoints before a retained virtual package install.

Compare two full snapshots locally with

~~~text
python ee_audit.py before.eep after.eep
~~~

All changed offsets are reported. Highlighted areas are a partial watch list. Preserve every unknown byte. Old 64 KiB lab dumps import into the low 64 KiB with the remainder erased. Earlier address aliasing cannot be undone. Do not use those dumps as complete evidence.

## Future USB or COM design

Provide separate read-only inventory, complete export, named setting read and transactional setting update operations. Bind each write to an identified model, board series, firmware schema and current image digest. Preview all dependent changes. Refuse unknown mappings, active TX, tuning, conflicting front-panel input and stale state. Commit through the same validation and state synchronization used by the firmware, then re-read both the configuration and persistent storage. Preserve neighboring bits and report changes after restart. A raw service interface should be separate from routine settings. Exclude identity, calibration, protection and boot regions from ordinary restores. Never copy unit-specific trims from another unit. These are design requirements for a future implementation. No corresponding stock serial commands are assumed.
