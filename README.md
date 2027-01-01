# SPE Expert Dashboard

[Explore the offline dual PIC32 emulator](#dual-pic32-firmware-emulator) · [Explore Menu Lab](#offline-menu-emulator)

A fast, modern remote dashboard for the **SPE Expert 1.3K-FA** linear amplifier. Watch output
power, SWR, voltage, current and temperature live, and press the amp's keys (OPERATE, TUNE,
band, antenna, power level, power on/off) from any PC, Mac, Linux box or phone on your network.

Built and tested with the **SPE Expert 1.3K-FA**. The **1.5K-FA** (and 1.5K-FA Taurus) and the
**2K-FA** use the same serial protocol: the dashboard recognizes the model the amp reports and sets
its power scale, power levels and meters to match. Those models are tested against a simulator
only, not a real amp yet. The original **1K-FA** speaks an older protocol (9600 baud, binary);
spe-server detects and supports it too, both the first series and the second (firmware 07_07_07_M
and later), also tested against a simulator only.

## Restarting during shutdown in 0.5.17

If you press **SWITCH OFF** and change your mind while the amplifier plays Morse 73,
choose **QUEUE ON**. SPE Dash waits for shutdown and a quiet interval before sending
one wake pulse. **CANCEL ON** withdraws the request. The compact app uses its power
button for both actions.

Update the server connected to the amplifier and the desktop app. In local mode
only the app needs updating. The original 1K-FA keeps its [separate power sequence](docs/1k-remote-power-on.md).

**UNCONFIRMED** means SPE Dash could not verify a restart. Check for another controller
holding REMOTE ON before retrying. **LCD ONLY** means the 2K-FA standby screen
responded without STATUS telemetry. Meter readings and OPERATE stay unavailable.
See the [power guide and tests across 37 firmware builds](docs/power-sequencing.md).
The new restart behaviour was tested in Startup Lab.

