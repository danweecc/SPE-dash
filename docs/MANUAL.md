# SPE Expert Dashboard: user manual

This manual covers installing the server and the clients, every part of the dashboard, the tune
procedure, the alerts and sounds, the settings, and troubleshooting. The screenshots were taken
with the built-in demo server (`tools/mock-server.js`), so the values in them are examples.

Contents

1. [How the parts fit together](#1-how-the-parts-fit-together)
2. [Installing](#2-installing)
3. [The dashboard screen](#3-the-dashboard-screen)
4. [Controls](#4-controls)
5. [Tuning](#5-tuning)
6. [Alerts and sounds](#6-alerts-and-sounds)
7. [Warnings, alarms and connection states](#7-warnings-alarms-and-connection-states) · [Standby asterisk](#standby-asterisk)
8. [Themes and compact view](#8-themes-and-compact-view)
9. [The native app (SPE Dash)](#9-the-native-app-spe-dash) · [Hotkeys](#hotkeys) · [Stream Deck keys](#stream-deck-keys) · [Ulanzi keys](#ulanzi-keys)
10. [The dashboard in its own browser window](#10-the-dashboard-in-its-own-browser-window)
11. [Server settings](#11-server-settings)
12. [Amp settings (SET and CAT)](#12-amp-settings-set-and-cat)
13. [Security](#security)
14. [Troubleshooting](#14-troubleshooting)
15. [Building from source](#building-from-source)
16. [How it talks to the amplifier](#16-how-it-talks-to-the-amplifier)
17. [HTTP API](#17-http-api)

---

## 1. How the parts fit together

```
 SPE Expert ──USB (serial)── server computer ──── network ───┬── web browser: http://<server>:8080
 1.3K-FA                     spe-server, port 8080           ├── SPE Dash app (Windows / Mac / Linux)
                                                             └── phone or tablet browser
```

- The **server** (`spe-server`) runs on the computer whose USB port is connected to the
  amplifier's USB port. It is the only program that talks to the amp. It polls the amp's status,
  sends key presses, and serves the dashboard on port **8080**.
- **Clients** show the dashboard: a web browser pointed at `http://<server-ip>:8080`, or the
  native **SPE Dash** app. Clients can run on the server computer itself or anywhere on the
  network, and as many as you like can be open at once. Every client sees the same state, and a
  key pressed in one shows its effect in all of them.

Or, with only one computer and no server:

```
 SPE Expert ──USB (serial)── computer running the SPE Dash app (local mode)
```

- In [local mode](#local-mode-no-server) the **SPE Dash** app opens the amp's serial port
  itself, with the server's own serial code, and no server is needed. It's one dashboard on the
  computer wired to the amp: no web page and no other clients.

A [Stream Deck](#stream-deck-keys) or an [Ulanzi D100H](#ulanzi-keys) can press OPERATE / STANDBY and the power level through the
**SPE Dash** app on the same computer, whichever of the two ways that app is connected.

The amp's USB port is a serial port: `COM3` or similar on Windows, `/dev/ttyUSB0` on Linux,
`/dev/cu.usbserial-…` on a Mac.

### Serial port speed

The server talks to each model at a fixed speed. There is no speed setting in the dashboard or
on the command line, so anything between the server and the amp has to run at this speed:

| Amplifier | Speed | Format | Protocol (`ampProtocol`) |
| --- | --- | --- | --- |
| 1.3K-FA | 115200 baud | 8N1, no flow control | `fa` |
| 1.5K-FA and 1.5K-FA Taurus | 115200 baud | 8N1, no flow control | `fa` |
| 2K-FA | 115200 baud | 8N1, no flow control | `fa` |
| 1K-FA (the original 1 kW model) | 9600 baud | 8N1, no flow control | `1k` |

- **Amp connected straight to the server computer** (its USB port, or for the 1K-FA its RS-232
  port through a USB serial adapter): nothing to set. The port shows up as a COM port, and the
  server opens it at the speed in the table each time. The speed shown in Windows Device Manager's port properties is
  only a default for programs that don't choose one, and the server always chooses.
- **Port splitter or virtual serial port** (VSPE, com0com, a network serial server and so on):
  set the splitter's connection to the amp's real port to the speed in the table. The server
  opens the virtual port at the same speed, so set the virtual port to it as well if your
  splitter asks.
- **Model detection** is automatic. While no amp answers, the server asks about once a second on
  the 1.3K/1.5K/2K-FA protocol at 115200 baud, and follows every second request at once with one on
  the 1K-FA protocol at 9600 baud. Whichever answers is saved as `fa` or `1k` in `config.json`,
  and the log says `detected the …`.
- **Changing amps**: nothing to set. The saved type is asked first from then on, and the other type
  only in the gaps, so ONLINE comes up within about a second of the amp answering, and a different
  amp is found within about 2 seconds. After POWER ON the server asks four times a second, for 10 seconds.

`baudRate` in `config.json` (default 115200) changes the speed used for the 1.3K/1.5K/2K-FA. Leave
it at 115200 unless your amp or splitter needs something else. The 1K-FA always uses 9600:
SPE's protocol documents for both of its series fix the PC link at that speed. The baud rate in
the amp's CAT menu (1200 to 9600) is for the radio's CAT connection and doesn't change it.

### USB ID mode (FTDI D2XX, Windows)

The amp's USB port is an FTDI chip. In **USB ID** mode Windows makes no COM port for it. Programs
open the chip directly through FTDI's D2XX driver, by its serial number (the USB ID). SPE's
`Term_…_USB` programs work this way.

The server and the app (in local mode) support this on Windows. The amp shows up in the port
menu after the COM ports, by its serial number and labelled *USB ID*, for example
*A6008XYZ (SPE EXPERT, USB ID)*. Pick it like any other port. On the command line or in
`config.json`, write it as `FTDI:` plus the serial number, for example `--serial FTDI:A6008XYZ`
or `"serialPort": "FTDI:A6008XYZ"`.

**Is my amp in USB ID mode?** Open Device Manager. If the amp shows up under *Ports (COM & LPT)*
as *USB Serial Port (COMx)*, it isn't: use that COM port. If there is no COM port for it, but
*Universal Serial Bus controllers* lists a *USB Serial Converter* that comes and goes with the
amp's USB cable, it is.

**Turning USB ID mode on or off.** USB ID mode is a Windows driver setting, not an amp setting:

1. Open **Device Manager** (right-click the Start button).
2. Open **Universal Serial Bus controllers** and double-click the amp's **USB Serial Converter**
   (if there are several, it is the one that disappears when you unplug the amp's USB cable).
3. On the **Advanced** tab, untick **Load VCP** to turn USB ID mode on (no COM port), or tick it
   to turn it off (the COM port comes back). Click **OK**.
4. Unplug the amp's USB cable and plug it back in, so the change takes effect.
5. In the dashboard's port menu, pick the amp: by its serial number in USB ID mode, or its COM
   port otherwise.

| Web page (amp switched off) | App: the port menu |
| --- | --- |
| ![Amp in USB ID mode, switched off: the port menu shows its serial number](images/web-offline.png) | ![The app's port menu with the amp listed by its USB ID](images/native-usb-id-menu.png) |

- It needs FTDI's Windows driver, which provides `ftd2xx.dll`. Windows normally installs it when
  the amp is first plugged in. Without it, no USB IDs appear.
- A D2XX connection holds the chip, so only one program can use the amp at a time. A splitter
  such as VSPE can't share it (VSPE needs a COM port). To share the amp, turn USB ID mode off so
  the COM port comes back.
- A chip that also has a COM port is listed both ways: as the COM port, and by its USB ID
  labelled *same as COMx*. Either works, but not both at once.
- If a USB ID can't be listed, the last line of the port menu says why: FTDI's driver file can't
  be loaded, or another program (such as SPE's Term) has the amp open. What the driver found is
  also in the log (`USB ID (FTDI D2XX): …`), and `spe-server --list-ports` shows it.
- On a Mac, Linux or a Raspberry Pi, the system's own FTDI driver should still make a serial port
  (`/dev/cu.usbserial-…`, `/dev/ttyUSB0`) in USB ID mode. Use that port as usual.

## 2. Installing

### The server

Install it on the computer connected to the amplifier. Download the installer for that system
from the project's Releases page:

| System | Installer | Runs as | Settings and log |
| --- | --- | --- | --- |
| Windows | `spe-server-setup-<ver>.exe` (needs admin) | scheduled task "SPE Dashboard" (SYSTEM), plus a firewall rule | `C:\ProgramData\SPE Dashboard\config.json`, `logs\` |
| macOS | `spe-server-<ver>.pkg` | launchd daemon `local.spe-server` | `/Library/Application Support/SPE Dashboard/` |
| Linux PC (Intel/AMD) | `spe-server_<ver>_linux-pc_amd64.deb` | systemd service `spe-server` (own user, group `dialout`) | `/var/lib/spe-server/`; also `journalctl -u spe-server` |
| Raspberry Pi (64-bit OS) | `spe-server_<ver>_raspberry-pi_arm64.deb` | as Linux | as Linux |

**Linux PC or Raspberry Pi?** The file name says which: `linux-pc_amd64` is for ordinary PCs and
laptops with an Intel or AMD processor; `raspberry-pi_arm64` is for a Raspberry Pi running the
64-bit Raspberry Pi OS (and other 64-bit ARM Linux boards). Not sure? Run
`dpkg --print-architecture` on that computer: `amd64` means the Linux PC files, `arm64` the
Raspberry Pi files. `armhf` means 32-bit Raspberry Pi OS, which isn't supported: install the
64-bit Raspberry Pi OS (Pi 3, 4, 5 and Zero 2 W). The wrong file stops with *package
architecture (…) does not match system (…)*, and nothing is installed.

The server starts at boot (before anyone logs in) and restarts itself if it stops.

- **First run**: with exactly one USB serial port present, the server uses it. Otherwise pick
  the port in the dashboard's port menu (it's saved). The Windows installer also asks for the
  serial port and the dashboard port.
- **Linux**: `sudo apt install ./spe-server_<ver>_raspberry-pi_arm64.deb` on a Raspberry Pi, or
  `./spe-server_<ver>_linux-pc_amd64.deb` on a PC (apt fetches anything missing).
  Remove with `sudo apt remove spe-server`; `purge` also deletes the settings. The server runs
  on any Linux.
- **Mac**: remove the server with `sudo spe-server-uninstall`. The Mac files aren't notarized:
  the first time, right-click > Open, or allow them in System Settings > Privacy & Security.

After editing `config.json` by hand, restart the server:

| System | Restart command |
| --- | --- |
| Windows (admin) | `Restart-ScheduledTask "SPE Dashboard"`, or reboot |
| macOS | `sudo launchctl kickstart -k system/local.spe-server` |
| Linux | `sudo systemctl restart spe-server` |

### The clients

- **Browser**: nothing to install. Open `http://<server-ip>:8080`. On the server computer
  itself, `http://localhost:8080` works.
- **SPE Dash app**: `spe-dash-setup-<ver>.exe` (Windows, no admin needed), `SPE-Dash-<ver>.dmg`
  (Mac), `spe-dash_<ver>_linux-pc_amd64.deb` (Linux PC) or `spe-dash_<ver>_raspberry-pi_arm64.deb`
  (Raspberry Pi, 64-bit OS). On Linux, install it with `apt`: see
  [Installing the app on Linux](#installing-the-app-on-linux). After the first start, enter the
  server's address under **MENU → SERVER** (see [section 9](#9-the-native-app-spe-dash)). On
  the computer wired to the amp, the app can also run with no server at all: see
  [Local mode](#local-mode-no-server).
- **Stream Deck plugin** (optional, Windows and Mac):
  `SPE-Dash-Stream-Deck.streamDeckPlugin`, for the computer that has the Stream Deck and the SPE
  Dash app. See [Stream Deck keys](#stream-deck-keys).
- **Ulanzi Studio plugin** (optional, Windows and Mac): `SPE-Dash-Ulanzi.zip`, for
  the computer that runs Ulanzi Studio and the SPE Dash app. See [Ulanzi keys](#ulanzi-keys).

Use the server's **IP address** rather than its name if your router's DNS doesn't answer for
local names. A `.local` name then resolves only through mDNS, which can return an IPv6
link-local address other computers can't reach, and the page stays blank or shows "refused to
connect". Reserve the server's IP address in the router so it doesn't change.

### Installing the app on Linux

**What it needs**

- A 64-bit system with a desktop (X11 or Wayland): an Intel or AMD PC, or a 64-bit ARM computer
  such as a Raspberry Pi.
- Ubuntu 20.04 or later, Debian 11 or later, Raspberry Pi OS (64-bit) bullseye or later, or another
  system that uses .deb packages with glibc 2.31 or later (`ldd --version` shows it).
- A few system packages, which `apt` installs for you: `libasound2` (called `libasound2t64` on newer
  systems) for sound, and `libx11-6`, `libx11-xcb1`, `libxcursor1`, `libxi6`, `libxkbcommon0` and
  `libxkbcommon-x11-0` for the window.

**Install or update.** Open a terminal in the folder with the downloaded file and use `apt`:

```bash
cd ~/Downloads
sudo apt update
sudo apt install ./spe-dash_<ver>_linux-pc_amd64.deb        # Linux PC
sudo apt install ./spe-dash_<ver>_raspberry-pi_arm64.deb    # Raspberry Pi
```

- Use only the line for your computer, with the version number in place of `<ver>`.
- Keep the `./` in front of the file name. Without it, `apt` looks for the package on the internet
  and doesn't find it.
- A newer version installs over the old one the same way. Your settings are kept.
- A last line about the download being *performed unsandboxed as root* is harmless.

**Use `apt`, not `dpkg -i`.** `dpkg` doesn't fetch missing packages: it stops with *dependency
problems*. If that happened, run `sudo apt --fix-broken install`, which fetches them and finishes the
installation.

Start the app from the applications menu (*SPE Dashboard*), or with `spe-dash` in a terminal. Remove it
with `sudo apt remove spe-dash`.

**Windows Subsystem for Linux (WSL).** The app works there too, but on a Windows PC the Windows app is
the better choice. From 0.5.22 the app opens its window through X11 under WSL, because WSL's own
display program can crash with a Wayland window and take the app with it. For that it needs
`libxkbcommon-x11-0`, which `apt` installs.

### Running without installing

The server is a single program with the web page built in. Copy `spe-server.exe` (or the Linux
or Mac binary) anywhere and run it; on its first run it writes `config.json` next to itself
with the default settings:

```powershell
.\spe-server.exe          # then open http://localhost:8080, or http://<this-pc>:8080 from the network
```

A copy run this way doesn't start with the computer. For that, use the installer.

## 3. The dashboard screen

![The dashboard in STANDBY](images/web-standby.png)

### Header

| Item | What it shows |
| --- | --- |
| **SPE EXPERT 1.3K-FA** | the model the amp reports (1.3K-FA, 1.5K-FA, 1.5K-FA Taurus, 1K-FA Taurus or 2K-FA); the meters below scale to it |
| **ONLINE** pill | the link to the amp: green ONLINE, red when the amp doesn't answer or the port is closed (see [section 7](#7-warnings-alarms-and-connection-states)). Hover over it for link statistics: the share of unanswered requests over the last minute and the totals since the server started |
| Port menu | the serial port the server uses. Open it to pick another; the list is refreshed each time (USB plugged in or out) and the choice is saved |
| **AUTO / DARK / LIGHT** | theme ([section 8](#8-themes-and-compact-view)) |
| **COMPACT / FULL SIZE** | layout ([section 8](#8-themes-and-compact-view)); the app also has **SMALL** ([section 9](#compact-and-small-views-and-app-size)) |
| **SOUND ON / OFF** | audio alerts ([section 6](#6-alerts-and-sounds)) |
| **MENU** | a drop-down with five tabs: **KEYS** (tuner and menu keys, and AMP SETTINGS…), **AUDIO** (alert settings and tests), **TEMP** (temperature units and the [temperature log](#temperature-log)), **VIEW** ([flashing on or off](#flashing)) and **INFO** ([amp information](#amp-information-menu--info)). Keys pressed in it leave it open; click outside it or press Esc to close it |
| Mode chip | **OPERATE** (red), **STANDBY** (green, blinking), **ARMED** / **TUNING** (amber, blinking). To stop the blinking, see [Flashing](#flashing) |
| **RX / TX** | red **TX** while the amp is transmitting |

### Meters

![Meters while transmitting](images/web-transmit.png)

- **OUTPUT**: output power in watts, with a peak marker that holds for 1.5 s and then falls
  back smoothly (`pk` shows its value). The full scale follows the model and its power level:

  | Model | LOW | MID | HIGH |
  | --- | --- | --- | --- |
  | 1.3K-FA | 500 W | 900 W | 1300 W |
  | 1.5K-FA (and Taurus) | 500 W | 1000 W | 1500 W |
  | 2K-FA | 500 W | 1000 W | 2000 W |
  | 1K-FA | HALF 600 W | | FULL 1000 W |
  | 1K-FA Taurus | HALF 500 W | | FULL 1000 W |
- **SWR ANT**: the SWR at the antenna connector. **SWR ATU**: the SWR the amplifier sees after
  the tuner. Both bars run from 1.0 to 3.0, turn amber at 1.5 and red at 2.0. They show `—`
  when the amp isn't transmitting, and `∞` with a full bar when the amp reports an infinite SWR
  (31 or more).
- **V PA** and **I PA**: PA supply voltage (0 to 60 V) and current (0 to 50 A on the 1.3K-FA,
  60 A on the 1.5K-FA, 80 A on the 2K-FA).
- **TEMP**: the highest of the amp's temperature sensors, with its unit (°C or °F); amber from
  60 °C (140 °F), red from 75 °C (167 °F); the bar runs to 90 °C (194 °F). See
  [Temperature units](#temperature-units).

### Temperature units

The amp can show its temperatures in °C or °F (a setting in its SET menu), and its status reply
uses the same unit, but it doesn't say which one. So the server works it out:

- **Auto** (the default): the first temperature reading after the amp comes on decides. **Below
  58 it's °C, 58 or more it's °F.** A working amp runs at most in the mid-50s °C, and 58 °F is a
  cold room (about 14 °C), so the two don't overlap in practice. It is guessed again each time the
  amp comes back on, in case its setting was changed.
- **°C** or **°F**: set it yourself if Auto guesses wrong (for example an amp in °F starting up in
  a room colder than 58 °F). Your choice always wins over the guess.

A second-series 1K-FA (firmware 07_07_07_M and later) reports its unit, so Auto uses that instead
of guessing.

Change it under **MENU → TEMP** on the web page, or **MENU → SERVER** in the native app.
It is saved on the server (`tempUnit` in its settings file), so every client shows the same. With
Auto, the page shows what was guessed, e.g. "Auto (guessed °C)", and the server log has a line
like `temperature unit: °C, guessed from the first reading (31)`.

### Temperature log

The web page can record temperatures, PA voltage, current and RF status while you operate. Open
**MENU → TEMP**, choose **START LOG**, and later **SAVE CSV**. The log lives only in that browser tab:
save it before you close the tab. Recording sends nothing to the amp. The native app doesn't have it.
The CSV fields are in the [README](../README.md#passive-thermal-logging).

### Information tiles

**BAND**, **INPUT** (1 or 2), **ANTENNA** (TX antenna, plus the RX antenna if a separate one is
selected), **ATU** (ATU ON, BYPASS, TUNABLE ANT …), **POWER LVL** (LOW, MID, HIGH) and **BANK**
(memory bank A or B; the 2K-FA and 1K-FA have no banks and show `—`).

On the **1K-FA**, POWER LVL shows HALF or FULL and the POWER key toggles between them; the ATU
tile shows `—` (it doesn't report the tuner state), BACKLIGHT ON/OFF aren't available, and in
OPERATE the SWR is worked out from forward and reflected power (the amp reports its gain there
instead of SWR).

### Footer

The serial port, when anything last changed, and the server's version (hover for its build
time). The server pushes updates only when a value changes, so "last change" tells you how
fresh the screen is.

## 4. Controls

All keys act exactly like the amp's own front-panel keys. A key is sent once; the screen shows
its effect about 60 ms later. Keys are greyed out while the amp is off or the port is closed.

| Button | Key | Notes |
| --- | --- | --- |
| **GO OPERATE / GO STANDBY** | OPERATE | the label says what pressing it will do; the mode chip in the header shows the current mode |
| **TUNE** | TUNE | only in STANDBY and with no signal present; see [section 5](#5-tuning) |
| **INPUT** | INPUT | switch between input 1 and 2 |
| **BAND −** / **BAND +** | band keys | |
| **ANT** | ANT | step through the antennas |
| **POWER L/M/H** | POWER | step through LOW, MID, HIGH |
| **POWER ON** | (control lines) | during FA shutdown this becomes QUEUE ON, then CANCEL ON |
| **SWITCH OFF** | OFF | asks for confirmation first |

Open **MENU → KEYS** in the header for the rest of the front panel (the native app has the same
MENU):

![MENU open on the KEYS tab](images/web-keys-open.png)

**L −**, **L +**, **C −**, **C +** (manual tuner adjustment), **DISPLAY**, **◀**, **▶**,
**BACKLIGHT ON** and **BACKLIGHT OFF**.

**FlexRadio drive limit.** With the amp's CAT set to FLEX-RADIO and the amp in OPERATE, not
transmitting, **◀** and **▶** change how much drive the amp allows from the radio, as a percentage
(0-100) saved for each band and power level (L/M/H). The amp shows it as `PC:031` for about
3 seconds.

When the amp shows it, a **RADIO DRIVE LIMIT** pop-up opens to help you set it. It has its own
◀ ▶ keys, the limit, the output power against the selected level, and a line saying what to do
next, following SPE's manual ("ALC with Flex-Radio"):

1. Start with a low limit, for example 10%. The first arrow press only shows the current one.
2. Wait about 3 seconds for the amp's display to clear.
3. Transmit (CW or RTTY) and check the output. The pop-up keeps the highest reading.
4. Stop, and raise the limit in small steps if you want more.

It warns if the output goes above the selected level or the amp reports too much drive. **CLOSE**
hides it until the next arrow key. After a band or power level change it shows "—" until you press
an arrow again, because each has its own limit. In the app's COMPACT and SMALL views the window
grows so that the pop-up sits below the readouts. The pop-up opens for arrow keys pressed in the
dashboard, not for those on the amp's front panel. The 1K-FA doesn't send its screen, so there the
arrows work but the value shows only on the amp.

![The drive limit pop-up in the app's SMALL view](images/native-small-drive-limit.png)

**AMP SETTINGS…** opens the settings page: see [section 12](#12-amp-settings-set-and-cat). It's
greyed out unless the amp is on and in STANDBY, and the line under it says why.

**There is no SET or CAT key.** The dashboard doesn't show the amp's menu screens, and while a
menu is open the amp ignores OPERATE and the other keys, so those two keys are left out (the server
refuses them too, if an older app sends them). To read or change the SET and CAT settings, use
**AMP SETTINGS…**, which drives the menus for you and checks every step on the amp's screen
([section 12](#12-amp-settings-set-and-cat)). SPE's Term software (KTerm) can still be used
alongside; it can share the port with the server (see
[Sharing the port with KTerm](#sharing-the-port-with-kterm)).

**If the amp is left in a menu**, it ignores OPERATE until the menu is closed. When you press
OPERATE and the amp stays in STANDBY for 2.5 seconds, the server checks the amp's screen. If a
menu is open (on a 1.3K, 1.5K or 2K-FA it reads the screen; on a 1K-FA its status says so), it
presses DISPLAY once to close the menu and then OPERATE again. If no menu is open, it doesn't
press DISPLAY (outside a menu that only cycles the display), and the dashboard shows "OPERATE
refused". Settings you were changing in that menu are not saved.

### Power on and off

- **POWER ON**: the amp's protocol has no "on" command. Like SPE's own software, the server
  pulses the USB port's control lines (DTR high then low with RTS high, wait 1 s, then DTR high
  and RTS low, then both released). The amp answers about 3 s later and the dashboard plays the
  power-on chime.
  A 1K-FA gets the signal SPE's Expert Console uses instead, and answers after about 5 seconds.
  On the second and third series, DTR works as the power switch, so SPE Dash holds it on. **Until
  you use SWITCH OFF, the amp's own OFF key doesn't work, and the amp turns off if you close the
  app (with a local port), stop or restart the server, or pick another port or Not connected.**
  This doesn't apply if you switched the amp on at its front panel. The first series gets a short
  pulse and isn't held on. If no amp answers within 9 seconds,
  the server tries the other type's signal once, for an amp that was changed while off.
- **SWITCH OFF** sends the OFF key after you confirm. On a 1K-FA, SPE Dash first releases DTR if it is holding the line. A user [confirmed both power actions on hardware](1k-remote-power-on.md#hardware-confirmation).
- The amp **refuses to switch off while something holds it on**, such as KTerm with the port
  open, or an external controller on the amp's other serial port. It then reports warning R
  ("POWER SWITCH HELD BY REMOTE") and the dashboard shows "OFF refused".
- During the Morse 73 shutdown on dual-PIC32 models, **QUEUE ON** requests one restart.
  **CANCEL ON** withdraws it. A serial disconnect cancels the request. Closing a browser tab does not.
  If **UNCONFIRMED** appears, check other REMOTE ON sources before retrying. **LCD ONLY**
  reports a responding 2K-FA standby screen without live STATUS readings. See the
  [power guide](power-sequencing.md) for timing and limitations.
- After opening the port, the server lowers RTS before DTR (Windows raises DTR when a port is
  opened), so the dashboard itself never holds the amp on, except a second- or third-series 1K-FA
  after POWER ON (see above).

## 5. Tuning

The amp's TUNE key is a toggle, works only in STANDBY, and arms the tuner only while no signal is
present. The amp's status reply has no "tuning" flag, so around a tune the server also reads the
amp's LCD data to follow the front-panel **TUNE LED**. The dashboard walks you through it:

| Step | What you see |
| --- | --- |
| 1. Press **TUNE** in STANDBY | the mode chip blinks **ARMED** and the button becomes **CANCEL TUNE** |
| 2. Send a carrier from the radio within about 3 s | the chip shows **TUNING** and the button shows the live ATU SWR, e.g. "TUNING… SWR 1.85" |
| 3. The tuner finishes | two rising notes and a green banner **TUNE DONE · STOP TRANSMITTING · SWR ATU x · ANT y** while your carrier is still on |

| Armed | Tuning (native app) | Done |
| --- | --- | --- |
| ![Armed](images/web-tune-armed.png) | ![Tuning](images/native-tuning.png) | ![Done](images/web-tune-done.png) |

Other outcomes, shown as a banner for 12 seconds (or until you click it):

| Banner | Meaning | Sound |
| --- | --- | --- |
| TUNE ENDED · SWR ATU x TOO HIGH | the tuner finished above your SWR warning threshold | warning |
| TUNE CANCELLED | you pressed CANCEL TUNE | none |
| TUNE TIMED OUT: NO CARRIER DETECTED | no carrier within about 3 s, so the amp cancelled | warning |
| TUNE FAILED: NO POWER FROM THE RADIO | the amp saw no drive power | warning |
| TUNE DIDN'T ARM (IT ARMS ONLY WITH NO SIGNAL PRESENT) | TUNE pressed while a signal was present | none |
| STILL TUNING AFTER 20 S · SWR ATU x | the tune is taking long (e.g. SWR reads infinite); it keeps following | warning |
| TUNE STOPPED: AMP NOT RESPONDING | the amp stopped answering during a tune | warning |

A TUNE pressed on the amp's front panel, or from KTerm, shows the same way (ARMED at once, then
TUNING and a result banner). The server also logs every tune: `tune armed (front panel or
another program)`, `tune: carrier on, tuning`, and how it ended, e.g. `tune ended after 3.1 s with
no carrier (timed out or cancelled)` or `tune ended after 4.2 s: SWR ATU 1.20, ANT 1.35`.

TUNE is greyed out in OPERATE ("press GO STANDBY first") and while transmitting, except to
cancel. A tune started from the amp's front panel is shown once the carrier is on.

### Fine-tuning the ATU match

The amp's own tuner stops at a match that is good enough. Fine-tuning looks for a better one: it
steps L and C on the amp's MANUAL TUNE page while you transmit a low-power carrier, and saves the
setting with the lowest SWR in the amp's ATU memory for that frequency.

Open it from **MENU → KEYS**: **FINE-TUNE ATU…** in the app, **FINE-TUNE…** on the web page.

| App | Web page |
| --- | --- |
| ![Fine-tuning in the app](images/native-finetune.png) | ![Fine-tuning on the web page](images/web-finetune.png) |

**What you need**

- A 1.3K-FA with firmware 09_11_21_B_V3. Other models and firmware versions are refused, because
  their MANUAL TUNE pages haven't been checked.
- The amp in STANDBY, on its normal screen, with the ATU on for this antenna and the frequency
  coming from CAT.
- An antenna SWR of 3.5 or less.
- 10 to 20 W from the radio. With 5 W the amp's SWR reading can be too coarse to compare settings.

**How to do it**

1. Press **START** and wait for **TRANSMIT NOW**.
2. Transmit a steady carrier. Everything, saving included, happens in this one transmission of
   at most 25 s. The amp can only write a match to its memory while there is a signal, so
   saving and REVERT both need you to transmit.
3. Stop when it says **STOP TRANSMITTING**. The amp's memory is then read back, and the result is
   **SAVED** with both SWR values, or **Nothing better found**.

If time ran out, **CONTINUE** looks further on another transmission without trying the same
settings again. To go back to an old match, open the **REVERT** tab: it lists the earlier saves,
also when nothing better was found. **REVERT** on one stores its old match again, even if its SWR
is higher. It needs the same frequency, antenna and bank, and one short
transmission.

**When it saves.** Only if the new match is clearly better. Right before saving it reads the stored
match and the new one once more. It saves nothing if the new one is equal or worse, if the power
changed between the readings, if the SWR drifted by as much as the gain, or if the amp's meter
shows 0 W. **STOP**, an early end of the carrier and any error also save nothing, and the amp
goes back to its stored match.

**It stops by itself** when the amp shows a warning, alarm or CAT ERROR, goes to OPERATE, changes
band, antenna or ATU memory, reads more than 30 W, or reads an SWR above 5.

**More than one window.** All dashboards show the same run, and any of them can stop it. Only one
runs at a time, and the other keys are off meanwhile. If the window that started it is closed or
loses its connection for 5 s, the run stops unsaved. That window then says STOP TRANSMITTING.

**ATU OFF ≈** is the antenna's own SWR: about what the amp would see with the ATU off. If it is the
lowest of the three, the antenna may be better off without the ATU.

If the server or the app is killed during a run, the amp can stay on its MANUAL TUNE page with an
unsaved setting. Press **DISPLAY** to go back to the stored match.

## 6. Alerts and sounds

Sounds are generated by the client (the browser's Web Audio API, or the app's own audio), so
there are no sound files, no dialogs, and nothing blocks the screen.

| Event | Sound |
| --- | --- |
| **High SWR** while transmitting: ATU SWR at or above your threshold (default 2.0), antenna SWR at or above 5.0, or an SWR alarm from the amp | two-tone beep, repeated every second while it lasts |
| **Amp alarm** (SWR exceeding limits, input overdriving, protection, overheating, combiner) | fast high-low siren, four times |
| **Dropped to STANDBY** while the amp stays on | three quick beeps, and the mode chip shows STANDBY |
| **Amp on** (starts answering) | rising three-note chime |
| **Amp off** (stops answering, about 4 s after switch-off) | falling three-note chime |
| **Band change** | short click |
| **Tune done** | two rising notes |
| Tune failed, timed out or ended with high SWR | warning beep |

![High SWR while transmitting](images/web-high-swr.png)

Details:

- **High SWR**: in STANDBY the amp gives its own SWR warning from a fixed SWR of about 1.7. It's
  shown and sounded only when the SWR is also at your threshold, so set the threshold to 1.5 or
  1.8 to be warned that early. (The 1K-FA's warning is about reverse power and always counts.)
- **High SWR** is silent during a tune, when a high SWR is normal, and the amp's SWR warning
  isn't shown then. An SWR *alarm* from the amp still sounds, and a tune that ends with a high SWR
  gives the warning beep.
- **Dropped to STANDBY** is silent if you pressed GO STANDBY in that same window within the last
  5 seconds; a press from another window, KTerm or a hardware controller still beeps. A tune never
  triggers it (the amp drops to STANDBY for a tune). It's also skipped right after the alarm
  siren, which already says why.
- **Amp alarm** plays once per new alarm, not for an alarm from before the page or app opened.
- **Amp on/off**: the dashboard can't tell "switched off" from "stopped answering", so a lost
  link also plays the off chime. There's no chime when a page loads, when you switch ports, or
  when the server restarts.
- **Band change** doesn't click on page load or when the amp comes online.
- The **SOUND** button switches all alerts off and on (on by default). Under **MENU → AUDIO**
  (web page and app) you can choose the ATU SWR threshold (1.5, 1.8, 2.0, 2.5,
  3.0) and play each sound with the **TEST** buttons. A test also switches alerts on, so a test
  you hear means alerts will play. Settings are kept per browser, or per app installation.

### Browsers that block sound

Browsers block audio until you interact with a page. If audio is still blocked, the dashboard
shows an amber bar ("The browser is holding audio alerts until you click or press a key on this
page") and the SOUND button turns amber; the first click or key press anywhere starts audio. To
skip that step, allow autoplay for the dashboard's address:

- **Edge**: `edge://settings/content/mediaAutoplay`, set to *Allow*, or add the dashboard's
  address under *Allow*.
- **Firefox**: padlock in the address bar → *Permissions* → *Autoplay* → *Allow Audio and Video*.
- **Chrome**: use the command in [section 10](#10-the-dashboard-in-its-own-browser-window), which starts a
  separate Chrome profile that allows audio without a click. The native app has no such limit.

## 7. Warnings, alarms and connection states

The amp's own warnings appear in an amber banner and its alarms in a red one, with the amp's
text:

| Warning | Alarm |
| --- | --- |
| ![Warning banner](images/web-warning.png) | ![Alarm banner](images/web-alarm.png) |

**Alarms and trips stay on screen.** An amp alarm usually drops it to STANDBY, and the amp may
report the alarm for a moment only. So the server keeps the latest one, and the dashboard keeps
showing it after the amp clears it: "ALARM at 21:14:05: INPUT OVERDRIVING", with any warnings
the amp reported around it and the text on the amp's screen. Click the banner to dismiss it
(per browser, or per app).

**Any banner closes with a click anywhere on it:** a kept alarm, a tune result, a command
error, or the amp's current warning or alarm. A current warning or alarm stays hidden until the
amp reports a different one.

When the amp leaves OPERATE without being told to (not from a dashboard, and not for a tune), the
server treats it as a possible protection trip: for 3 seconds it polls STATUS fast and reads the
amp's screen, so whatever the amp reported or showed is recorded. If no alarm turns up, an amber
banner shows the message on the amp's screen, e.g. "LEFT OPERATE at 21:38:08: CAT ERROR", or "no
alarm reported" when there was none. Hover for the time, the message and any warnings; the
whole screen read-out is in the log. In the first 30 seconds after
the amp comes on it isn't treated as a trip, because the amp can drop out of OPERATE with a CAT
ERROR while its link to the radio settles; the log still notes it. Switching the amp off from
Term, KTerm or its front panel doesn't count either. Pressing OPERATE on
the amp's front panel, or from KTerm or a hardware controller, also shows this banner.

Every alarm, warning and trip is also written to the server's log (or the app's log in local
mode) with the time, e.g. `amp trip: INPUT OVERDRIVING; warnings: ALARM AMPLIFIER; screen: …`.
The 1K-FA has no screen read-out, so its trips record only what STATUS reported.

The pill next to the model name shows the link to the amp:

| Pill | Meaning |
| --- | --- |
| **ONLINE** (green) | the amp is answering |
| **CONNECTING** (blue) | the server is opening the port, or has opened it (or sent POWER ON) and is waiting for the amp's first answer. If none comes within 5 seconds (10 after POWER ON) it changes to AMP OFF; the server keeps trying |
| **AMP OFF** (grey) | the port is fine but the amp doesn't answer, almost always because it's switched off (its USB chip is powered by the cable). **POWER ON** is enabled |
| **NO RESPONSE** (red) | the amp's port or USB chip can't be found or opened: unplugged, wrong port, or held by another program. Hover over the pill for the reason (e.g. *COM3: Access denied*) |
| **NOT CONNECTED** (amber) | *Not connected* was picked in the port menu, so other programs can use the port. Click the pill to connect again (see [section 11](#leaving-the-port-to-another-program)) |
| **NO SERVER** (red) | the client lost the server; it reconnects by itself |

| Amp off | Port held by another program |
| --- | --- |
| ![AMP OFF: the readings are left empty](images/web-offline.png) | ![NO RESPONSE: the port can't be opened](images/web-port-error.png) |

### Standby asterisk

> [!IMPORTANT]
> **A small `*` after the model name on the amplifier LCD can indicate that the hidden calibration warning was accepted.** Confirmation alone can leave this persistent mark before any calibration value changes. It is separate from the dashboard alarm banners.

![Emulated 1.3K-FA standby LCD with an asterisk just to the right of the model name](../tools/startup-lab/hidden-lcd/07-star.png)

Look at the far right of the first line. This example comes from the June 2026 Startup Lab emulator. Some SYSTEM INFO pages also say **Calibration Invalidated**.

A star cannot tell you who entered a menu, when, or what was changed. Other stored byte values can produce it, and some calibration paths leave no star. The oldest tested 1.3K and 2K builds had no equivalent marker. The 1K is unverified. Photograph the LCD and record the model and firmware. Avoid reset, log clearing or entering service settings to investigate. Ask SPE for a unit-specific assessment.

[Compare all four illustrated models and marker tests](../tools/startup-lab/UNDOCUMENTED.md#what-the-star-means) · [Startup faults and recovery limits](../tools/startup-lab/STARTUP-FAULTS.md)

## 8. Themes and compact view

- The theme button cycles **AUTO** (follow the system's light or dark setting; the default) →
  **DARK** → **LIGHT**. In AUTO the screen switches when the system does.
- **COMPACT** switches to a small layout for a window tucked into a corner of the screen:
  smaller text and buttons, thin bars, one narrow column (about 420 × 450 pixels). **FULL SIZE**
  switches back.
- Both choices are remembered per browser (or by the app).

| Light theme | Compact, dark | Compact, light |
| --- | --- | --- |
| ![Light theme](images/web-transmit-light.png) | ![Compact dark](images/web-compact.png) | ![Compact light](images/web-compact-light.png) |

### Flashing

The STANDBY, ARMED and TUNING chips blink, and so do the web page's alarm banner and the
**STOP TRANSMITTING** box in the fine-tune window. If you are sensitive to flashing lights,
choose **STEADY**: everything keeps its colour and nothing blinks. **FLASHING** brings it back.

- The choice is in **MENU → VIEW**, in the app and on the web page.
- If your system is set to reduce motion, the web page starts steady.

| Web page | Native app |
| --- | --- |
| ![MENU → VIEW on the web page](images/web-view.png) | ![MENU → VIEW in the app, STEADY selected](images/native-view.png) |

The choice is remembered per browser (or by the app). Sounds don't change.

## 9. The native app (SPE Dash)

**SPE Dash** shows the same dashboard in its own window, without a browser. It's written in Rust
with egui and connects to the server over the same WebSocket. It can also run without a server,
in [local mode](#local-mode-no-server), on the computer wired to the amp.

| Dark | Light | Compact |
| --- | --- | --- |
| ![SPE Dash transmitting](images/native-transmit.png) | ![SPE Dash standby, light](images/native-standby-light.png) | ![SPE Dash compact](images/native-compact.png) |

- Same layout, themes, compact view, keys and sounds as the web page. Sounds work without a
  click. The app also has a third, **SMALL** view and an app size setting
  ([below](#compact-and-small-views-and-app-size)).
- The **MENU** button in the header opens five tabs: **KEYS** (the tuner keys, DISPLAY,
  backlight, [AMP SETTINGS…](#12-amp-settings-set-and-cat) and [HOTKEYS…](#hotkeys); the menu stays open while you
  press, so L and C can be stepped repeatedly), **AUDIO** (SWR threshold and sound tests),
  **VIEW** ([app size](#compact-and-small-views-and-app-size), layout, theme, sound on/off, [flashing or steady](#flashing)), **SERVER** (SERVER or LOCAL PORT; the server address, typed and confirmed with CONNECT or
  Enter; and the [temperature unit](#temperature-units): AUTO, °C or °F) and **INFO**
  ([amp information](#amp-information-menu--info)).
- Window size, position and settings are saved by the app (Windows `%APPDATA%\spe-dash\data`,
  Mac `~/Library/Application Support/spe-dash`).
- **Closing with the program that started it**: if the app was started by a program that shows a
  window (an SDR program, for example), it closes when that program closes its window or exits.
  Started from Explorer, a shortcut, or a launcher that exits right away, it just stays open.
  `--no-follow` turns this off.
- On the Mac, programs whose file picker shows every app as a folder can run
  `/Applications/SPE Dash.app/Contents/Resources/spe-dash.sh` instead; it closes along with them.

### COMPACT and SMALL views, and app size

The header's layout button cycles **FULL SIZE** → **COMPACT** → **SMALL** (it shows the one in
use). COMPACT and SMALL have no key panels: the readouts themselves are the keys, so nothing is
lost, only the space the keys took.

| SMALL, dark | SMALL, light | SMALL at 80% |
| --- | --- | --- |
| ![SMALL view](images/native-small.png) | ![SMALL view, light](images/native-small-light.png) | ![SMALL at 80%](images/native-small-80.png) |

- Click the **mode chip** for GO OPERATE / GO STANDBY, **BAND** for band up (right-click: band
  down), **INPUT**, **ANT** and **POWER** to step them, and **ATU** for TUNE (STANDBY only, as the
  TUNE key; it shows ARMED / TUNING and cancels while it does). Keys are outlined and light up
  under the mouse; hover for what a click does. The tuner and menu keys stay in MENU → KEYS.
- A **power key** sits at the right end of the header, after RX/TX: green while the amp is on;
  click to switch it off (with the usual question) or on.
- COMPACT keeps the bars of FULL SIZE, smaller, with the two SWR bars side by side (ATU left,
  ANT right).
- SMALL is about half of COMPACT's height, for a strip at the edge of the screen: one header
  row (theme and sound move to **MENU → VIEW**, the footer is left out), and the meters are
  one-line bars with the value written on them. From the top: output power (with the peak mark),
  SWR ATU and SWR ANT, the settings row (BAND, INPUT, ANT, ATU, POWER, BANK), then V, I and
  temperature. The window grows while MENU is open, so the whole drop-down shows.

**App size** (MENU → **VIEW**: a slider from 50% to 200%, and **RESET** for 100%) scales the whole
app, text, buttons and gaps alike, in any layout, on top of the system's display scaling. The
window grows or shrinks with it when the slider is let go. **Ctrl +**, **Ctrl −** and **Ctrl 0**
(⌘ on the Mac) do the same, as in a browser. The size is remembered.

### Local mode (no server)

In local mode the app opens the amp's serial port itself. It runs the same serial code as the
server, so everything works the same way: polling, both amp protocols (detected automatically),
the temperature unit, POWER ON, the guided TUNE and the stuck-menu failsafe. Use it when the
dashboard only needs to be on the one computer that is wired to the amp, and you'd rather not
install or run the server.

| | Server | Local mode |
| --- | --- | --- |
| What you install on the amp's computer | the server (and the app or a browser, if you like) | the app only |
| Dashboards | any number: browsers, phones, tablets, apps on other computers | this app only |
| Web page at `http://<computer>:8080` | yes | no |
| Starts at boot, with no one logged in | yes | no: when you open the app |
| Settings file | the server's `config.json` | `local.json` in the app's settings folder |

![SPE Dash in local mode](images/native-local.png)

*Local mode, online (here on Linux, so the port is `/dev/ttyUSB0`; on Windows it's `COM3` or
similar). The footer shows the port and **local mode**.*

#### Turning it on

1. Plug the amp's USB cable into this computer and switch the amp on.
2. Start **SPE Dash**, open **MENU** and choose the **SERVER** tab.
3. Under *Amp connection*, press **LOCAL PORT**. It turns green.

   ![MENU, SERVER tab, LOCAL PORT selected](images/native-local-menu.png)

4. Click outside the menu to close it, then pick the amp's port from the port menu at the top,
   next to the status pill. The list refreshes each time you open it. Ports are shown by short
   name: `COM3`, `ttyUSB0` for `/dev/ttyUSB0`, `usbserial-…` for a Mac's `/dev/cu.usbserial-…`
   (the menu lists only the `cu.` device, not its `tty.` twin), followed by the device's own name.
5. Within a few seconds the pill turns **ONLINE**. The first time, the app works out the amp's
   model and speed on its own (115200 baud, or 9600 for an original 1K-FA) and remembers it.

The app remembers local mode and the port, and starts in local mode next time. To go back to a
server, open **MENU → SERVER**, press **SERVER**, then type the server's address and press
**CONNECT**.

From a shortcut or an SDR program's launcher, you can also set the mode on the command line:
`SPE-Dash.exe --local=COM3` (Windows), `--local=/dev/cu.usbserial-1420` (Mac) or
`--local=/dev/ttyUSB0` (Linux). `--server=http://host:8080` switches back to a server.

#### Sharing the port

Only one program can have a serial port open at a time. If the server, KTerm or a terminal
program already has the amp's port open, the pill turns red with the port's error. Hover over
it to see what to do:

![Port in use, with the hint shown on hover](images/native-local-busy.png)

On Windows the same thing shows as *Access is denied*. Either:

- pick [**Not connected**](#leaving-the-port-to-another-program) in the port menu of the server's dashboard or the
  other copy of the app, if that is what has the port, or
- close the other program (to stop the server on Windows, run
  `Stop-ScheduledTask -TaskName "SPE Dashboard"` in an admin PowerShell, and
  `Start-ScheduledTask -TaskName "SPE Dashboard"` to start it again), or
- share the amp's port through a splitter such as **VSPE**, and point the app and the server (or
  KTerm) at the splitter's port. Then both can run at once, as with
  [KTerm](#sharing-the-port-with-kterm).

#### Linux and Raspberry Pi: serial port permission

On Linux your user must be allowed to open serial ports. USB serial ports usually belong to group
`dialout` (on Raspberry Pi OS 13 "trixie" some belong to `plugdev`). The default user on
Raspberry Pi OS is already in both. If the pill shows **NO RESPONSE**, hover over it: for
*Permission denied* the app names the port's group and the command to run.

![Permission denied, with the fix shown on hover](images/native-local-permission.png)

Run that command (usually `sudo usermod -aG dialout $USER`), then log out and back in. The
server doesn't need this: its service already has those groups.

#### Mac and Windows

- **Mac**: no setup is needed. USB serial adapters (FTDI, Silicon Labs) work with the drivers
  built into macOS. The port menu lists the `/dev/cu.…` device (shown as `usbserial-…`), not its
  `/dev/tty.…` twin.
- **Windows**: pick the amp's COM port. Device Manager → *Ports (COM & LPT)* lists it. The
  speed set there doesn't matter: the app sets it.

#### Settings and log

Local mode keeps its settings in `local.json` and its log in `local.log` (the previous run's in
`local.old.log`), next to the app's other settings: `%APPDATA%\spe-dash\data` on Windows,
`~/Library/Application Support/spe-dash` on the Mac and `~/.local/share/spe-dash` on Linux.
`local.json` has the same keys as the server's [settings](#11-server-settings) (`serialPort`,
`ampProtocol`, `tempUnit`, `pollMs` and so on). The HTTP keys are ignored.

Command-line options:

| Option | Effect |
| --- | --- |
| `--server=http://host:port` | server to connect to (remembered, and turns local mode off). Default: the last one used, else `http://localhost:8080` |
| `--local`, `--local=PORT` | local mode (remembered), optionally with the amp's port, e.g. `--local=COM3` or `--local=/dev/ttyUSB0` |
| `--theme=auto\|dark\|light` | set and remember the theme |
| `--full`, `--compact`, `--small` | set and remember the layout |
| `--scale=80` | set and remember the app size in % (50 to 200) |
| `--plain-opengl` | Windows: draw in a simpler way through OpenGL, for old graphics cards. The app chooses this by itself when no Vulkan or Direct3D 12 driver passes its text check |
| `--software-graphics` | Windows: draw with the processor, if nothing else works. It can keep several processor cores busy |
| `--no-follow` | don't close together with the program that started it |
| `--screenshot=file.png` | testing: save the window after 4 s and quit |

The app renders with wgpu (Metal on the Mac; Vulkan or Direct3D 12 on Windows; Vulkan or OpenGL on Linux). On Windows cards with neither, egui's plain OpenGL drawing is used.

### Hotkeys

Key combinations that press the amp's keys from any program: while you log, or with SPE Dash in the
background or minimised. They are off at first. Open **MENU → KEYS → HOTKEYS…** and press **ON**.

![The HOTKEYS page](images/native-hotkeys.png)

| Hotkey | At first (on a Mac: Option for Alt) | What it does |
| --- | --- | --- |
| **OPERATE / STANDBY** | Ctrl+Alt+Shift+O | switches between the two. A second press before the amp has switched is ignored, since it would switch back |
| **POWER LEVEL** | Ctrl+Alt+Shift+P | the next level: LOW, MID, HIGH (HALF and FULL on a 1K-FA) |
| **BAND −**, **BAND +** | not assigned | the next band down or up |
| **INPUT**, **ANT** | not assigned | the next input or antenna |
| **TUNE** | not assigned | as the TUNE key: works in STANDBY and without a signal, and cancels a tune that is running |
| **AMP ON / OFF** | not assigned | switches the amp on. To switch it **off, press twice** within 3 seconds: the first press gives the warning sound and a message, so a slip doesn't turn the amp off |

- **To assign or change one**, click its combination (or *not assigned*) and press the new keys. **×** removes it, **DEFAULT KEYS**
  goes back to the table above. A combination needs Ctrl, Alt or (on a Mac) Cmd, except F13 to F24, which some
  foot pedals and macro keyboards send.
- While hotkeys are on, **other programs don't get these combinations**. One that another program
  already holds is shown in red. Press OFF and ON after closing that program.
- A hotkey clicks like the app's own keys. If the amp can't take it (it is off, or TUNE in OPERATE),
  you hear the warning sound and SPE Dash shows why. Both need SOUND ON to be heard.
- The app has to be running, connected to its server or in local mode. With two copies open, the
  first has the hotkeys.
- **Linux**: only in an X11 (Xorg) session. Wayland doesn't let programs have system-wide hotkeys, and
  the page says so.

### Stream Deck keys

A plugin for Elgato's Stream Deck puts two keys on the deck. They work while SPE Dash is in the
background or minimised, and show the amp's state all the time.

Confirmed working on a 32-key Stream Deck; the plugin is the same for the other models with keys.

![The two keys on a Stream Deck: the amp in OPERATE at power level MID](images/stream-deck-photo.jpg)

*On a user's 32-key Stream Deck, among their other keys: the amp is in OPERATE, at power level MID.*

What the keys look like in STANDBY and OPERATE, and at LOW and HIGH power:

![Stream Deck keys](images/stream-deck-keys.png)

| Key | Press |
| --- | --- |
| **Operate / Standby** | switches between OPERATE and STANDBY. Shows **…** until the amp has switched; a second press in that time is ignored, since it would switch back |
| **Power Level** | the next level: LOW, MID, HIGH (HALF and FULL on a 1K-FA) |

**Setting up:** install the Stream Deck software 7.1 or newer (Windows 10 or macOS 12 and up), open
`SPE-Dash-Stream-Deck.streamDeckPlugin` (on the [release page](https://github.com/danweecc/SPE-dash/releases/latest)), and drag the keys from the **SPE Dash** group onto the deck.
There is nothing to set. The plugin talks to the SPE Dash app on the same computer, and the app
passes the keys on over its own connection: to a server here or elsewhere, or in local mode straight
to the amp. So the app has to be running; the web page can't do this.

A yellow triangle means the key did nothing. Words other than the amp's state:

| Shown | Meaning |
| --- | --- |
| NO APP | SPE Dash isn't running, or is older than 0.5.16 |
| NO LINK | the app can't reach its server |
| NO PORT | the amp's serial port isn't open |
| WAIT | connecting to the amp |
| OFF | the amp is off |

The app listens for the plugin on 127.0.0.1 port 18080. Other computers can't reach it, and
connections from web pages are refused. With two copies of SPE Dash open, the first has the keys.

### Ulanzi keys

Keys for the Ulanzi D100H, the dial with seven keys around it, through a plugin for Ulanzi Studio. **Not tried on a real D100H yet**, only against Ulanzi's own simulator.

| Key | Press |
| --- | --- |
| **Operate / Standby** | switches between OPERATE and STANDBY. A second press before the amp has switched is ignored, since it would switch back |
| **Power Level** | the next level: LOW, MID, HIGH (HALF and FULL on a 1K-FA) |
| **Antenna** | the next antenna. If the antenna stays the same, for example because the band has only one, a message says so |
| **Input** | the next input |

**Antenna** and **Input** need SPE Dash 0.5.24 or newer.

**The D100H's keys have no display**, so look at SPE Dash to see what the amp did. If a press did
nothing, the plugin asks Ulanzi Studio to show a message with the reason, such as "the amp isn't on".

**Setting up:**

1. Quit Ulanzi Studio completely (its icon near the clock too).
2. Unzip `SPE-Dash-Ulanzi.zip` (on the [release page](https://github.com/danweecc/SPE-dash/releases/latest))
   into Ulanzi Studio's plugin folder, so that the folder `com.ulanzi.spedash.ulanziPlugin` is
   directly inside it:
   - Windows: `%APPDATA%\Ulanzi\UlanziDeck\Plugins`
   - Mac: `~/Library/Application Support/Ulanzi/UlanziDeck/Plugins`
3. Start Ulanzi Studio and drag the keys you want from the **SPE Dash** group onto keys of the D100H.
   They can't go on the dial.

There is nothing to set. Ulanzi Studio and the SPE Dash app (0.5.16 or newer) must both be running
on that computer: without Ulanzi Studio the D100H goes back to its own volume and media keys. To
update the plugin, quit Ulanzi Studio and replace the folder; new keys then appear in the group.

Ulanzi's decks with displays on the keys (D200, D200H, D200X) can use the plugin too, also untested.
Their keys should show the amp's state and the same words as the
[Stream Deck keys](#stream-deck-keys). UPDATE on Antenna or Input means the app is too old for them.

## 10. The dashboard in its own browser window

For a dashboard in its own window, use the [native app](#9-the-native-app-spe-dash). To use Chrome
instead, make a shortcut with the command below. It opens the dashboard without an address bar, in
a separate Chrome profile that allows sound without a click. Your normal Chrome profile is not
affected. Replace the address with your server's.

Windows (as the shortcut's target):

```
"C:\Program Files\Google\Chrome\Application\chrome.exe" --user-data-dir="%LOCALAPPDATA%\SPE-dash-chrome" --app=http://localhost:8080 --autoplay-policy=no-user-gesture-required --no-first-run
```

Mac (in Terminal):

```
open -na "Google Chrome" --args --user-data-dir="$HOME/Library/Application Support/SPE-dash-chrome" --app=http://localhost:8080 --autoplay-policy=no-user-gesture-required --no-first-run
```

## 11. Server settings

`config.json` sits next to the program (installed servers: see the table in
[section 2](#2-installing)), or wherever `--config <file>` points. Missing keys take the
defaults, and the file is created with the defaults when it doesn't exist.

| Key | Default | Meaning |
| --- | --- | --- |
| `serialPort` | `COM3` | the amp's port (`/dev/ttyUSB0` on Linux). The dashboard's port menu changes and saves it |
| `portReleased` | false | `true` = *Not connected* was picked in the port menu: the port stays closed until one is picked again. See [Leaving the port to another program](#leaving-the-port-to-another-program) |
| `baudRate` | 115200 | serial speed for the 1.3K-FA, 1.5K-FA and 2K-FA; leave it at 115200 (the 1K-FA always uses 9600). See [Serial port speed](#serial-port-speed) |
| `ampProtocol` | `auto` | `fa` for the 1.3K-FA, 1.5K-FA and 2K-FA; `1k` for the original 1K-FA. The server fills this in when an amp answers, and changes it by itself if a different type of amp is connected later, so it never needs editing. A settings file from an older version, without this key, starts on `fa` |
| `httpHost` | `::` | listen address: `::` = all addresses (IPv6 and IPv4), `127.0.0.1` = this computer only |
| `httpPort` | 8080 | dashboard and WebSocket port |
| `pollMs` | tx 150, operate 300, standby 1000, offline 2000 | status poll interval in each state |
| `responseTimeoutMs` / `maxRetries` | 150 / 3 | wait for a status reply, and quick retries |
| `cmdTries` / `cmdAckTimeoutMs` / `afterCmdMs` | 1 / 150 / 60 | keys are never resent; read-back delay after a key is acknowledged |
| `offlineAfterMs` | 4000 | no reply for this long = amp offline |
| `lcdTickMs` | 300 | LCD-frame interval while following the TUNE LED |
| `tempUnit` | `auto` | the unit the amp shows temperatures in: `auto` (guessed from the first reading after the amp comes on: below 58 = °C, 58 or more = °F), `C` or `F`. The dashboards change and save it. See [Temperature units](#temperature-units) |
| `followTuneLedInStandby` | true | follow the TUNE LED all the time in STANDBY, so a TUNE from the front panel or KTerm shows ARMED at once and gets the same result banners. `false` reads the LCD only around a dashboard TUNE or while transmitting in STANDBY. (It replaces `watchTuneLedInStandby`, off by default before, which is no longer read.) |
| `disableRcuOnConnect` | false | send RCU_OFF on connect (leave off while KTerm shares the port) |
| `logFile` | `logs/server.log` | `""` = console only; the previous run's log is kept as `server.old.log` |
| `publicDir` | `""` | serve the page from this folder instead of the built-in copy |
| `debug` | false | log bad frames as hex |

Command-line options override the file for one run: `--port 8090`, `--host 127.0.0.1`,
`--serial COM5`, `--config D:\spe\config.json`. `--list-ports` lists the serial ports, `--save`
writes the settings file and exits, `--version` prints the version, and `--help` lists every
option.

### Leaving the port to another program

To use the amp's port for something else for a while, such as a firmware update with SPE's Term
software, you don't have to stop the server or close the app. Open the port menu next to the
status pill and pick **Not connected**. The server (or the app, in local mode) closes the port at
once and leaves it closed. The pill shows **NOT CONNECTED** in every dashboard, the readings are
blank and the keys are greyed out.

![The app's port menu with Not connected as the last entry](images/native-not-connected-menu.png)

To connect again, close the other program and pick the amp's port in the port menu, or click the
**NOT CONNECTED** pill to go back to the last port.

![The web page while not connected](images/web-not-connected.png)

- It stays that way until you pick a port again, **even if the server, the app or the computer is
  restarted** (`portReleased` in the settings).
- It applies to the server, so it affects everyone using that server.
- It doesn't switch the amp off or change its mode.
- With a splitter such as VSPE, this frees the splitter's virtual port. The splitter itself still
  holds the amp's real port.
- For scripts: `curl -X POST http://localhost:8080/api/port/release`, and `/api/port/connect` to
  go back to the last port. The reply to `release` comes after the port is closed.

### Sharing the port with KTerm

To run SPE's KTerm at the same time, put a port splitter such as VSPE between them and point the
server at the splitter's port. Set the splitter's connection to the amp to 115200 baud, 8N1
(9600 for a 1K-FA; see [Serial port speed](#serial-port-speed)). While KTerm is open it puts the amp in remote (RCU) mode and the
amp streams LCD images (about 7 per second) to everyone on the port; the dashboard ignores them.
In that mode the amp drops about 20% of its replies (it still carries out every command), which
is why status polls are retried and keys are never resent. If KTerm leaves remote mode on after
it exits, set `"disableRcuOnConnect": true` (not while KTerm is open: its display would freeze).
Power-on through a splitter depends on it passing the control lines through; only the direct USB
port has been tested.

## 12. Amp settings (SET and CAT)

The dashboard can read every setting in the amp's SET and CAT menus, let you change them, and
write back only what you changed. It can also save all of them to a backup file and restore one.
This works on the web page and in the native app, both through a server and in
[local mode](#local-mode-no-server).

Open it from **MENU → KEYS → AMP SETTINGS…**. The web page opens it in a new tab
(`settings.html`), and the app in a window of its own.

![MENU → KEYS with AMP SETTINGS…](images/web-keys-open.png)

**The amp must be in STANDBY**, not transmitting, and switched on. Otherwise **AMP SETTINGS…** is
greyed out (since 0.5.2), and the line under it gives the reason:

| Under the button | What to do |
| --- | --- |
| needs the amp switched on | switch the amp on, and check that the dashboard is connected to it |
| put the amp in STANDBY first | press **GO STANDBY**, and stop transmitting |
| not available for the 1K-FA | nothing: the original 1K-FA isn't supported |

If the settings page is already open when the amp goes to OPERATE or transmits, the dashboard
refuses to start a read or a change, and nothing is sent to the amp.

### How it reads the settings

The amp has no command that reports its settings. The only way to get them is through its
menus, the same way you would on the front panel. So the dashboard **presses the amp's keys for
you** (SET, ◀, ▶, DISPLAY, CAT, INPUT, TUNE) and reads the amp's screen after every key. It
uses the same LCD image KTerm shows. It recognises each page by its title and help line, steps
through every setting on it, and closes the menu again. While this runs you'll see the amp's
display flip through its menus.

What it knows about each firmware comes from the firmware itself. The menu pages, which
settings each page has, the values each one can take, and how each page is saved were taken
from SPE's firmware by emulating it. The current source includes 38 menu profiles. Older executable releases may include fewer profiles.

| Model | Firmware package labels in date order |
| --- | --- |
| 1.3K-FA | 14_10_15_A_15s, 31_07_18_C_15s, 30_09_20_D, 02_12_20_C, 09_03_21_A, 09_11_21_B_V3, 09_11_21_C_V3, 21_09_22_A_V3, 19_09_23_A_V3, 26_07_24_A_V3, 22_10_24_A_V3, 15_04_26_A_V3, 08_06_26_A_V3 |
| 1.5K-FA | 13_02_19_B, 29_07_19_A, 17_04_20_A, 17_04_20_E, 30_09_20_D, 02_12_20_C, 09_04_21_B, 13_05_21_A, 01_07_21_A, 28_09_21_A_V3, 18_10_21_B_V3, 24_01_24_A_V3, 29_07_25_A_V3, 08_06_26_A_V3 |
| 1.5K-FA Taurus | 02_05_24_A_T, 28_03_25_A_T, 29_04_25_A_T, 08_06_26_A_T |
| 1K Taurus | 08_06_26_A_T |
| 2K-FA | 17_05_11_A, 16_03_16_A_3s, 11_10_17_C_3s, 13_08_20_A, 13_08_20_D, 08_06_26_A |

See [the menu profile index](../tools/menu-lab/MENU-PROFILES.md) for exact dashboard version keys. Both banks or inputs were read in simulation. Switching scope can itself write settings. Check [the EEPROM study](../tools/menu-lab/SPE-EEPROM.md) before treating an inspection as read-only.

The [downloadable list](../core/menu-libs/cleared.json) also records two 1.5K-FA menu checks.
SPE-dash 0.5.16 surveyed seven pages in Startup Lab with synthetic identity values 15 and 25.
Both matched with no CPU1 EEPROM writes during the survey. The 17_04_20_E menus matched
29_07_19_A and 09_04_21_B matched 13_05_21_A. These checks cover the active bank and input.
They do not establish firmware installation compatibility or verify restore writes.

**What TEST COMPATIBILITY checks.** SPE-dash walks the settings pages for the active bank and reads the current CAT configuration. A pass cannot verify every radio choice or predict which other settings a SAVE might reset. The [firmware revision notes](../tools/menu-lab/FIRMWARE.md#expert-15k-fa--standard-pk3) document two examples from Startup Lab using an earlier dashboard. Current source includes dedicated libraries for those versions.

- September and December 2020 standard 1.5K-FA firmware passed the survey with May 2021 menus. Their CONFIG saves affected the RX assignment differently.
- July 2025 standard V3 passed the survey with June 2026 menus. The earlier firmware lacks the polling/passive selection. Avoid relying on that mapping for CAT changes. The March and April 2025 Taurus builds stopped at identification before the survey.

When the listed versions just before and after yours have the same menus,
yours is taken to have them as well (17_04_20_E on the 1.5K-FA, for example). Otherwise the
dashboard uses the menus of the nearest version for the same model and says so next to the firmware
version. It first looks for your version on a
[list of cleared versions](../core/menu-libs/cleared.json) on GitHub (only the list is downloaded,
nothing about your amp is sent). If it isn't there, or there is no internet, AMP SETTINGS offers
**TEST COMPATIBILITY**. The test compares every menu page of the active bank or input and changes no
settings:

- **Everything matches:** the version is marked as safe on this setup and works like a listed one.
- **Something differs:** only those pages are locked. The rest can be read and changed. Entries that
  are new in your version are listed but not shown. While a page is locked, backups can't be saved or
  restored.

After the test, **SAVE REPORT** makes a file with the amp's menu screens (no IP address). Please
[send it to us](https://github.com/danweecc/SPE-dash/issues/new), also when everything matched, so
the version can be added for everyone.

The first time you use it, the dashboard reads the firmware version from the amp's SYSTEM INFO
screen (CAT key, twice) and remembers it until the amp or port changes. If its menus don't
match, the read stops and nothing is changed. **It has been tested on a real 1.3K-FA**
(firmware 09_11_21_B_V3). The other models and versions have only been tested against the
emulated firmware. The original **1K-FA isn't supported**.

![Reading the amp's settings](images/web-settings-reading.png)

**CAT ERROR.** When CAT ERROR newly appears, the amp drops out of any menu to its home screen. So
while it shows, or if it appears during a read, the window says **CAT error preventing settings
reading. Clear CAT error first.** Nothing on the amp is changed. Once the amp has shown its normal
screen for 3 s, the window reads the settings by itself. If it appears while settings are being
*changed*, press **READ SETTINGS** afterwards to see what the amp has.

### Reading

Opening the window reads the **CAT settings and the active bank** right away. That takes about
20 s on a 1.3K-FA. Nothing is saved on the amp during a read.

![The settings page after a read](images/web-settings-read.png)

- Settings are grouped by the amp's own pages: SETUP OPTIONS (main menu), OTHER SETTINGS,
  antennas, TEMPERATURE AND FANS and so on. Click a page's title to fold it.
- **Banks**: the amp only shows the pages of the bank that's in use. To read the other bank it has
  to switch to it and back, and the amp saves its bank choice each time (you'll see **STORING**
  twice). So the other bank, marked **(not read)**, isn't read when the window opens. **Click it
  and it's read straight away** (since 0.5.2; before that you also had to press **READ BANK B**).
  **SAVE BACKUP** reads it too. Its settings don't change. Once a bank has been read, clicking it
  only shows it.
- If that read couldn't run or didn't finish, the bank stays **(not read)**. Press
  **READ BANK B** to try again:

  ![Bank B not read, with the READ BANK B button](images/web-settings-bank-b.png)
- If the bank changes, on the amp or through the dashboard, the window reads the new bank by
  itself. Switching back to a bank it has already read doesn't read it again. If you changed that
  bank's settings on the front panel in the meantime, press **READ SETTINGS**.
- On the **2K-FA** the two groups are INPUT 1 and INPUT 2 instead of banks, and clicking the one
  that hasn't been read reads it in the same way. If COMBINER is on, reading INPUT 2 needs it
  switched off for a moment. Tick the box that allows COMBINER to be switched off briefly **before**
  you click INPUT 2, and the dashboard does that and puts it back afterwards. Without the tick the
  read is refused.

### Changing settings

Pick new values in the lists. Each change shows what the amp had before (**was …**). Press
**APPLY** to write them, or **DISCARD CHANGES** to forget them.

![A change waiting to be applied](images/web-settings-edit.png)

- Only the settings you changed are written, with as few key presses as it can manage. Changes on
  one page are written together.
- Before saving a page, the dashboard checks on the amp's screen that every value on it is what
  you asked for. If one isn't, it leaves the page without saving and reports it. Some settings
  depend on others (OTHER SETTINGS can hide antenna pages, for example). Those changes are put in
  order, and the dashboard refuses combinations the amp wouldn't accept.
- A page that the current settings hide shows "hidden by the CONFIG setting" and can't be read or
  changed until the setting that hides it is changed.

### CAT settings

Each input's transceiver link is shown in one row: the interface (radio make), the model, the baud
rate, and the CI-V address or CAT option where the radio has one.

![Changing a CAT setting](images/web-settings-cat.png)

**A wrong CAT setting cuts that input off from its radio**, so CAT changes have a separate
**APPLY CAT** button. It only works after you tick the confirmation. Only an input you changed is
written. **UNDO CAT CHANGES** puts the lists back to what the amp has.

### Backups

- **SAVE BACKUP** saves CAT and both banks (or both 2K-FA inputs) to a file. If only one bank has
  been read, it reads the other one first, so the amp shows STORING twice. The web page saves the
  file to your browser's downloads. The app keeps it in its settings folder under `amp-backups`
  and lists it next to RESTORE.
- **RESTORE A BACKUP** writes a backup back to the amp, page by page, then reads everything again
  and compares. A full restore takes about 2 minutes. It needs the confirmation tick, and only
  works for the same model and firmware the backup came from.

### Limits

- **It takes time.** A read of CAT and one bank takes about 20 s, both banks about 40 s, and a
  change at least 20 s. Each key waits until the amp's screen settles.
- **Don't touch the amp's keys while it runs.** The dashboard's own keys are locked until the
  job finishes. A job can't run in OPERATE or while transmitting.
- **Closing the page or window doesn't stop a job.** The server finishes it. Open the settings
  again and it shows the job finishing, then reads the amp. In local mode the app runs the job
  itself, so the first attempt to quit while a job runs is held back with a warning.
- **If a write stops partway** (power cut, cable pulled), the amp may have some of the changes
  but not all. The dashboard says so in red and blocks APPLY until you press READ SETTINGS to see
  what the amp really has. A read that stops changes nothing.
- **Not covered:** the ATU's stored L/C values for each band and antenna (they can't be read or
  written through the menus), the backlight and contrast, the DISPLAY SETTINGS page, the alarm log
  and counters, calibration, and the serial number.
- The amp's own rules still apply. For example, OFF saves any setting the amp is in the middle of
  changing, so switching the amp off is not a way to undo a change.

### Amp information (MENU → INFO)

The **INFO** tab in MENU lists what the dashboard knows about the amp. That's the model,
firmware version, series and IP address (from SYSTEM INFO), the power levels and number of
antennas, the temperature limits, the current input, bank, band and antenna, the serial port and
speed, the protocol, the link counters, and the server and app versions. The firmware is filled in
after the first settings read. **READ FIRMWARE** reads it on demand (amp in STANDBY).
It shows the version the amp gives even when AMP SETTINGS doesn't support that firmware yet.

On a **1K-FA**, READ FIRMWARE opens the amp's CAT report, takes the version from there and returns
to the home screen, in about 3 seconds. The series shows as *First Series* or *Second or Third
Series*, because the amp doesn't tell the last two apart. If the dashboard says the report may
still be open, press CAT on the amp to close it. This follows SPE's protocol guides and is tested
in simulation only, not yet on a real 1K-FA.

| Web page | Native app |
| --- | --- |
| ![MENU → INFO on the web page](images/web-info.png) | ![MENU → INFO in the app](images/native-info.png) |

### In the native app

The app's AMP SETTINGS window works the same way. Backups are listed in it, and RESTORE uses the
one you pick. Since 0.5.2 the window opens where you last had it, at the same size. On Windows, if
that place is off screen (after unplugging a monitor, for example), it's moved back onto the nearest
one. The main window is too.

| Settings window | Bank not read |
| --- | --- |
| ![AMP SETTINGS in the app](images/native-amp-settings.png) | ![Bank B not read, in the app](images/native-bank-not-read.png) |

The screenshots on this page were taken with the menu emulator (`tools/menu-lab`) standing in
for the amp, so the values in them are examples.

## Security

The server has **no login and no encryption**. Anyone who can reach its port can switch the
amplifier on and off, put it into OPERATE, and change bands and antennas.

- Keep the server on your home network. Don't forward port 8080 from your router to the internet.
- For remote access from outside, use a VPN into your home network.
- To allow only the server computer itself, set `"httpHost": "127.0.0.1"`.
- The SPE Dash app listens on 127.0.0.1 port 18080 for the
  [Stream Deck](#stream-deck-keys) and [Ulanzi](#ulanzi-keys) plugins.
  Only programs on the same computer can reach it, web pages are refused, and it takes only the
  OPERATE / STANDBY and power level keys.

## 14. Troubleshooting

| Problem | What to do |
| --- | --- |
| Page blank or "refused to connect" from another computer | use the server's IP address rather than its name (see [section 2](#the-clients)); check the firewall (the Windows installer adds a rule) |
| Pill shows "NO RESPONSE", hover says "COMx: Access denied" | another program holds the port (KTerm, a splitter's background service). Close it, or pick the splitter's port in the port menu |
| Pill shows "AMP OFF" | the amp is switched off; press POWER ON. Hover over the pill for link statistics |
| Pill shows "NO RESPONSE" | the port can't be found or opened. Hover over the pill for the reason: check the USB cable and the port menu |
| "AMP OFF" through a splitter, but the amp is on | the splitter's connection to the amp runs at the wrong speed: set it to 115200 baud, 8N1 (9600 for a 1K-FA). See [Serial port speed](#serial-port-speed) |
| "AMP OFF", POWER ON works but nothing else | the amp's firmware is older than 15 May 2015 (15_05_15; SPE writes day_month_year, so 19_03_13 is 2013) and may not support the status command (SPE's guide supports it from 15_05_15). Update the firmware with SPE's Term software or through SPE support |
| 1K-FA: pill shows "AMP OFF" with the amp on, and *MENU → INFO* counts "bad" replies but no status replies | version 0.5.7 and earlier reject every reply from a second-series 1K-FA (firmware 07_07_07_M and later). Install a newer version; the speed (9600) is right |
| Pill shows "NOT CONNECTED" | *Not connected* was picked in the port menu. Pick the amp's port there, or click the pill ([more](#leaving-the-port-to-another-program)) |
| Wrong port selected | open the port menu next to the pill and pick the amp's port |
| No sound in the browser | click anywhere on the page once, allow autoplay for the address, or use the native app ([section 6](#browsers-that-block-sound)) |
| Port 8080 already in use | another program (or a second copy of the server) uses it; stop it, or set `httpPort` |
| App in local mode: "NO RESPONSE", hover says "Access is denied" or "Device or resource busy" | another program (the server, KTerm, VSPE) has the port. Close it, or share the port through a splitter. See [Sharing the port](#sharing-the-port) |
| USB ID port: "NO RESPONSE", hover says "device busy" | another program (SPE's Term, the server or the app in local mode) has the amp open through D2XX. Only one program can use it in USB ID mode. See [USB ID mode](#usb-id-mode-ftdi-d2xx-windows) |
| App in local mode on Linux: "NO RESPONSE", hover says "Permission denied" | add your user to the port's group (hover over the pill for the command, usually `sudo usermod -aG dialout $USER`), then log out and back in |
| A hotkey does nothing | check that **MENU → KEYS → HOTKEYS…** is ON and the combination isn't red (another program has it). See [Hotkeys](#hotkeys) |
| Stream Deck keys show NO APP | start SPE Dash 0.5.16 or newer on the same computer as the Stream Deck. If it is running, another program may hold port 18080: the app's `local.log` ([section 9](#settings-and-log)) then says "no Stream Deck connection yet" |
| A Stream Deck key shows a yellow triangle | the key did nothing: the amp is off or not connected, or it refused the key. The other words on the keys are explained in [Stream Deck keys](#stream-deck-keys) |
| Ulanzi keys do nothing | Ulanzi Studio and SPE Dash 0.5.16 or newer must both be running on that computer. If the **SPE Dash** group isn't in Ulanzi Studio, check the folder in [Ulanzi keys](#ulanzi-keys), then quit and start Ulanzi Studio |
| Windows app shows its panels and keys but no text | the graphics driver or the Windows font (Segoe UI) isn't drawing the letters. Newer versions check both at start and switch to another driver, to simpler OpenGL drawing or to a built-in font; the `graphics check` and `font check` lines in `local.log` ([section 9](#settings-and-log)) say what they found. To choose yourself, start the app from a Command Prompt with `--plain-opengl` or `--software-graphics`, or after `set WGPU_BACKEND=dx12` (or `vulkan`) |
| Linux app closes right after it starts | start it with `spe-dash` in a terminal to see why. "libxkbcommon-x11.so could not be loaded": run `sudo apt install libxkbcommon-x11-0`. "Connection reset by peer" under WSL: WSL's own display program crashed; start the app again. Version 0.5.22 avoids both when [installed with `apt`](#installing-the-app-on-linux) |
| Linux: "dependency problems" while installing | the file was installed with `dpkg -i`, which doesn't fetch missing packages. Run `sudo apt --fix-broken install`, and use [`apt`](#installing-the-app-on-linux) next time |
| "Port choice not saved" when picking a port | the port works now but won't be used at the next start: the settings file can't be written. The message names the file. Check that it isn't read-only and that security software doesn't block it |
| Need more detail | the server log: `logs/server.log` next to the program, `C:\ProgramData\SPE Dashboard\logs\` (Windows install), or `journalctl -u spe-server` (Linux). In local mode, the app's `local.log` ([section 9](#settings-and-log)) |

## Building from source

You need Rust from [rustup.rs](https://rustup.rs) for the server and the app.

| What | Command | Notes |
| --- | --- | --- |
| Shared amp code | `core/` | the serial link (protocols, request loop, settings), used by the server and the app's local mode; built with them |
| Server, Windows | `server\build.cmd` | needs the Visual Studio C++ build tools |
| Server, Linux / Mac | `server/build.sh` | |
| App, Windows | `client\build.cmd` | writes `SPE-Dash.exe` in the project folder |
| App, Mac | `bash client/build-mac.sh` | needs Apple's command line tools (`xcode-select --install`); creates `~/Applications/SPE Dash.app` |
| Windows installers | `installers\windows\build-windows.cmd` | needs Rust, the VS C++ tools and Inno Setup 6 |
| Linux installers | `bash installers/linux/build-linux.sh` | on Ubuntu or WSL; run `setup-build-tools.sh` once. Makes the four .deb files, named `…_linux-pc_amd64.deb` and `…_raspberry-pi_arm64.deb` |
| Mac installers | `bash installers/mac/build-mac-installers.sh` | makes the .pkg and the .dmg |
| Stream Deck and Ulanzi plugins | in `plugins/`: `npm install`, `npm test`, `npm run pack` | needs Node.js 24; two files in `plugins/dist`, both for Windows and Mac |

The build scripts keep the build folders outside the project folder, and strip local paths
from the binaries. Versions come from `server/Cargo.toml` and `client/Cargo.toml`; the app
shows its version in the footer, the server with `--version` and in its log.

The web page (`public/`) is plain HTML, CSS and JavaScript with no libraries, and is built into
the server, so rebuild the server after changing it, or set `publicDir` to `public` to serve the
folder directly while you work on it.

### Demo server

`tools/mock-server.js` serves the dashboard with a scripted amplifier, for trying out the page
and the app and for screenshots. Run `npm install` once, then:

```
node tools/mock-server.js tx          # then open http://localhost:8099
```

Scenarios: `standby`, `operate`, `tx`, `highswr`, `infswr`, `lowswr`, `tuneinf`, `warning`, `alarm`, `offline`, `closed`,
`tune` (plays armed → tuning → done for each new connection). Switch while it runs by opening
`http://localhost:8099/mock/<scenario>`. Point the app at it with
`SPE-Dash.exe --server=http://localhost:8099`.

`spe-server --demo` runs the real server with a simulated 1.3K-FA, which also answers the menu keys
used by fine-tuning. Add `--port 8099` if a server is already running. The FINE-TUNE page then has
a KEY RADIO button and a list of situations to try. Its settings stay in a `demo` folder.

### Diagnostic tools

The `tools/` folder has diagnostics that talk to the amp directly (run `npm install` once, and
stop the server first): `probe` (raw dump), `latency` (reply timing), `watch` (change log),
`toggletest` (OPERATE reliability), `powertest` (control-line power-on) and `rcuwatch` (TUNE LED
and screen text).

## 16. How it talks to the amplifier

Based on the SPE Expert Application Programmer's Guide (Rev. 1.1):

- The server polls with the **STATUS** command (0x90). The amp replies in about 32 ms with a
  75-byte comma-separated frame of decoded values: mode, TX, band, input, antenna and ATU, power
  level, output power, ATU and antenna SWR, voltage, current, temperatures, warning and alarm
  codes. No LCD image data is requested for normal operation.
- Polling adapts to the state: every 150 ms while transmitting, 300 ms in OPERATE, 1 s in
  STANDBY, 2 s while the amp doesn't answer. A missed reply is requested again at once.
- Keys are sent as `55 55 55 01 <code> <code>`, one at a time, and are never resent: they are
  toggles, and a resend would undo the press. The status read 60 ms later shows their effect.
- Around a tune, the server requests the amp's 371-byte LCD frames (one per RCU_ON request,
  every 0.3 s) only to read the front-panel TUNE LED, and passes it on as `tuneLed`. It does that
  only after a TUNE key, while the LED is on, and while the amp transmits in STANDBY.
- Clients get updates over the WebSocket only when a value changes, plus a refresh every few
  seconds with fresh link counters.

Source layout: `server/src/` (`protocol.rs` frames and codes, `amp.rs` serial loop, `web.rs`
HTTP and WebSocket, `config.rs` settings), `client/src/` (the native app), `public/` (the web
page), `lib/protocol.js` (used by the scripts in `tools/`), `installers/` (installer
scripts and service files), `plugins/` (`streamdeck/` and `ulanzi/`, and what they share in
`shared/`; the app's side is `client/src/door.rs`; hotkeys are in `client/src/hotkeys.rs`).

## 17. HTTP API

| Request | Result |
| --- | --- |
| `GET /api/status` | the latest decoded status as JSON |
| `GET /api/ports` | the available serial ports |
| `POST /api/port` with `{"path":"COM3"}` | switch to that port (and save it). If it can't be saved, the reply is still `ok` but carries a `warning`; the same goes for `release` and `connect` below |
| `POST /api/port/release`, `POST /api/port/connect` | close the port and leave it closed for another program, or open it again (saved; no body needed). The status message carries `portReleased`, and `connecting` while waiting for the amp's first answer |
| `POST /api/temp-unit` with `{"unit":"auto"}` | temperature unit setting: `auto`, `C` or `F` (saved). The status message carries `tempUnit` (`"C"`, `"F"`, or `null` before a reading) and `tempUnitSetting` |
| (status message) `alarmEvent` | the latest amp alarm or trip, or `null`: `{at, kind, code, text, warnings, screen}` (see [amp-protocol.md](amp-protocol.md#warnings-alarms-and-trips)) |
| (status message) `ampInfo`, `baud`, `protocol` | firmware, model, series and IP address from SYSTEM INFO, or firmware and series from the CAT report on a 1K-FA (`null` until read), the serial speed and the protocol in use |
| `POST /api/settings` with `{"action": …}` | amp settings jobs ([section 12](#12-amp-settings-set-and-cat)): `identify` (firmware; `refresh: true` reads it again), `readAll` (`only`: `"active"` or a bank/input, `cat: false` skips CAT, `choices: true` adds the lists of values), `apply` (`scope`, `changes`: `[[page, setting, value], …]`), `applyCat` (`cat`), `restoreAll` (`backup`). Refused (`kind: "refused"`) while offline, in OPERATE, transmitting, or on a 1K-FA (except `identify`, whose reply can carry a `note` for the user). Progress goes out on `/ws` as `settingsProgress` |
| `POST /api/finetune` with `{"action": …}` | [fine-tuning](#fine-tuning-the-atu-match): `start` (`continue: true` skips what the last run has tried), `stop`, `history`, `putback` (`at`: a save from the history). With `window` (any name) in `start` or `putback`, the run stops unsaved unless `{"action":"watch","window":…}` comes at least every 5 s. `start` answers at once; progress is `fineTune` in the status message |
| `POST /api/cmd/<name>` | press a key: `operate tune input band_down band_up antenna power l_minus l_plus c_minus c_plus display cat left right set backlight_on backlight_off switch_off power_on` |
| WebSocket `/ws` | pushes `{"type":"status", …}` on every change; send `{"cmd":"<name>"}` to press a key |
