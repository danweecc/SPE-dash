# SPE Startup Lab 0.18.0

[SPE Startup Lab](https://github.com/danweecc/SPE-Startup-Lab) now has a standalone repository with 37 firmware profiles, a replacement CPU pair and a [hardware guide](https://github.com/danweecc/SPE-Startup-Lab/tree/main/hardware). The bundled copy and downloads below remain available for compatibility.

[All 31 firmware packages](FIRMWARE-REGISTER.md) · [April PK3 comparison and simulator tests](PK3-31.md)

**New in 0.18.0** — The ZIP includes the April 2020 and April 2021 standard 1.5K-FA profiles, the 31-package hardware matrix and [C experiments](c-lab/README.md) for both CAT inputs, isolated virtual settings and automatic tuning. The optional near-match exit is disabled by default.

Extract the ZIP, run `python -m pip install -r requirements.txt` and then `python panel.py`. Select your own matching package locally. The [C lab](c-lab/README.md) also offers a firmware-free demonstration. No SPE applications or bootloaders are included.

[Replacement firmware experiments across 31 packages](EXPERIMENTS-31.md) · [Development experiments with the C tuner, distributed RF tests and receive-only CPU1](C-ATU.md) · [Dashboard speed comparison](DASHBOARD-TIMING.md)

[Native LCD benchmarks on four CPUs, distributed testing, ATU replay and analog trips](LCD-FLEET.md)

[Native I/O and worker benchmarks, the 2011 ATU round limit and alarm controls](IO-AND-TUNING.md)

[Native PIC32 processor loop](CORE-LOOP.md) covers the faster serial C option, threaded execution, independent amplifier workers, synchronization measurements and full tuning replays.

**Firmware research** · [29-build CAT and EEPROM guide](CAT-29.md) · [Upgrade and rollback outcomes](MIGRATION-29.md) · [Recovery LCD](CAT-29.md#spe-recovery-primer) · [Package hashes and sources](firmware-index-31.csv)

This release includes a read-only virtual EEPROM decoder and a persistent update simulator. A successful simulated restore cannot establish recovery on hardware. Use private copies offline. Rebuild the optional native helper with `python fast_blocks.py` when upgrading.

[EEPROM migration, OFF saves and recovery across 29 builds](MIGRATION-29.md) · [Per-pair results](migration-summary.csv)

[31-build hardware compatibility and re-upgrade study](HARDWARE-CYCLES.md) · [Offline interactive matrix](hardware-view.html)

> [!WARNING]
> [Undocumented functions and hidden menus](UNDOCUMENTED.md) can leave persistent service flags or change calibration immediately. Accepting the warning alone can mark the unit. Use recorded screens or disposable virtual copies only.

**[Start here](GUIDE.md)** Â· [Switching and protection](SWITCHING.md) Â· [28-build startup matrix](startup-28.csv) Â· [Research index](GUIDE.md#research-index) Â· [Change history](#change-history)

**Source update** · [Antenna detector, calibration, ATU and CAT across 29 packages](DETECTOR-29.md) · [Downgrade and bootloader evidence](DOWNGRADE.md)

**Source update** · [May 2024 vs June 2026 Taurus](TAURUS-DIFF.md) adds the 29th package label, compares the 14.050 MHz search and shows how hardware identity affects tuning and LAN-UNIT indications. The existing 28-build reports retain their original scope.

Run both PIC32 applications on a virtual board, watch SPI2 and LCD activity and compare simulated feedback. No amplifier connection is required. Supply your own supported package for the panel. Run **python module_lab.py** for an independent MIPS32 exercise without a package.

> [!WARNING]
> Offline experiments only. Supplied as is without warranty. Real equipment involves hazardous voltages and RF. Service actions, calibration changes, forced alarms and interrupted updates can damage hardware or destroy settings. See the [owner guidance](GUIDE.md#what-owners-can-compare-on-their-own-amplifier) and [recovery limits](RECOVERY.md). The panel cannot flash a real amplifier.

![Live applications and bus trace](live.png)

**0.16.0** Â· [Compile and run the dual C applications](c-lab/README.md) Â· [Testing SPE-dash over LAB, USB serial and power lines](DASH-CHECK.md) Â· [Timer-driven guest and switching regression](TIMER-SWITCHING.md) Â· [28-build PA and RX experiments, oscilloscope and original guest firmware](INSTRUMENTS.md) Â· [Results by package](instruments-28.csv)

### New in 0.17.0

[RF feedback across 28 builds, named states and automated tuning](PAIRED-ATU.md) explains how to resume an offline experiment, test a NanoVNA-F sweep and compare EEPROM results. Open the [interactive ATU load map](atu-load-map.html) locally to inspect 400 synthetic trials. The [2011 2K-FA test](PAIRED-ATU.md#why-the-2011-2k-fa-looked-idle) shows why key order matters.

[Active RF performance and simulator checkpoints](RF-PERFORMANCE.md) covers the 1.62Ã— live dashboard trial, snapshot and restore API, and 28-build test suite.

[Parallel CPU execution](PARALLEL.md) covers the optional two-thread scheduler, native builds on Windows, macOS and Linux, and accuracy and timing comparisons across 29 firmware builds. Sequential execution remains the default.

[Real-time execution and deterministic replay](REALTIME.md) covers the new C peripheral callbacks, panel 1Ã— mode, headless recording, virtual RF and ATU stress test and reference comparisons. Rebuild the optional helper before using this checkout. The v0.16.0 release uses the earlier tracker.

## Change history

**0.16.0** connects the graphical dashboard through [LAB2](DASH-CHECK.md), including simulated timing and power lines. Adds [optional native acceleration](PERFORMANCE.md), the 28-build comparison, simulated [update and recovery tests](RECOVERY.md), switching and relay experiments, instruments and the [independent C development bench](c-lab/README.md). Build spe-server from the matching SPE-dash source to use LAB. No firmware, compiled accelerator or amplifier programming utility is supplied.

**0.15.0** adds a [REMOTE ON readout and SPI2 outage study](SPI-LOSS.md). Compare CPU2 input, received value, report age and CPU1 memory. The trace flags dropped transfers. Includes [100 link trials](spi-loss.csv), [startup fault tests](STARTUP-FAULTS.md) and [undocumented functions by model](UNDOCUMENTED.md#find-your-amplifier). This ZIP also includes the 0.14.1 alarm fix.

**0.14.1** fixes [technical alarm log access](ALARM-LOG.md) by following the firmwareâ€™s DISPLAY hold flag. Inputs now includes two virtual contact combinations for exploring the log. Tests cover all 25 builds, including the two with no technical view.

**0.14.0** adds optional radio feedback to RF & I/O, AN4 detector input, [isolated function tests](module_lab.py), [RG14 and warning timing experiments](SWITCHING.md) and a [guided tour](GUIDE.md). Legacy drive remains the default. The full radio source is limited to profiles 1, 7 and 8. Historical screenshots below show earlier versions.

**0.13.0** adds the [RF clock and gate audit](RF-COUNTER.md), [25-build trace](rf-clocks.csv) and [paired frequency trials](rf-trials.csv). Enable TMR4 + IC1 for gate timing with signed trim. Effective /8 is inferred for functional testing. Pin 7 /4 retains the drawing for comparison. Direct injection now follows each firmware multiplier. Buzzer timing follows the observed peripheral divider.

**0.12.0** adds the [hidden key study](KEYS.md), [per-build comparison](keys-builds.csv) and [searchable screen and EEPROM index](keys-index.csv). The 25-package sweep covers all simultaneous front-panel contact subsets. Several combinations enable immediate calibration edits or erase records. Use only disposable virtual boards. The new tests are scripts, with no changes to physical interfaces.

**0.11.1** documents [what clears the service marker](CALIBRATION.md#what-clears-the-service-marker) and compares the [two ALARMS LOG operations](cal-clearing.csv) using virtual front-panel keys. The hidden action writes calibration as well as history. The inspector remains read only.

**0.11.0** adds **Memory â†’ Calibration inspector (read only)**. Compare the stored bytes, predicted loader result and live CPU1 RAM, inspect a separate virtual EEPROM copy, review the PA and timer gates or export a new JSON report. [Calibration and hidden settings](CALIBRATION.md) covers the service warning, saved marker, manual timer editor and fallback rules. [Builds](cal-builds.csv) Â· [Field map](cal-fields.csv) Â· [Service flags](cal-gates.csv). Use only disposable emulator copies for service experiments.

**0.10.0** adds a [factory reset and service study](SERVICE.md), [per-build erase maps](service-reset.csv), [editor keys and persistence](service-access.csv) and [LCD captures](service-steps.csv). The virtual keyboard supports simultaneous contacts in scripted trials. Under **RF & I/O â†’ Heat / monitor**, enable the optional four-node thermal simulation or run the passive protection comparison independently. [Compare fault timing](observer-edges.csv). The monitor only observes and reports. No supplied values are real amplifier setpoints. Firmware and physical interfaces are excluded from this download.

**0.9.0** adds a configurable PA supply and current sensor model for 25 paired firmware builds. Open **RF & I/O > PA rails**, review the example parameters and choose **Apply simulation**. The model follows the digital potentiometer or relay commands, models voltage rise, sag and discharge and drives CPU2 AN1/AN2. The legacy input controls remain the default. The 2015 and 2018 1.3K RD9 input now starts inactive. The 2011 2K simulator handles two I2C delay-slot stores during alarms.

[Offline comparison page](PA-comparison.html) | [Protection and calibration report](PROTECTION.md) | [25-build matrix](guard-builds.csv) | [Fault and recovery trials](guard-outcomes.csv) | [Voltage study](RAILS.md)

Open the comparison page directly in a browser. It uses embedded observations and requires no firmware. To execute the amplifier applications supply your own supported packages. Voltage presets and current sensor scaling are research fixtures. No connection to physical equipment is required.

**0.8.0** â€” [25-build PA and calibration study](PA.md) Â· [Recovery prerequisites and virtual EEPROM editing](RECOVERY.md). New 256 KiB snapshots and automatic pre-install and pre-edit checkpoints. Earlier results below predate bank correction.

**New in 0.7.0** â€” [Power, GPIO, independent frequency counting, filters, fans, bias, ALC and analog protection](MOTHERBOARD.md). Use RF & I/O to explore the optional circuits. Legacy controls remain the default.

Offline research panel and SPI2 analyzer for 31 catalogued SPE application pairs. This is separate from SPE-dash and Menu Lab. The package contains no vendor firmware or hardware flasher. The 2 KiB spe-font.bin display table and raster layout come from the SPE-dash Menu Lab renderer. They supply the 6Ã—8 characters on the 240Ã—64 LCD.

**New in 0.6.0** â€” [RF source, six antenna sockets, USB, DTR, RTS, REMOTE ON and GPIO controls](BENCH.md). Open RF & I/O on the toolbar.

**Start with [Virtual updates and wrong-version tests](FLASH.md).** Use Flash â†’ Install virtual package to replace both simulated applications while retaining the virtual EEPROM. The simulator assumes delivery and skips the missing loader. A successful startup cannot establish hardware compatibility or recovery.

![Running the simulated SET menu](front.png)

[NanoVNA-F, antenna loads and heat](MODELS.md) Â· [Interprocessor protocol and evidence](SPI2.md) Â· [Standby LCD](standby.png) Â· [SET LCD](setup.png)

## Run on Windows

Use Python 3.12 with Tcl/Tk. Extract the ZIP into a writable folder, open a terminal in that folder and install the dependencies once.

```powershell
python -m pip install -r requirements.txt
python panel.py
```

Select your own 08_06_26_A_V3.pk2. Alternatively double-click Start.cmd or drop the file on it. An explicit path works too.

```powershell
python panel.py "D:/downloads/08_06_26_A_V3.pk2"
```

The source panel recognizes [31 package labels](builds-lab.json) by SHA-256. See [the three additional profiles](EARLY2K.md#startup-lab-integration) for model identity and coverage. The [earlier placement study](placement.csv) covers 25. The walkthrough below uses the June V3 PK2. Other builds have experimental peripheral and keypad support. The file is read into memory. No changes are made to the input file. Wait for Standby, typically near 1,750 model ticks. Fast means unrestricted execution. See [Profiling and native acceleration](PERFORMANCE.md) for the optional compiled helper, measured speed and comparison with the Python model. Leave Fast selected for normal use.

## Try it

1. Press SET. The firmware scans the emulated switch matrix. The highlighted CONFIG line and MENU lamp should appear. Try the arrows, then DISPLAY. Allow time for each press and repaint. Most keys use 125 ticks. DISPLAY follows the scanner flag and can take 650 or 1150 ticks. OFF uses a 1,150-tick press because the firmware requires 1,000 stable scans. It can save virtual settings. Restart gives fresh processors with the current virtual EEPROM. Closing discards unsaved EEPROM state.
2. Select Inputs and send 14250 kHz on Input 1 with the startup ICOM profile. Watch for 140037AA on SPI2 and 20 m on the LCD. Switch to Input 2 in the stimulus selector to address the other CAT receiver. Use the INPUT key to change the amplifier's selected input.
3. With PTT released, select Input 1 or Input 2 from the PTT control and then release it. Look for 40000001, 40000002 and 40000000. This changes simulated inputs exclusively. Load and thermal feedback are optional.
4. In Inputs, select Main ADC channel 5 and enter 100, then 180. Allow about 550 ticks per change. In the startup fixture 32 and 58 Â°C appear. Enable IC1â€“4 to synthesize periodic capture interrupts. Peer ADC channels 1 and 2 feed the type 02 word. Toggle peer RG15 to observe type 07 bit 4.
5. Use Pause and Step to advance both CPUs by one scheduling quantum, half a nominal tick. This is a peripheral-level step, not one MIPS instruction. The three slower settings throttle host execution approximately. The clock records 36,000 modeled Count increments per nominal tick.
6. Export LCD saves the last rendered view as PNG. The Memory tab reads RAM and the virtual 256 KiB EEPROM at hex offsets. Pause to write bytes in hex. Save copy writes a raw EEPROM image. Load EEPROM restarts both CPUs with that image. Restart clears trace history and disconnects the optional bridge. Export first.

## Observe SPI2

Changes shows the last six changes by direction and type. Nonzero shows repeated active transfers. All includes idle words. M is the main LCD processor. P is the peer clock source. The monitor shows hexadecimal types. Export CSV retains up to 120,000 recent transfers including idle words and writes a companion .events.csv with stimulus times. A full capture contains both words per clock, relative store PCs, writes per slice and modeled receiver delivery. Cut link drops both deliveries while continuing to observe attempted transfers. Unread counts overwritten receive slots. The LED legend uses the five active-low bits from the LCD address latch. MENU and OPERATE were checked during the scenario runs. TX and ALARM are provisional functional labels.

## Virtual serial

The Virtual serial tab accepts 1â€“32 hex bytes at a time. The default request on Main UART2 retrieves the remote LCD. The output shows the most recent 371 bytes. Peer UART2 and UART1 represent CAT1 and CAT2 respectively. The peer UARTs only process input when enabled by the firmware.

Enable TCP 17332 starts an optional single-client virtual UART on 127.0.0.1. It is off by default. It relays raw bytes to the main application UART2, without line endings, COM device access, FTDI control or USB enumeration. It has no authentication, so leave it off on shared systems. Use a local TCP client and generous timeouts. The example below runs in a second terminal after the panel reaches Standby.

```python
import socket
with socket.create_connection(("127.0.0.1", 17332), timeout=30) as s:
    s.sendall(bytes.fromhex("55 55 55 55 55 01 80 80"))
    packet = s.makefile("rb").read(371)
    assert len(packet) == 371 and packet[:3] == b"\xaa"*3
    print(packet.hex())
```

The bridge is a byte-stream test interface. This source version of SPE-dash can connect directly using **LAB**. See [Testing SPE-dash](DASH-CHECK.md) for setup, line controls, the raw UART check and limitations of older releases. No device drivers were installed or real ports opened. The GPIO matrix and raw UART are independent, so a button can be pressed during a simulated host session.

## Reproduce the evidence

The bundled results can be checked without firmware with `python verify.py`. The following commands rerun the experiments and overwrite the local evidence files. Disable the panel bridge before the GUI test.

```powershell
$fw = "D:/downloads/08_06_26_A_V3.pk2"
python study.py $fw
python capture.py $fw
python thermal.py $fw
python frequency.py $fw
python verify.py
python keys_test.py $fw
python test_panel.py $fw
```

The first four scripts produce eight paired SPI captures with input logs and JSON summaries. The GUI test uses an actual local loopback connection and checks SET echo, LCD bytes, LED mask, checksum and memory editing. The separate panel trial checks all 40 reverse-video bytes against LCD attribute memory in addition to the 320 text cells. Study scripts use multiple Python processes. The original continuous.py runner is retained for headless startup experiments. Run panel.py for the added instrumentation.

## Limits

Both applications execute from +1000 after the missing cold-boot stage. The simulator substitutes CP0 operations in RAM-backed execution copies, restores interrupted CPU contexts, and models selected vectors without nesting. The execution engine moves interrupt-controller stores ahead of JAL on both chips and a main LATG store ahead of JR at +7130 to work around a Unicorn memory-hook delay-slot exception. Foreground logic, keypad scanning, event handling and SPI payload construction run from the supplied applications.

Timing budgets are approximate. The SPI model holds one pending peer clock and one main transmit latch per slice. UART baud timing, physical EEPROM capacity, full IÂ²C expander behavior, calibration, watchdog expiry and RF protection have not been validated. With Load & heat disabled, ADC defaults are zero and EEPROM starts at FF. Invalid synthetic memory can halt the guest. Flash and reset requests stop execution. No bootloader recovery guarantee follows from a successful startup. Use only as an offline simulator.

[Detector profiles and timed ATU fine tuning](DETECTOR.md) covers the optional RF bench detector, ADC traces and separate host C experiment.

[Three-reading impedance estimation and MIPS tuner comparison](SCALAR.md) covers the optional lossy network, both virtual processors, measurement limits and test data.