> [!IMPORTANT]
> **Serial port speed.** The server talks to the amp at a fixed speed: **115200 baud, 8N1** for
> the 1.3K-FA, 1.5K-FA and 2K-FA, and **9600 baud, 8N1** for the original 1K-FA. Plugged
> straight into USB, there is nothing to set. If you share the port through a splitter or virtual
> serial port such as VSPE, set it to that speed. See [Serial port speed](#serial-port-speed).

> [!IMPORTANT]
> **Amp firmware from 15 May 2015 or later.** SPE's programmer's guide supports the status
> command that SPE-Dash uses to read the amp from firmware **15_05_15** (it names 15_05_15_A_3s for the 2K-FA and
> 15_05_15_A_15s for the 1.3K-FA; the 1.5K-FA uses the same firmware line as the 1.3K-FA, and
> every Taurus is newer). SPE writes release names as day_month_year, so 19_03_13 is March 2013.
> Older firmware may not answer it: POWER ON works, but the dashboard keeps showing
> **AMP OFF**. An older 2K-FA may show **LCD ONLY** after POWER ON. Update the amp's firmware with SPE's Term software (or through SPE support);
> SPE advises checking the amp's settings after updating from an old release.

> [!NOTE]
> **Amp settings (new in 0.5.1).** *MENU → KEYS → AMP SETTINGS…* reads every SET and CAT
> setting, lets you change them (only the changes are written), and saves or restores backups.
> The amp has no command for this, so the dashboard presses the amp's menu keys and reads its
> screen, which takes about 20 s. The button is greyed out unless the amp is on and in STANDBY.
> Clicking a bank that hasn't been read yet reads it. Tested on a 1.3K-FA; the 1K-FA isn't
> supported. How it works and its limits: [Amp settings](docs/MANUAL.md#12-amp-settings-set-and-cat).
> There is still no plain SET or CAT key: while a menu is open, the amp ignores OPERATE and the
> other keys.

> [!NOTE]
> **USB ID mode (new in 0.5.5, Windows).** If your amp's USB chip runs in *USB ID* mode (the way
> SPE's `Term_…_USB` programs use it), Windows makes no COM port for it. The server and the app's
> local mode now find it anyway: it appears in the port menu by its serial number, for example
> *A6008XYZ (SPE EXPERT, USB ID)*. USB ID mode is switched on by unticking **Load VCP** for the
> amp's *USB Serial Converter* in Device Manager. Only one program can use the amp this way, so a
> splitter such as VSPE can't share it. Since 0.5.7 an amp that also has a COM port is listed both
> ways, and the port menu says why when a USB ID can't be listed.
> See [USB ID mode](docs/MANUAL.md#usb-id-mode-ftdi-d2xx-windows).

> [!NOTE]
> **FlexRadio drive limit (new in 0.5.7).** With the amp's CAT set to FLEX-RADIO and the amp in
> OPERATE, **◀** or **▶** (*MENU → KEYS*) opens a pop-up that helps you set how much drive the amp
> allows from the radio, for each band and power level. Checked with the amp firmware in an
> emulator, not yet on a real amp with a FlexRadio; not available on the 1K-FA.
> See [Controls](docs/MANUAL.md#4-controls).

> [!NOTE]
> **Temperature in °C or °F.** The amp can show °C or °F (its SET menu), but its status doesn't
> say which. The server guesses from the first reading after the amp comes on: **below 58 is °C,
> 58 or more is °F**. If it guesses wrong, pick °C or °F under *MENU → TEMP* on the page
> (native app: MENU → SERVER). See [Temperature units](docs/MANUAL.md#temperature-units).

![The dashboard while transmitting](docs/images/web-transmit.png)

## Why

The goal is a fast and reliable way to monitor and control the amplifier remotely, with a much
more modern client than SPE's own *Term 1.3K* (KTerm) software. KTerm mirrors the amp's
front-panel LCD as a picture, runs only on the Windows PC the amp is plugged into, and streams
LCD bitmaps over the serial line the whole time it is open.

This project reads the amp's decoded status instead and puts it on a clean, responsive screen
that works across the network:

- **Fast**: the amp answers a status poll in about 30 ms. While transmitting it is polled every
  150 ms, and clients get an update the moment a value changes.
- **Reliable**: the server owns the serial port, retries missed status replies, never resends a
  key (the amp's keys are toggles), and copes with the amp, the USB cable or a client going away.
- **Modern clients**: a web page for any current browser, and a native app for Windows, macOS
  and Linux (including Raspberry Pi), with light and dark themes, compact and small views and
  audio alerts.

## How it works

```
 SPE Expert ──USB (serial)── server computer ──── network ───┬── web browser: http://<server>:8080
 1.3K-FA                     spe-server, port 8080           ├── SPE Dash app (Windows / Mac / Linux)
                                                             └── phone or tablet browser
```

- **`spe-server`** runs on the computer that is connected to the amplifier's USB port. It polls
  the amp, decodes its status, and serves the dashboard on **port 8080**: the web page, a small
  HTTP API and a WebSocket (`/ws`) that pushes every change. It runs as a background service
  from boot. One server per amplifier.
- **Clients** connect over the network: any browser at `http://<server-ip>:8080`, or the native
  **SPE Dash** app. Any number of clients can be open at once and they all show the same state.

### Or: the app on its own (local mode, no server)

```
 SPE Expert ──USB (serial)── computer running the SPE Dash app (local mode)
```

If you only need the dashboard on the one computer that is wired to the amp, you don't need the
server at all. Since 0.5.0 the **SPE Dash** app can open the amp's serial port itself, using
the server's own serial code, so it works the same: polling, model detection, °C/°F, POWER ON,
guided TUNE and the stuck-menu failsafe. You give up the web page, phones and tablets, and other
computers; for those, use the server.

| Local mode, online | MENU → SERVER → LOCAL PORT |
| --- | --- |
| ![SPE Dash in local mode](docs/images/native-local.png) | ![Turning on local mode](docs/images/native-local-menu.png) |

The footer says **local mode** when the app is talking to the port itself.

### Stream Deck keys

```
 Stream Deck ── SPE Dash plugin ── SPE Dash app (same computer) ── server or local mode ── SPE Expert
```

Two keys on an Elgato Stream Deck: **Operate / Standby** switches between the two, **Power Level**
steps through LOW, MID and HIGH. Both show the current state and work while the app is minimised.

![Stream Deck keys](docs/images/stream-deck-keys.png)

You need SPE Dash 0.5.16 or newer running on the computer with the Stream Deck, the Stream Deck
software 7.1 or newer (Windows or Mac), and `SPE-Dash-Stream-Deck.streamDeckPlugin` from the
[Releases](../../releases) page: open it, then drag the keys onto the deck. Details:
[Stream Deck keys](docs/MANUAL.md#stream-deck-keys) in the manual. Confirmed
working on a 32-key Stream Deck.

### Ulanzi D100H keys

The same two keys for an Ulanzi D100H, plus **Antenna** and **Input**, through `SPE-Dash-Ulanzi.zip` for Ulanzi
Studio (Windows or Mac). The D100H's keys have no display, so the state shows only in SPE Dash.
Not tried on a real D100H yet. Setting up: [Ulanzi keys](docs/MANUAL.md#ulanzi-keys) in the manual.

## Passive thermal logging

![Web dashboard TEMP menu after recording three example status samples offline](docs/thermal-log.png)

In the web dashboard, open **MENU → TEMP**. Optionally enter the ambient temperature in Celsius and a short note about airflow. Choose **START LOG**. During normal use, **STOP LOG** stops recording and **SAVE CSV** downloads the samples. Save before closing the tab or switching to another dashboard. You can also save while recording.

The recorder listens to incoming status messages. It issues no amplifier commands. Each tab stores up to 43,200 rows in memory, approximately one per second during steady operation plus received TX, mode, level, alarm and connection changes. No samples are invented during gaps. Time is the browser arrival time. A stalled connection or background tab can miss short events.

The CSV includes UTC, elapsed milliseconds, model and firmware when known, level, OPERATE, TX, input, band, antenna, forward watts, SWR, voltage, current, three temperature fields and unit metadata. Verify the dashboard unit setting before interpreting temperatures. Auto can guess incorrectly on a warm startup. TX records reported transmission state. The status message supplies neither independent PTT edges nor measured fan RPM. Airflow notes are manual. Empty fields mean unavailable, and some firmware reports zero for unused channels. A disconnected row does not reuse the last readings.

The web assets are embedded when building the server. This feature is specific to the web dashboard. Run the offline Chromium smoke test with `python tools/test_thermal.py` and Playwright installed.

## Features

- Live meters: output power with peak hold (the scale follows the LOW / MID / HIGH power level),
  antenna and ATU SWR, PA voltage and current, temperature (°C or °F, detected automatically).
- Band, input, antenna, ATU, power level and memory bank at a glance.
- The amp's operating keys, including the tuner keys (L/C, DISPLAY, arrows, backlight), plus
  POWER ON and SWITCH OFF. The original [1K-FA uses DTR for remote power-on](docs/1k-remote-power-on.md).
  A user confirmed both POWER ON and SWITCH OFF on a physical 1K-FA ([changelog](CHANGELOG.md)).
  Its cable and any USB adapter or serial bridge must carry DTR even if STATUS already works.
  The newer models use [both DTR and RTS](docs/amp-protocol.md#power-on-control-lines-no-command).
- **Amp settings**: read, change, back up and restore the SET and CAT settings through the amp's
  own menus, from the web page or the app ([how it works](docs/MANUAL.md#12-amp-settings-set-and-cat)).
- **ATU fine-tuning** (1.3K-FA, firmware 09_11_21_B_V3): searches for a lower SWR than the stored
  match in one transmission, and saves it only if it is better
  ([how it works](docs/MANUAL.md#fine-tuning-the-atu-match)).
- **Amp info** (MENU → INFO): model, firmware, series, link details.
- **Guided TUNE**: follows the front-panel TUNE LED through *armed*, *tuning* and *done*, shows
  the live SWR, and tells you when to stop transmitting and which SWR the tuner reached. A TUNE
  started from the amp's front panel or KTerm shows up too, and a tune that times out says
  **NO CARRIER DETECTED**.
  See [how the amplifier searches, stops and saves a match](docs/swr-atu/ATU-report.md)
  and [when manual adjustments replace the current match](docs/swr-atu/Manual-and-bypass.md).
  [ATU hysteresis examples and tables](docs/swr-atu/hold/README.md) explain why the same dial frequency can overwrite different tuning memories.
- **Audio alerts**: high SWR, amp dropped to STANDBY, amp on / off, band change, tune finished.
- The amp's own warnings and alarms shown as a banner.
- Light, dark or follow-the-system theme, and a compact layout for a small corner window.
  The app adds a **SMALL** view (about half of COMPACT's height, for a strip at the screen edge)
  and an app size setting (MENU → VIEW, 50% to 200%).
- **STEADY** setting that stops all blinking, for people who are sensitive to flashing lights.
- Serial port picked from a menu in the page; the choice is saved on the server. On Windows an
  amp in **USB ID mode** (no COM port) is listed by its serial number and opened through FTDI's
  driver.
- Pick **Not connected** in the same menu to let another program use the port (a firmware update
  with SPE's Term, for example), and connect again with one click. No need to stop the server.
- Clear link status: **ONLINE**, **AMP OFF** (port fine, amp switched off; the readings are left
  empty) or **NO RESPONSE** (port missing or held by another program; hover for the reason).
- **Hotkeys** in the app: press OPERATE / STANDBY, power level and more from any program
  ([setting up](docs/MANUAL.md#hotkeys)).
- **Stream Deck keys** for OPERATE / STANDBY and power level, through the app
  ([setting up](docs/MANUAL.md#stream-deck-keys)).
- Installers for Windows, macOS, Linux PCs and Raspberry Pi. The server is one ~2 MB program
  with the web page built in, and nothing else to install.

| Amp settings | Amp info |
| --- | --- |
| ![Amp settings page](docs/images/web-settings-edit.png) | ![MENU → INFO](docs/images/web-info.png) |

| Native app | Compact view | Light theme |
| --- | --- | --- |
| ![SPE Dash app while transmitting](docs/images/native-transmit.png) | ![Compact web view](docs/images/web-compact.png) | ![SPE Dash app, light theme](docs/images/native-standby-light.png) |

| App SMALL view | SMALL, light |
| --- | --- |
| ![SPE Dash SMALL view](docs/images/native-small.png) | ![SPE Dash SMALL view, light](docs/images/native-small-light.png) |

## Install

Download the installers from the [Releases](../../releases) page. There are two parts:

| System | Server (on the computer wired to the amp) | App (any computer) |
| --- | --- | --- |
| Windows | `spe-server-setup-<ver>.exe` | `spe-dash-setup-<ver>.exe` |
| macOS | `spe-server-<ver>.pkg` | `SPE-Dash-<ver>.dmg` |
| Linux PC (Intel/AMD) | `spe-server_<ver>_linux-pc_amd64.deb` | `spe-dash_<ver>_linux-pc_amd64.deb` |
| Raspberry Pi (64-bit OS) | `spe-server_<ver>_raspberry-pi_arm64.deb` | `spe-dash_<ver>_raspberry-pi_arm64.deb` |

Optional, for a Stream Deck (Windows and Mac): `SPE-Dash-Stream-Deck.streamDeckPlugin`, see
[Stream Deck keys](#stream-deck-keys). For an Ulanzi D100H: `SPE-Dash-Ulanzi.zip`,
see [Ulanzi D100H keys](#ulanzi-d100h-keys).

**Linux PC or Raspberry Pi?** The file name says which: `linux-pc_amd64` is for ordinary PCs and
laptops with an Intel or AMD processor; `raspberry-pi_arm64` is for a Raspberry Pi running the
64-bit Raspberry Pi OS (and other 64-bit ARM Linux boards). Not sure? Run
`dpkg --print-architecture` on that computer: `amd64` means the Linux PC files, `arm64` the
Raspberry Pi files. `armhf` means 32-bit Raspberry Pi OS, which isn't supported: install the
64-bit Raspberry Pi OS (Pi 3, 4, 5 and Zero 2 W). The wrong file stops with *package
architecture (…) does not match system (…)*, and nothing is installed.

**On Linux and Raspberry Pi, install with `apt`**, not `dpkg -i`: it fetches the system packages the
app needs. In the folder with the downloaded file, for example:

```bash
sudo apt install ./spe-dash_<ver>_linux-pc_amd64.deb
```

Keep the `./`. The app needs a 64-bit desktop system: Ubuntu 20.04+, Debian 11+ or Raspberry Pi OS
bullseye or later. Details: [Installing the app on Linux](docs/MANUAL.md#installing-the-app-on-linux).

**With the server** (any number of dashboards, on any computer, phone or tablet):

1. Install the **server** on the computer connected to the amplifier's USB port. It starts at
   boot and, if exactly one USB serial port is present, uses it.
2. Open `http://<that computer's IP>:8080` in a browser, or install the **app** and enter the
   same address under **MENU → SERVER**.
3. If the dashboard shows the wrong port, pick the amp's port from the menu next to *ONLINE*.
   An amp in USB ID mode is listed by its serial number, after the COM ports.

**App only, local mode** (one dashboard, on the computer wired to the amp):

1. Install only the **app** on the computer connected to the amplifier's USB port.
2. Open **MENU → SERVER** and press **LOCAL PORT**.
3. Pick the amp's port (`COM3` or similar on Windows, `usbserial-…` on a Mac, `ttyUSB0` on
   Linux) from the menu at the top. The header turns **ONLINE**.

Or start it with the port on the command line, for example `SPE-Dash.exe --local=COM3`. The app
remembers the mode and the port. Only one program can open a serial port, so either close the
server (and KTerm) or share the port through a splitter such as VSPE. On Linux and Raspberry Pi
your user must be in group `dialout`. Details: [Local mode](docs/MANUAL.md#local-mode-no-server)
in the manual.

### Serial port speed

The server talks to the amp at a fixed speed for each model. There is no speed setting in the
dashboard, so anything between the server and the amp must run at this speed:

| Amplifier | Speed | Format |
| --- | --- | --- |
| 1.3K-FA | 115200 baud | 8N1, no flow control |
| 1.5K-FA and 1.5K-FA Taurus | 115200 baud | 8N1, no flow control |
| 2K-FA | 115200 baud | 8N1, no flow control |
| 1K-FA (original 1 kW model) | 9600 baud | 8N1, no flow control |

- **Amp connected straight to the server computer by USB** (the 1K-FA through a USB serial
  adapter on its RS-232 port): nothing to set. The server opens the port at the right speed
  itself; the speed in Windows Device Manager doesn't matter.
- **Splitter or virtual serial port** (VSPE, com0com, a network serial server): set its
  connection to the amp's real port to the speed above, and the virtual port too if it asks.
- **1K-FA:** its RS-232 link to the PC always runs at 9600. The baud rate in the amp's own CAT menu
  is for the radio's CAT connection and doesn't change it.
- The server works out the model on its own, trying both speeds until an amp answers. If a
  different amp is connected later, it notices and switches by itself. See
  [Serial port speed](docs/MANUAL.md#serial-port-speed) in the manual for details.

The **[user manual](docs/MANUAL.md)** explains every part of the screen, the controls, the tune
procedure, the alerts and sounds, the settings and troubleshooting.

## Security

The server has **no login**: anyone who can reach port 8080 can key the amplifier. Keep it on
your home network and don't forward the port from the internet, or set
`"httpHost": "127.0.0.1"` to allow only the server computer itself. The app's connection for the
Stream Deck can be reached only from the same computer. See the
[manual](docs/MANUAL.md#security).

## Building from source

| Part | Folder | How |
| --- | --- | --- |
| Shared amp code | `core/` (Rust) | built with the server and the app (serial link, protocols, settings) |
| Server | `server/` (Rust) | `cargo build --release`, or `server\build.cmd` / `server/build.sh` |
| App | `client/` (Rust, egui) | `client\build.cmd` (Windows), `client/build-mac.sh` (Mac) |
| Installers | `installers/` | `installers\windows\build-windows.cmd`, `installers/linux/build-linux.sh`, `installers/mac/build-mac-installers.sh` |

You need Rust from [rustup.rs](https://rustup.rs). The web page lives in `public/` (plain HTML,
CSS and JavaScript, no libraries) and is built into the server. To try the page and the app
without an amplifier, run the demo server, `node tools/mock-server.js tx` (after `npm install`),
and open `http://localhost:8099`. More in the manual's
[Building from source](docs/MANUAL.md#building-from-source) section.

## Hardware-aware backup and restore

[Identify the model, firmware and hardware layout over USB or COM](docs/serial-identification.md)

The desktop app's **Amp settings** panel can back up SET settings and CAT settings
for both inputs on supported 1.3K-FA, 1.5K-FA, 1.5K-FA Taurus and 2K-FA builds.
Use a client and server built from this source revision or later.

1. Put the amplifier in **STANDBY**. Leave the front panel and other controllers
   idle while SPE-dash navigates the menus.
2. Choose **READ SETTINGS**. Check the model, firmware and hardware information,
   then choose **SAVE BACKUP**. SPE-dash reads the other bank or input if needed.
3. To restore, select the saved backup, tick **confirm** and choose **RESTORE**.
   SPE-dash checks the connected amplifier again before changing banks or saving
   settings. It applies changes and verifies the result.

Two amplifiers running the same firmware can have different antenna tables.
SPE-dash records the full release, any series or hardware code shown on **SYSTEM INFO**,
and the bands visible under **SET → ANTENNA**. For example, some 1.3K-FA layouts
include 4 m and others omit it. A match confirms the observed layout, not a unique
amplifier identity. See the [hardware identification guide](tools/menu-lab/FIRMWARE.md#automatic-identification-for-backup-and-restore).

**Older backups and mismatches.** SPE-dash refuses a full restore if the profile
differs or the backup lacks the hardware record. Keep older files and make a fresh
backup on the original amplifier before changing any settings.

**What can change during a backup?** The identification check recorded no EEPROM
writes in 55 simulated configurations. A full backup can save the bank selection.
On a 2K-FA, reaching input 2 may require permission to switch COMBINER off briefly.
The backup excludes power tables and ATU tuning memories.

## Dual PIC32 firmware emulator

[SPE Startup Lab](https://github.com/danweecc/SPE-Startup-Lab) now has a standalone repository with 37 firmware profiles, a replacement CPU pair and a [hardware guide](https://github.com/danweecc/SPE-Startup-Lab/tree/main/hardware). The bundled copy and downloads below remain available for compatibility.

**Firmware research** · [29-build CAT and EEPROM guide](tools/startup-lab/CAT-29.md) · [Upgrade and rollback outcomes](tools/startup-lab/MIGRATION-29.md) · [Recovery LCD](tools/startup-lab/CAT-29.md#spe-recovery-primer) · [Package hashes and sources](tools/startup-lab/firmware-index-29.csv)

The source checkout includes a read-only virtual EEPROM decoder and a persistent update simulator. A successful simulated restore cannot establish recovery on hardware. Use private copies offline. Startup Lab v0.18.0 includes these tools.

**[Download SPE Startup Lab v0.18.0 (firmware-free ZIP)](https://github.com/danweecc/SPE-dash/releases/download/startup-lab-v0.18.0/SPE-Startup-Lab-v0.18.0.zip)**
· [Release notes](https://github.com/danweecc/SPE-dash/releases/tag/startup-lab-v0.18.0)
· [SHA-256 checksum](https://github.com/danweecc/SPE-dash/releases/download/startup-lab-v0.18.0/SPE-Startup-Lab-v0.18.0.zip.sha256)

**[SPE Startup Lab v0.18.0](tools/startup-lab/)** runs both amplifier applications together on a virtual board. [Start here](tools/startup-lab/GUIDE.md) for installation, a CAT-to-LCD walkthrough and a comparison of radio feedback with a connected, missing or slow ALC response. The existing [Menu Lab](#offline-menu-emulator) is still available for menu and settings work.

**Testing SPE-dash without an amplifier** — [Connect the graphical dashboard to Startup Lab](tools/startup-lab/DASH-CHECK.md) using the LAB port in this source tree. The guide covers USB serial, DTR and RTS, CAT inputs, settings tests and a firmware-free C example. Use Startup Lab v0.18.0 and build spe-server from this source tree. The packaged SPE Dash 0.5.13 predates LAB. [Native acceleration and benchmarks](tools/startup-lab/PERFORMANCE.md) cover the optional helper and 28-build comparison.

**New in Startup Lab 0.18.0** — [All 31 firmware packages](tools/startup-lab/FIRMWARE-REGISTER.md) are now recognized, including [two additional 1.5K-FA releases](tools/startup-lab/PK3-31.md). The catalogue covers 13 standard 1.3K-FA, nine standard 1.5K-FA, two 1.5K-FA Taurus, six 2K-FA and one 1K Taurus package. The original 1K-FA has no image in this collection. [Dashboard settings coverage](tools/startup-lab/FIRMWARE-REGISTER.md) varies by release.

* [Try the experimental C tuner](tools/startup-lab/EXPERIMENTS-31.md) without vendor firmware. Compare 216 paired trials across nine frequencies and three detector noise profiles. The optional early exit can shorten searches at the cost of a slightly higher final SWR.
* [Test a replacement CPU1 with the original CPU2](tools/startup-lab/c-lab/README.md). Both simulated CAT inputs reported the expected frequencies across all 31 packages with the PA inhibited. The test uses a separate virtual configuration store and leaves the amplifier EEPROM image alone.
* [Explore the hardware compatibility matrix](tools/startup-lab/HARDWARE-CYCLES.md) covering 155 simulated cold starts and 478 upgrade, downgrade and restart paths. [Compare dashboard performance](tools/startup-lab/DASHBOARD-TIMING.md) and [run distributed trials](tools/startup-lab/LCD-FLEET.md). Rebuild the optional native helper after upgrading.

![Startup Lab with simulated front panel and interprocessor trace](tools/startup-lab/live.png)

* **Asterisk on the standby LCD?** [See what the star means](docs/MANUAL.md#standby-asterisk), [compare undocumented functions by model](tools/startup-lab/UNDOCUMENTED.md#find-your-amplifier) and [check startup fault behaviour](tools/startup-lab/STARTUP-FAULTS.md).
* **SPI2 monitor** shows the virtual REMOTE ON input, the last report received by CPU1, its age and the value in CPU1 RAM. Dropped transfers are marked **DROPPED**. [Across 100 simulated outages on 25 builds](tools/startup-lab/SPI-LOSS.md), CPU1 kept using the last reported state. A stale hold blocked OFF. A stale release allowed shutdown and EEPROM writes. Restoring communication after release could start shutdown without another key press.
* Follow keys, LCD, LEDs, EEPROM and the SPI2 traffic between processors. Explore virtual power, faults, fans, frequency counting, antenna sweeps and heat. Peripheral coverage varies. The full RF bench uses selected 2026 V3 builds.
* [Explore the switching and protection findings](tools/startup-lab/SWITCHING.md), [ATU hysteresis](tools/startup-lab/studies/BANDS.md) and [calibration](tools/startup-lab/CALIBRATION.md). Try [a standalone MIPS routine](tools/startup-lab/GUIDE.md#build-and-test-your-own-logic) without SPE firmware.
* Extract the standalone ZIP, open **SPE-Startup-Lab-v0.18.0**, install the Python dependencies and run **panel.py**. Supply your own [matching package](tools/startup-lab/firmware-index-31.csv). Firmware is excluded.

![Simulated radio feedback and antenna connections](tools/startup-lab/radio.png)

> [!WARNING]
> Startup Lab is independent experimental software provided without warranty. Keep fault, switching and firmware experiments offline. The real bootloaders are missing and the analog models are uncalibrated. A successful simulation gives no assurance of safe RF operation, flashing or recovery. [Limits and guidance for owners](tools/startup-lab/GUIDE.md#what-owners-can-compare-on-their-own-amplifier).

## Undocumented functions and hidden menus

> [!WARNING]
> On 23 of 25 tested firmware packages, confirming **YES → SAVE** at the hidden settings warning recorded a persistent service flag before any adjustment. Some editors write calibration immediately and may skip the warning. A factory reset can erase ATU memories while leaving the flag and calibration intact.

[See key sequences and access conditions](tools/startup-lab/UNDOCUMENTED.md#key-sequences-and-access-conditions) or [recognize the warning, standby star and hidden screens](tools/startup-lab/UNDOCUMENTED.md). The guide explains which actions change EEPROM, why clearing history can have different effects and how to inspect the recorded screens without experimenting on a real amplifier.

## Offline menu emulator

**[Download SPE Menu Lab v1.4.0 (ZIP)](https://github.com/danweecc/SPE-dash/releases/download/menu-lab-v1.4.0/SPE-menu-lab-v1.4.0-tools.zip)**
· [Release notes and checksum](https://github.com/danweecc/SPE-dash/releases/tag/menu-lab-v1.4.0)
· [Source and documentation](tools/menu-lab/)
· [Menu Lab changelog](tools/menu-lab/CHANGELOG.md)

Menu Lab supports 38 firmware profiles for CAT and SET. ATU replay covers the original 11.

SPE Menu Lab is a standalone tool for exploring the Expert **CAT** and **SET** menus and **ATU memories**.
Press virtual front-panel keys, inspect the LCD and see which actions change stored
settings. It runs offline, without a dashboard server, serial port or amplifier.

The [firmware inventory by model](tools/menu-lab/MENU-PROFILES.md) lists the 38 profiles by date and their SPE-dash version keys. The ZIP includes a browsable atlas with 23,466 LCD frame examples. Live menu replay requires matching local firmware.

The [amplifier firmware changelog](tools/menu-lab/FIRMWARE.md) compares releases by
model and flags [power settings that can overwrite one another](tools/menu-lab/FIRMWARE.md#power-setting-reliability).
The [hardware compatibility guide](tools/menu-lab/FIRMWARE.md#hardware-series-and-firmware-compatibility)
explains why the same firmware can show different bands on different hardware series.
Selecting a series in Menu Lab simulates that hardware. Check with SPE before
installing firmware on a physical amplifier.

The [SWR and ATU firmware study](docs/swr-atu/README.md) compares 25 firmware
profiles. It covers warning tones, STANDBY protection, long tuning cycles and
what happens to the saved match when tuning succeeds or stops early.

| 1K-FA · CAT report for both inputs | 1.3K-FA · choosing a CAT interface |
| --- | --- |
| [![Simulated 1K-FA showing ICOM on input 1 and Kenwood on input 2](docs/images/menu-lab-1k.png)](docs/images/menu-lab-1k.png) | [![1.3K-FA firmware replay with ICOM highlighted in the SET CAT menu](docs/images/menu-lab-13k.png)](docs/images/menu-lab-13k.png) |

### Explore without firmware

Extract the ZIP into a new folder. Open either of these files in a browser without
installing Python or downloading firmware.

- **`SPE-menu-atlas.html`** lets you browse menu trees, compare LCD layouts across
  models and see what the keys do on each screen.
- **`SPE-EEPROM.html`** lets you step through 303 recorded procedures. Try
  **DISPLAY-down-up** to see why matching before-and-after values can hide writes.

<details>
<summary>View the EEPROM comparison showing two writes and zero net changes</summary>

![The backlight value returns to its original setting after two write requests](docs/images/menu-lab-audit.png)

</details>

### Run the interactive panel

Use Python 3.10 or later with Tk. Open a terminal in the extracted folder (or
`tools/menu-lab` in a source checkout) and run the following commands. Use
`python3` if that's the Python command on your system.

```sh
python -m pip install -r requirements.txt
python panel.py
```

The **1K-FA Series I and Series II/III** options work immediately. Press **CAT**,
then **Inspect** to decode the 35-byte STATUS packet for both inputs. These
[behavioral models](tools/menu-lab/SPE-1K-behavior.md) use SPE's manuals and
protocol guides. Their simulated saves cannot establish what a physical 1K-FA writes.

### Supply firmware for the other models

The public ZIP contains **no amplifier firmware**. To replay the menu code for a
**1K Taurus, 1.3K-FA, 1.5K-FA, 1.5K-FA Taurus or 2K-FA**, you only need the image for the
build you want to explore.

1. Find your model and exact filename in the [supported firmware index](tools/menu-lab/SPE-firmware-index.csv).
   Use a matching update file from SPE or your own archive. Extract the `.pk1`,
   `.pk2`, `.pk3`, `.pk4` or `.pk5` file if it came in a ZIP.
2. Create a folder named `firmware` beside `panel.py`. Copy the file directly into
   that folder, keeping its original name. For example, the June 2026 1.3K-FA build
   uses `firmware/08_06_26_A_V3.pk2`.
3. Select that build in the panel. Menu Lab checks the file's SHA-256 against
   the index. If the check fails, verify the model and release. Renaming a
   different image won't make it compatible.

If you already have a Menu Lab `SPE-firmware-reference.zip`, you can instead
place it unopened beside `panel.py`. An individual file in `firmware` takes precedence.

When upgrading from a version before v1.3.0, keep older virtual EEPROM files separate. Start a new
image for the selected build and series, then check the antenna, CAT and power
settings. The band count changed for some profiles.

To try a [virtual EEPROM comparison](tools/menu-lab/SPE-EEPROM.md), choose
**Mark before**, navigate the menu, then choose **Compare**. **New EEPROM**
creates a local file for settings you want to keep between sessions. The results
describe the emulated firmware paths. A test with no observed writes cannot
guarantee a read-only exit on real equipment.

### Explore and restore ATU memories in Menu Lab

Menu Lab v1.1.0 includes an [ATU memory browser](tools/menu-lab/ATU.md) for all
11 firmware profiles. Select **ATU memory…** to see the EEPROM address, relay
masks, inductance, capacitance and Lo/Hi setting for a frequency. The browser
uses each build's sub-band boundaries. It covers 154 independent sub-bands across
six simulated antenna positions and both banks (both inputs on the 2K-FA).
The 1K-FA behavioral models have no ATU firmware to run.

Try a round trip with a **Temporary** EEPROM.

1. Select **Bank B** or **Input 2**, **ANT6** and **60 m**. Enter **5487** in
   the simulated CAT frequency field and press Enter. Check for selector 275
   at address `0x1D039`.
2. Choose **Mark before**, then **Export ATU** to save all 1,848 records as JSON.
3. Adjust L or C, enable **Virtual TX**, leave the simulated reading at zero
   and press **TUNE / SAVE**. Choose **Compare** to see the changed bytes.
4. Choose **Import & simulate** and open your backup. Menu Lab skips matching
   records, uses short sequences of coarse and fine tuning keys, and verifies
   each save by recalling it. Review the changes before applying them to the
   virtual EEPROM. The backup must match the selected firmware profile.

The lab simulates antenna assignments, frequency selection and TX. It never
connects to a physical amplifier. A successful simulated save cannot establish
whether real hardware will save a match without RF drive.

## Offline backup and restore

The [Python prototype](tools/menu-settings/) saves the emulator's CAT and SET
settings to JSON and restores them by pressing virtual keys and checking the LCD.
It runs separately from the dashboard and has no connection to a physical amplifier.
(The dashboard itself does this on a real amp since 0.5.1: see
[Amp settings](docs/MANUAL.md#12-amp-settings-set-and-cat).)
Use a **source checkout of SPE-dash** for this example. The standalone Menu Lab
ZIP includes ATU restore. The CAT and SET prototype is in the repository only.

- **CAT** covers both inputs, including the radio interface, model, baud rate and,
  where supported, ICOM CI-V address, CAT mode or cable type.
- **SET** covers supported preferences, antenna assignments, bypass and receive
  settings across banks A and B on the 1.3K-FA, 1.5K-FA and Taurus. The 2K-FA
  has separate assignment grids for INPUT 1 and INPUT 2 and shared antenna policies.
  The original 1K-FA behavioral models are outside this prototype.

### Try a backup and restore

Use Python 3.10 or later. [Supply the matching firmware](#supply-firmware-for-the-other-models)
in `tools/menu-lab/firmware/`. This example uses build **7**, the 1.3K-FA file
`08_06_26_A_V3.pk2`. For another [build ID](docs/eeprom-study/README.md#build-coverage),
replace `7` in both the test and the Python example.

From the repository root, run the following in PowerShell. The test uses temporary
virtual EEPROM files and prints `PASS` on success.

```powershell
$env:SPE_LAB = (Resolve-Path tools/menu-lab).Path
$env:PYTHONUTF8 = '1'
python -m pip install -r "$env:SPE_LAB/requirements.txt"
cd tools/menu-settings
python test_scopes.py 7
python
```

On macOS or Linux, use `export SPE_LAB="$PWD/tools/menu-lab"` and
`export PYTHONUTF8=1` for the first two lines, then run the same Python and
`cd` commands.

At the Python prompt, create a new virtual image and save its settings. Use fresh
filenames to avoid changing an existing experiment. The code refuses to overwrite
an earlier backup. Press Enter on a blank line after the indented line.

```python
import json
from pathlib import Path
from engine import Engine
from lab import LabDevice

build = 7
lib = json.loads(Path(f"lib/{build}.json").read_text(encoding="utf-8"))
image = Path("experiment.json")
backup = Path("backup.json")
engine = Engine(LabDevice(build, image), lib)
with backup.open("x", encoding="utf-8") as file:
    json.dump(engine.read_all(), file, indent=2)
```

To try a change, open `experiment.json` in Menu Lab with **Open EEPROM** for the
same build. Toggle **BEEP** in SET, select **EXIT** to save, then close the panel.
Back at the same Python prompt, reopen the image, restore the backup and compare
the settings.

```python
saved = json.loads(backup.read_text(encoding="utf-8"))
engine = Engine(LabDevice(build, image), lib)
print(engine.restore_all(saved))
print("Settings match:", engine.read_all() == saved)
```

> [!IMPORTANT]
> **A full backup can write virtual EEPROM** because switching banks uses SAVE.
> Keep a copy of any existing image. On a 2K-FA with COMBINER on, accessing INPUT 2
> requires temporarily disabling COMBINER. Pass `allow_unlock=True` to both
> `read_all()` and `restore_all()` only if you want to permit that change.

The comparison checks visible settings on the same firmware. It cannot verify
hidden values or every EEPROM byte. See the [prototype guide](tools/menu-settings/README.md)
for CAT-only backups, firmware differences and tests, and the
[restore order](docs/amp-protocol.md#cat-and-set-restore-order) for cross-bank effects.

## Acknowledgements

What we know about these amplifiers came from these sources. Thank you to everyone who published
or shared them.

**From SPE** ([spetlc.com](https://www.spetlc.com/en/))

- The [Application Programmer's Guide, Rev. 1.1](https://www.spetlc.com/images/download/Application-Programmers-Guide-1.3K-2K-1.1.pdf)
  for the 1.3K-FA and 2K-FA: the serial frames, the STATUS command and the key codes. How SPE-dash
  uses it is described in [docs/amp-protocol.md](docs/amp-protocol.md).
- The 1K-FA protocol guides, [Rev. 1.0](https://www.spetlc.com/images/download/1K-FA/Expert-Protocol-EN.pdf)
  and [Rev. 2.0](https://www.spetlc.com/images/download/1K-FA/EXPERT_Protocol_2.pdf).
- The user manuals for the [1K-FA](https://www.spetlc.com/images/download/1K-FA/serie3/EXPERT1K-FA-EN-rev.3.2.pdf),
  [1.3K-FA](https://www.spetlc.com/images/download/1.3K-FA/User.Manual.EXPERT.1.3K-FA-EN-rev.3.2.Third.Series.pdf),
  [1.5K-FA](https://www.spetlc.com/images/download/1.5K-FA/User.Manual.EXPERT.1.5K-FA-EN-rev.3.2.Third.Series.pdf),
  [1.5K Taurus](https://www.spetlc.com/images/download/1.5K-FA_Taurus/User.Manual.EXPERT.1.5K-TAURUS.EN-rev.1.2.pdf)
  and [2K-FA](https://www.spetlc.com/images/download/2K-FA/EXPERT2K-FA-EN-rev.3.0.pdf).
- SPE's Term (KTerm) and Expert Console programs, whose behaviour showed us the power-on sequences
  and the LCD screen data, and the published firmware, for the menus, alarms and ATU.

**From other amateurs and the web**

- The [SPE Expert amplifiers group on groups.io](https://speexpertamps.groups.io/g/main), and its
  members for their test reports, logs and questions, the firmware archive, circuit board photos,
  supply voltage measurements ([1.3K-FA](https://speexpertamps.groups.io/g/main/topic/1_3k_fa_voltages/88556526),
  [1.5K-FA](https://speexpertamps.groups.io/g/main/topic/1_5k_series_2_what_s_your_v/87239052),
  [2K-FA](https://speexpertamps.groups.io/g/main/topic/121137467)) and the
  [2011 2K-FA schematics](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf),
  the electrical reference for the hardware emulator. Some of these need a group login.
- [spe-remote](https://github.com/vu2cpl/spe-remote) by VU2CPL and the
  [VU3ESV fork](https://github.com/VU3ESV/spe-remote), for the undocumented LCD commands and
  following the TUNE light.
- The [Taurus serial logs](https://github.com/lmacc/SPE-Expert-Amplifier-Remote-Console/issues/3)
  in the SPE Expert Amplifier Remote project, which showed that the Taurus uses the same protocol.
- [M9XDT's SPE firmware editor](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor) (AmpSuite),
  whose notes and firmware catalogue we checked our band and ATU tables against.
- [Expert Amps USA](https://expertamps.com/products/SPE-LAN-Box-Download-Info-c204641758), for the
  list of which firmware package belongs to which model.
- RF Solutions, for the announcements of the
  [Second Series](https://rfsolutions.com.au/wp-content/uploads/2017/05/SPE-Second-Series.pdf) and
  [Third Series](https://rfsolutions.com.au/wp-content/uploads/2017/05/SPE-Expert-Amplifiers-3rd-Series.pdf)
  hardware.
- The [1K-FA schematics](https://ok1hra.nagano.cz/Expert_Schematic_diagramsII.pdf) hosted by OK1HRA,
  which our notes on the original amplifier's boards and memory rely on.
- The photos of the circuit boards in SPE's FCC filings for the
  [1.3K-FA](https://fccid.io/2ADK5GC324809/Internal-Photos/Bottom-Wiew-Photos-of-all-Circuit-Boards-2466881)
  and [1.5K-FA](https://fccid.io/2ADK5GC324810/Internal-Photos/internal-photos-3431021).
- Data sheets, for reading the firmware and building the emulators: Microchip's PIC32MX (processors)
  and [MCP42010](https://cdn-reichelt.de/documents/datenblatt/A200/MCP42010_MIC.pdf) (ALC and supply
  control), [Toshiba's T6963C](https://www.futurlec.com/Datasheet/LED/T6963C.pdf) (LCD),
  [FTDI's FT232R](https://cdn.velleman.eu/downloads/29/infosheets/ft232r_datasheet.pdf) (USB),
  [Nexperia's 74HC4040](https://assets.nexperia.com/documents/data-sheet/74HC_HCT4040.pdf) (frequency
  counter), [AMD's Am29F010](https://ardent-tool.com/datasheets/AMD_Am29F010.pdf) (1K-FA program
  memory) and [Mean Well's RSP-3000](https://www.meanwell.com/Upload/PDF/RSP-3000/RSP-3000-SPEC.PDF)
  and RSP-2000 power supplies.

SPE, Expert and 1.3K-FA are names of SPE s.r.l. This project is independent and is not
affiliated with or endorsed by SPE. Use it at your own risk: it can switch your amplifier on and
off and put it into OPERATE.

## License

MIT. See [LICENSE](LICENSE).
