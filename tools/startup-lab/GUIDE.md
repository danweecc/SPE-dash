# Startup Lab field guide

[28-build startup results](startup-28.csv) · [2016/2017 2K-FA findings](EARLY2K.md) · [1K Taurus](TAURUS1.md)

[Simulated dual firmware uploads, interrupted writes and recovery trials](UPLOAD.md)

[Relay feedback, ADC sample timing and the ATU busy flag](RELAY-TIMING.md)

[Switching guards, tuning samples across 25 builds and reference controller](SWITCH-CONTROL.md)

> [!WARNING]
> [Undocumented functions and hidden menus](UNDOCUMENTED.md) can leave persistent service flags or change calibration immediately. Accepting the warning alone can mark the unit. Use recorded screens or disposable virtual copies only.

Startup Lab runs two cooperating PIC32 applications in software. Try a key, change a simulated input, watch what crosses SPI2 and check the LCD and EEPROM. Keep the dashboard disconnected during experiments. **All controls, power levels, faults and update operations below belong to the simulator.**

> [!WARNING]
> Independent experimental work, supplied as is, without warranty or endorsement by SPE. No simulator result establishes safe switching, correct calibration, hardware compatibility or a working recovery path. Real amplifiers contain hazardous voltages and can produce dangerous RF. Incorrect drive, loads, timing or firmware can damage the amplifier, connected equipment or stored calibration. Use the manufacturer's instructions for your exact model and series. See the [SPE second-series 1.3K manual](https://www.spetlc.com/images/download/1.3K-FA/User.Manual.EXPERT.1.3K-FA-EN-rev.2.1.Second.Series.pdf) for one example.

## Check the model line in standby

> [!IMPORTANT]
> **The small asterisk after the model name is a persistent calibration marker on supported firmware.** Accepting the warning can set it before any edit. Its presence cannot prove an adjustment and its absence cannot rule one out.

![Emulated 1.5K-FA standby screen with star after the model](hidden-lcd/08b-star.png)

