# SPE-dash changelog

## Unreleased

- The web dashboard can save incoming temperature, PA voltage, current and RF status locally under MENU > TEMP. [See the recorder and CSV fields](README.md#passive-thermal-logging). Recording sends no extra commands. Save the CSV before closing the tab.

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
