# SPE-dash changelog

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
