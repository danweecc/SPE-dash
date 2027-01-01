# SPE-dash changelog

## 0.5.24 — not released yet

### Ulanzi Studio plugin 0.2.0

- New keys: **Antenna** and **Input** step to the amp's next antenna or input. They need the app of this version too. Not tried on a real D100H yet. [Ulanzi keys](docs/MANUAL.md#ulanzi-keys).

## 0.5.23 — 2026-12-31

### App

- **Hotkeys**: key combinations that press the amp's keys while another program is in front, for OPERATE / STANDBY and power level, and if you assign them, band, input, antenna, TUNE and amp on/off. Off until switched on under MENU → KEYS → HOTKEYS…, where the combinations can be changed. Windows, Mac, and Linux under X11 (not Wayland). [Hotkeys](docs/MANUAL.md#hotkeys).

### Ulanzi Studio plugin (new)

- OPERATE / STANDBY and power level on the keys of an Ulanzi D100H, through the SPE Dash app (0.5.16 or newer) on the same computer. Not tried on a real D100H or in Ulanzi Studio itself yet. [Ulanzi keys](docs/MANUAL.md#ulanzi-keys).

## 0.5.22 — 2026-12-30

### App (Linux)

- Under WSL the app now opens its window through X11. Before, it quit in roughly one of 10 starts ("Connection reset by peer"), because WSL's own display program crashed while the window opened.
- The installer now requires the X11 libraries the app needs, such as `libxkbcommon-x11-0`. Without that one, the app quit at every start on X11 systems. Install with `apt`, which fetches them: [Installing the app on Linux](docs/MANUAL.md#installing-the-app-on-linux).

## 0.5.21 — 2026-12-30

- The web dashboard can save incoming temperature, PA voltage, current and RF status locally under MENU > TEMP. [See the recorder and CSV fields](README.md#passive-thermal-logging). Recording sends no extra commands. Save the CSV before closing the tab.

### Amplifier support

- AMP SETTINGS and READ FIRMWARE know 13 more firmware versions: five more 1.5K-FA releases from 2020 and 2021, the 1.5K-FA of February 2019 and July 2025, the 1.5K-FA Taurus of May 2024, March 2025 and April 2025, the 1K-FA Taurus of June 2026, and the 2K-FA of March 2016 and October 2017. Tested with SPE's firmware running in Startup Lab and Menu Lab, not on real amps. The February 2019 version was checked in Menu Lab only.
- 1.5K-FA Taurus: AMP SETTINGS works. The Taurus calls itself "1.5K TAURUS" on its screen, which up to 0.5.20 was not matched to any firmware, so its settings could not be read. A Taurus version that isn't built in now uses the nearest Taurus version's menus and offers the compatibility test.
- 1K-FA Taurus: shown by its name, with HALF (500 W) and FULL (1000 W). It was shown as "SPE EXPERT 10T", with FULL as MID on a 500 W scale.
- A second alarm is now named. Many firmware versions keep reporting the first alarm until the amp is switched off, so when the amp tripped again for another reason the banner said "no alarm reported". The cause is now read from the amp's SYSTEM WARNING screen. A trip within 5 seconds of pressing OPERATE is no longer missed.

## 0.5.20 — 2026-12-29

### App and web page

- New setting for people who are sensitive to flashing lights: **STEADY** stops the blinking of STANDBY, ARMED, TUNING, the web page's alarm banner and the fine-tune STOP TRANSMITTING box. It is under MENU → VIEW. The web page starts steady if the system is set to reduce motion. FLASHING stays the default.
- App: the SIZE tab in MENU is now called VIEW. It holds the app size, layout, theme, sound and flashing settings.
- The app and the web page now say so when the chosen serial port can't be saved for the next start, and why. Until now this was only in the log.

## 0.5.19 — 2026-12-28

### App

- Windows: at start, the app checks that text really appears, and switches to another graphics driver or to its built-in font if it doesn't. Cards without Vulkan or DirectX 12 now use simpler OpenGL drawing. This fixes a window that showed every panel and key but no text on a GeForce 210; the user confirmed it. `--plain-opengl` and `--software-graphics` choose a way by hand. The result is in the local log.

## 0.5.18 — 2026-12-28

### App

- Lighter on slow PCs. In STANDBY the blinking chip made the app redraw in bursts (about 10 pictures a second in a Linux test). It now draws about 2. While transmitting, the peak mark redraws only when it moves. A user reported disturbed FT8 audio while the window was open; this is the likely cause, not yet confirmed on that PC.
- Windows: the app runs below normal priority, so programs carrying the radio's audio go first. The threads that talk to the amp keep normal priority.
- The local log names the graphics adapter in use. `Cpu` means the processor draws every picture.

## 0.5.17 — 2026-12-28

### Power control

- Show LCD ONLY for validated 2K-FA standby replies without STATUS. Clear RTS before DTR when releasing lines. [External REMOTE ON and reconnect tests](docs/power-sequencing.md#when-a-second-controller-holds-remote-on) cover 37 firmware builds.

- [Queue or cancel a restart during shutdown](docs/power-sequencing.md) from the desktop and web clients. The shared core waits for quiet before pulsing the FA wake lines and checks for fresh replies. Tested against 37 simulated firmware builds.

- A queued restart sends one FA pulse and waits for two fresh STATUS replies. A refused OFF or a closed serial port cancels the request. Check other REMOTE ON sources if startup remains UNCONFIRMED.
- Update both the server and app for remote operation, or the app alone for local mode. The original 1K-FA retains its series-specific DTR timing.

### Distribution

- Removed the retired Node.js server, old PowerShell installation scripts and browser launchers. Use the packaged server and native app.

### Simulator

- [SPE Startup Lab](https://github.com/danweecc/SPE-Startup-Lab) now has its own public repository. The [hardware reference](https://github.com/danweecc/SPE-Startup-Lab/tree/main/hardware) covers the front panel, relay routing, warnings and control signals. The bundled version remains available.

### Hardware confirmation

- **Expert 1K-FA** — A user confirmed that POWER ON and SWITCH OFF both work on a physical amplifier with the revised DTR handling. The hardware series and adapter were unspecified. See the [series-specific timing and cable requirements](docs/1k-remote-power-on.md). This entry records a field result with no change to serial timing or application code.
