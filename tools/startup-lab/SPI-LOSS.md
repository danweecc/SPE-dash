# When the processors disagree about REMOTE ON

[Independent application resets and SPI2 recovery](SPI-RESET.md)

CPU1 decided whether to accept OFF using the last REMOTE ON report from CPU2. During a simulated SPI2 outage, changing the input in either direction left that decision unchanged. Restoring communication could start shutdown without another key press.

[25 processor pairs and RAM readings](spi-remote.csv) · [100 trials and EEPROM ranges](spi-loss.csv) · [SPI2 format](SPI2.md) · [Startup faults](STARTUP-FAULTS.md)

These are offline application tests with synthetic board identities and virtual EEPROM. The 1K-FA is outside this PIC32 corpus. Neither physical wiring nor actual power removal was tested. Do not disconnect anything on a live amplifier to reproduce these tests.

## What the front panel shows

In Startup Lab 0.15.0 or later, open the SPI2 monitor. Compare the logical hold at CPU2 (RG15 low means asserted), the last type 07 bit 4 delivered to CPU1, its age in simulator ticks and the byte CPU1 actually holds in RAM. A dropped transfer cannot refresh the displayed age. A CPU1 reset clears the report history. RAM can briefly lag reception while the handler runs.

For a quick demonstration use the June 2026 V3 PK2 pair with the schematic inputs enabled. Hold REMOTE ON until the three readings agree at 1. Cut the virtual link, release REMOTE ON and let both CPUs run. The readings become 0, 1, 1 and the age grows. Restore the link to see 0, 0, 0. Use disposable virtual EEPROM because the application may save settings.

## Four trials per build

Each row passed on all 25 pairs. Times are simulation ticks from start. Counts exclude startup stores through tick 1950 and include repeated writes. The shutdown screen establishes that the save routine ran. It does not establish that the supply turned off.

| Trial | Input and link | Result | EEPROM stores |
| --- | --- | --- | --- |
| cold | Hold from reset, connect at 2000, press OFF at 2450 | Hold reported before OFF, shutdown refused | 0 |
| fall | Hold until link cut at 3600, release while cut, press OFF at 4300 | POWER HELD BY REMOTE through 5700 | 0 |
| rise | Start released, cut at 3600 and assert while cut, press OFF at 4300 | STORING DATA despite asserted input | 93–134 |
| return | Same release as fall, no key, reconnect at 5700 | Firmware dispatched OFF at 6826–7420 | 93–134 |

In the trial CSV, 5700=1@3568 means the last delivered report as of tick 5700 still came from tick 3568. A dash means no report yet. The contact time and OFF dispatch time differ because the firmware scans the held key.

## Firmware evidence

On 08_06_26_A_V3.pk2 the CPU2 pin test is at P+46C8. CPU1 stores the extracted bit at M+20DC to RAM offset 03B9. The OFF path reads it at M+189CC and the automatic path posts event 010A at M+84F4. Code offsets are hexadecimal relative to 0x9D000000. The per-build table includes independent snapshots before the cut, during the outage and after communication returns.

| Sampled firmware | Assertion and release counts | OFF after reconnect in this run |
| --- | --- | --- |
| 1.3K-FA from September 2023 in the sample, January 2024 and June 2026 1.5K-FA, June 2026 Taurus (8) | 1600 each | 1720 ticks |
| Earlier sampled 1.3K-FA and 1.5K-FA, all sampled 2K-FA (17) | 1000 each | 1126–1150.5 ticks |

The extra time includes waiting for a new report and dispatch. These are observations for one cut phase, not guaranteed timing bounds. The trials establish retention over the tested interval only.

## Reproduce from the source directory

For these batch studies, point MENU_LAB_DIRECTORY at a separate SPE Menu Lab 1.3.0 folder containing emulator.py and your complete private firmware set. The interactive monitor needs only one supported package. Run without Python optimization so the checks execute. The second command runs 12 workers and saves individual traces outside the source tree.

~~~text
python spi_remote.py MENU_LAB_DIRECTORY
python spi_loss.py MENU_LAB_DIRECTORY PRIVATE_TRACE_DIRECTORY
python spi_loss.py --report PRIVATE_TRACE_DIRECTORY
~~~

For replacement firmware, give the peer state an explicit unknown value at reset and track the age of the last valid report. Test both stale polarities, startup without a peer and recovery after a qualified hold. Keep transmit inhibited pending fresh interlock information and test shutdown policy separately. This is a proposed design requirement. The monitor observes the existing programs without implementing that policy.