[Compare the models](UNDOCUMENTED.md#find-your-amplifier) · [Understand the star](UNDOCUMENTED.md#what-the-star-means) · [Investigate startup faults offline](STARTUP-FAULTS.md)

## Choose a starting point

| Goal | What you need |
|---|---|
| Read results without installing anything | [Switching study](SWITCHING.md), [25-build table](rg14.csv) and [RF selection](studies/BANDS.md) |
| Explore the evidence offline | Download this folder and open PA-comparison.html or studies/inhibit.html locally. Run python verify.py to check the stored captures. |
| Try a small function of your own | Python, Unicorn and [module_lab.py](module_lab.py). No amplifier or SPE files. |
| Execute both applications | Your own matching package from [placement.csv](placement.csv). The full radio bench uses April 2026 V3 PK2 or June 2026 V3 PK2/PK3. |
| Explore CAT and SET, including the older 1K | Use [Menu Lab](https://github.com/danweecc/SPE-dash/tree/main/tools/menu-lab). The 1K behavioral model has no PIC32 application pair here. |

## Start the panel

Download the repository via **Code → Download ZIP**, extract it and open a terminal in **tools/startup-lab**. Alternatively use the standalone Startup Lab archive. On Windows use Python 3.12 with Tcl/Tk. The example creates a private Python environment.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python module_lab.py
.\.venv\Scripts\python panel.py
~~~

The examples below use python to mean that same interpreter. Choose your own unmodified PK file, obtained legitimately from SPE or your distributor. Leave it outside the source tree. Compare its SHA-256 with the catalog using Get-FileHash. The panel checks the digest and record checksums. Renaming an unknown build will not add support. Only use trusted code and packages. Native emulation is not a security sandbox.

The reference run uses **08_06_26_A_V3.pk2**. Leave Fast selected. Wait for standby around tick 1750. Give the display time to repaint after each action. Model ticks can take longer than wall time. In **Memory**, save a copy before experimenting. Restart retains virtual EEPROM. A fresh session starts over unless you load a saved image.

## Follow a frequency from the radio to the display

1. In **Inputs** send 14250 kHz to Input 1 using the initial ICOM profile. Look for 20 m and the peer-to-main SPI2 word 140037AA. Its low 16 bits contain 14250.
2. In **SPI2 monitor**, choose Changes to see transitions. Pause, step half a tick at a time and export CSV for both directions and the event log. The peer supplies the clocks. See [SPI2 fields](SPI2.md). Compare the REMOTE ON pin, last received bit, report age and CPU1 RAM using the [virtual link outage walkthrough](SPI-LOSS.md).
3. In a new session use **SET** and the arrows. Observe the MENU lamp and reverse video. Some pages require SAVE and OFF may persist changes. Use a disposable virtual copy. The [calibration inspector](CALIBRATION.md) lets you compare stored and working values without editing them.

![Emulated LCD and SET menu](front.png)

## Compare radio feedback entirely offline

1. Start the June 2026 V3 PK2 fixture. Open **RF & I/O → RF and antennas**, assign **50 Ω** to ANT1, select IN1, 7148 kHz, 60 W and 0 dB gain. Apply once with CI-V enabled. Allow the virtual radio to settle. Select OPERATE on the simulated panel and leave LOW selected.
2. Clear **Send CI-V on Apply**, select **Connected**, then Apply, PTT on and RF on. The top line is the requested source. The lower section shows the feedback-adjusted drive, simulated control voltage, AN4 and forward power.
3. Use **Stop RF + PTT** between trials. Repeat with **Open cable** and **Slow radio**. Apply resets the controller. Use **Buzzer / ALC** to compare the two SPI1 codes and active-low input selects. The separate comparator approximation defaults off.
4. Run **python test_radio.py path-to-your-package** for a repeatable comparison. Run **python test_feedback_radio.py** without firmware to exercise the input selectors, the open loop and a short synthetic spike.

![Simulated RF source, antenna assignment and detector readings](radio.png)

![Paired applications during the same test with LCD and SPI2 monitor](live.png)

At 8 ms the example produced approximately 33.26, 60 and 60 W respectively. At 158 ms it produced 22.85, 60 and 22.85 W. The panel shows **271 W PEP** while the instantaneous fixture reports **22.9 W forward**. Firmware scaling and peak processing are separate from the synthetic detector. This discrepancy remains uncalibrated. Never use these numbers as real drive limits.

**Model assumptions.** Legacy leaves the previous model active. Other modes derive a reference from the first MCP42010 code and a divider suggested by the [2K drawings](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf). A low RG0 or RG1 routes feedback to the corresponding radio. The detector uses 1.5 V at 50 W with square-root scaling. The assumed controller integrates error with a 12 ms factor, limits output to −4 through 0 V and assumes 10 dB reduction per volt. Slow radio ignores correction for 15 ms. This is a functional approximation applied experimentally to smaller units. Physical wiring, radio dynamics and thresholds remain unverified. The second code is logged independently. See [radio_alc.py](radio_alc.py) and [the two-channel analysis](studies/study22.md).

## What owners can compare on their own amplifier

Stay within normal receive-only operation. Follow the applicable manual, keep the amplifier in STANDBY, prevent transmission at the source and leave PTT released. Use only an existing, working connection. Opening a new serial connection can change control lines. Startup Lab does not need a live connection.

* Record the model, hardware series if known, displayed firmware version, selected input and band. Leave serial numbers and station identifiers out of public reports.
* If CAT is already configured, observe the band indication during an ordinary receive-only frequency change and compare it with the virtual CAT trial. Record whether the change appeared and how long the display took. A front-panel observation cannot establish relay timing or PA inhibition.
* Compare the normal standby display with a simulated screenshot. Share cropped observations and sanitized time series. Never publish firmware, raw EEPROM, calibration records or private logs here.

Leave hidden keys, forced alarms, power interruption, interband changes under drive, mismatches, service menus, EEPROM editing and firmware experiments **inside the emulator**. Do not open the enclosure or probe a powered board. Stop if an unexpected alarm or mode change occurs and consult SPE or a qualified technician.

## Build and test your own logic

[Module Lab](module_lab.py) runs an isolated, self-contained little-endian MIPS32 function. The included original example tests whether a measured frequency is inside the inclusive hold interval of a currently selected ATU memory. Both ranges include 7150 kHz, so the prior selection matters. It checks 160 inputs and an infinite-loop limit. It does not reproduce dwell filtering or execute a whole application.

~~~powershell
python module_lab.py
python module_lab.py private/my_function.bin 7150 7121 7153
~~~

Supply your own flat, word-aligned routine linked at 0x9D001000. Pass up to four 32-bit values in a0–a3, return v0 via jr ra with a delay slot. RAM starts zeroed with SP at 0xA000FF00. No runtime, relocations, peripherals, interrupts or GP initialization. Maximum 60 KiB and 100,000 instructions per call. Compare outputs with a reference implementation before adding state or peripherals.

For board-level work start with [Rig](lab.py), [CPU scheduling](continuous.py), [board inputs](motherboard.py), [RF plant](plant.py) and [a scripted example](test_radio.py). Add one observation or peripheral at a time and keep a baseline. A new application pair needs matching profiles, entry points, interrupt handling and a key map. Arbitrary replacement firmware cannot currently boot through the panel. [Virtual installation](FLASH.md) assumes delivery and tests placement. [Recovery](RECOVERY.md) explains why this says nothing conclusive about the real bootloader, downgrade policy or recovery after a failed update.

## Research index

* [RF counting](RF-COUNTER.md), [frequency hysteresis](studies/BANDS.md), [relay sequencing](studies/INHIBIT.md) and [hardware series](studies/RA7-study.md)
* [GPIO evidence](studies/RA7.md), [2021 to 2022 changes](studies/study22.md) and [RG14, RF1 and the warning queue](SWITCHING.md)
* [Power and GPIO](MOTHERBOARD.md), [power supply](RAILS.md), [PA control](PA.md), [protection](PROTECTION.md), [bias](BIAS.md) and [loads and temperature](MODELS.md)
* [Service mode](SERVICE.md), [key combinations](KEYS.md) and [calibration](CALIBRATION.md). These are offline research records. Read the warnings before opening them.

The studies folder contains archived reports and selected tables from v0.13.0. References there to original acquisition scripts, excerpts and raw logs describe the earlier lab workspace. The current rerunnable switching experiments are listed in [SWITCHING.md](SWITCHING.md).
