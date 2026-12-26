# Can an older application run after an upgrade?

[EEPROM migration, OFF saves and recovery across 29 builds](MIGRATION-29.md) · [Per-pair results](migration-summary.csv)

[29-build hardware compatibility and re-upgrade study](HARDWARE-CYCLES.md) · [Offline interactive matrix](hardware-view.html)

**The emulator reproduces an application-level incompatibility. Real bootloader acceptance remains unknown.** There is no need to assume that the resident loader was replaced to explain the observed LCD message. The SPE bulletin for the standard 1.3K and 1.5K warns against downgrading after 21 September 2022.

## What the experiment isolates

[Paired results](startup-migration.csv) · [Package inventory](package-map-29.csv) · [Replay](startup_migration.py)

Each trial boots both older applications with a disposable virtual EEPROM, boots the newer pair with the resulting state, then boots the original pair again with the newer state. The simulator starts at the application entry. It never executes an SPE bootloader. The program images are the original unmodified packages. All 262,144 EEPROM bytes are compared between the first two settled snapshots. A count of one is a net difference, not a count of write operations.

| Older application | New application | Hardware series | Final older LCD |
|---|---|---|---|
| 1.3K November 2021 B and C | September 2022 A | I, II, III | Wrong Firmware, 6/6 |
| 1.3K November 2021 C | June 2026 A | I, II, III | Wrong Firmware, 3/3 |
| 1.5K October 2021 B | January 2024 A and June 2026 A | I, II, III | Wrong Firmware, 6/6 |
| Taurus May 2024 | Taurus June 2026 | First | Standby, 1/1 |

All 15 standard trials reached Standby on the first two boots. Exactly one byte differed, the hardware identity. The older identity reader cannot classify the migrated representation. Earlier isolated instruction tests found series zero and the older application's own Wrong Firmware display path. The evidence supports a compatibility change, not a dedicated downgrade flag or a demonstrated version counter. There is no September 2022 standard PK3 in this experiment. The Taurus control had no net EEPROM difference. Its success cannot establish that a real reverse transfer is permitted.

## What is in the package?

All 29 labels parse into two contiguous application page groups, 4096 bytes per page. The header, record indices, payloads, checksums and terminator account for every byte. There is no separately identified boot-flash payload. The November 2021 1.3K B/C and September 2022 A CPU2 payloads have identical SHA-256 digests. CPU1 expands from 34 to 35 pages. The format alone cannot rule out code embedded within a program page or additional behavior by a resident loader.

Earlier analysis of 25 pairs found an update request over SPI2 and a local program-flash marker and software reset on each processor. A handoff marker is distinct from the persistent hardware identity. The terminal retry logic establishes that a host can retry a transfer, not that a dead application can be recovered. See [flash model](FLASH.md) and [virtual loader](UPLOAD.md). The simulator's boot region contains test patterns.

## Compatibility implications

An application that understands the migrated identity could conceivably recognize the board. This remains a hypothesis about application compatibility. No patched application was tested. Correct identification must preserve the actual model and series and select the proper calibration, signal processing, switching and protection behavior on both processors. A Standby screen alone cannot demonstrate this. Loader admission, interrupted-update recovery, hidden persistent state and physical hardware compatibility remain unverified. Do not attempt a hardware downgrade based on these tests.
