# SPI2 during independent application resets

After a CPU2 reset the front panel can show the right REMOTE ON state for the wrong reason. CPU1 retains its previous value. With REMOTE ON held, it already agrees with the pin even while CPU2 has yet to generate a clock. A CPU1 reset creates the opposite problem. The pin remains asserted while the new CPU1 application starts with a zero in RAM.

[Reset trials](spi-reset.csv) · [Receive buffer traces](spi-buffer.csv) · [Link outages and OFF](SPI-LOSS.md) · [Virtual board](MOTHERBOARD.md)

These are simulator observations with a single-word receive buffer, synthetic EEPROM and application entry points. They do not establish how a physical PIC32 handles overflow, how the bootloaders start, or when a real PA could safely transmit. No physical reset or transmission was attempted.

## Try it in the source build

1. Use disposable virtual EEPROM and keep PTT released. Load the June 2026 1.3K-FA V3 package. Pause and enable **Power and faults → Wake circuit** with a virtual CAT REMOTE ON asserted. Run until the SPI2 monitor shows the input, report and RAM all at 1.
2. Use **Reset P** to restart CPU2 alone. The monitor marks the previous report **cached** until CPU1 receives a newer one. Clock activity can resume well before a type 07 report. To hold the display in this state, cut the virtual SPI2 link before pressing Reset P. Reconnect to allow delivery.
3. Leave the input held, wait for recovery and use **Reset M** to restart CPU1. Its report history clears. Watch for **unread** if a word arrives before the firmware consumes it. Short transitions can fall between screen refreshes.
4. **Export CSV** writes a companion file ending in .events.csv. Each reset starts a new timeline. The panel shows the most recent one and the file retains previous events. For paired power-up resets the second reset supersedes the first on screen.

All four times on the new line are relative to the displayed reset tick.

| Field | First event after reset | What it establishes |
| --- | --- | --- |
| clock | CPU2 attempted a transfer | Can occur with the link cut |
| RX 07 | CPU1 receive buffer accepted a type 07 word | A later transfer may overwrite it |
| read | CPU1 read a post-reset type 07 word from SPI2BUF | May be a later report than the first arrival |
| RAM agrees | At a slice boundary, CPU1 RAM equalled the latest post-reset bit | A cached value can agree before a read |

The monitor observes the firmware without changing the transfer, interrupt or shutdown policy. For replacement code, test report freshness independently of bit equality. A useful regression is to restart CPU2 while the input stays constant, then repeat with the input changing during the outage. Require a newly consumed report before trusting peer state.

## Fixed reset time

For each of 25 packages, start a new pair with REMOTE ON held and restart exactly one application at tick 2000. Observe another 2000 ticks. M is the display processor and P supplies the SPI2 clock. The other processor keeps running. Both scenarios preserve the virtual EEPROM at the reset boundary. The original 1K-FA and 1K Taurus are outside this test set.

| Reset at 2000 | Builds | First clock | First RX 07 | First read | RAM agrees |
| --- | ---: | ---: | ---: | ---: | ---: |
| P | 25 | 752 | 1003 | 1003.5 | 1003 |
| M, October 2015 1.3K-FA | 1 | 0.5 | 32 | 32.25 | 32.25 |
| M, May 2011 2K-FA | 1 | 0.5 | 32 | 32.5 | 32.5 |
| M, remaining packages | 23 | 0.5 | 32 | 160.5 | 160.5 |

All 50 runs returned to an asserted RAM value without an observed release report. The same 50 runs before adding the monitor gave identical externally sampled timings, final LCD text, EEPROM counts and RAM observations.

### Why the extra 128 ticks?

For the June 2026 1.3K-FA, the [buffer trace](spi-buffer.csv) shows the first report arriving at +32. The simulator replaced that unread word at +32.5. The next report arrived at +160. CPU1 read it and reached the store instruction in the following slice. Both older exceptions above read and stored the first report. We traced these three cases at instruction level. The other 22 builds in the slower group have matching timing evidence only.

Changing just the reset time matters. Across 17 sampled CPU1 reset times on the June 2026 1.3K-FA, first reads ranged from +48.25 to +168.5. At tick 2112 the firmware read the report arriving at +48. At tick 2120 a report arrived earlier at +40, but the read waited until +168.5. These are sampled outcomes, not universal timeout limits.

### EEPROM writes depend on prior contents

Five CPU1 resets repeated the [earlier reboot observation](SERVICE.md). Four 1.3K-FA packages (July 2018, September and December 2020, March 2021) and the July 2019 1.5K-FA wrote FF over FF at 00C0 through 00C3. All other fixed trials recorded zero stores. No final byte differed.

In [five repeat trials](spi-reset-seed.csv) we placed 12 34 56 78 in those four locations after startup, immediately before resetting M. All five preserved the pattern with zero recorded stores. This rules out an unconditional erase in these trials. The test does not identify the field or establish how other patterns behave.

## Reproduction

From the Startup Lab source directory, use a private Menu Lab installation containing emulator.py and the 25 matching packages. Run with assertions enabled.

~~~text
python spi_reset.py MENU_LAB_DIRECTORY
python spi_buffer.py MENU_LAB_DIRECTORY
python spi_seed.py MENU_LAB_DIRECTORY
~~~

The first study uses ten worker processes. It also varies the reset time on the June 2026 V3 PK2 pair. The second independently logs receive-buffer activity and hooks the CPU1 store instruction identified in [the address table](spi-remote.csv).

Reset times are absolute. Other times in the reset CSV are elapsed simulator ticks. The monitor records reads and RAM agreement at the end of an execution slice. A standard half-tick step can split into quarter ticks around timer events. The independent RAM poll runs at the end of the full step, so first_ram_high can lag the monitor by 0.25 tick. ram_low_ticks counts half-tick samples with RAM low. In the buffer CSV, read and store instruction times identify the start of the executing slice. Arrival and overwrite times identify the transfer boundary.
