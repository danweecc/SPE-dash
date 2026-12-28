# SPE-dash changelog

## Unreleased

### Power control

- [Queue or cancel a restart during shutdown](docs/power-sequencing.md) from the desktop and web clients. The shared core waits for quiet before pulsing the FA wake lines and checks for fresh replies. Tested against 37 simulated firmware builds.

### Simulator

- [SPE Startup Lab](https://github.com/danweecc/SPE-Startup-Lab) now has its own public repository. The [hardware reference](https://github.com/danweecc/SPE-Startup-Lab/tree/main/hardware) covers the front panel, relay routing, warnings and control signals. The bundled version remains available.

### Hardware confirmation

- **Expert 1K-FA** — A user confirmed that POWER ON and SWITCH OFF both work on a physical amplifier with the revised DTR handling. The hardware series and adapter were unspecified. See the [series-specific timing and cable requirements](docs/1k-remote-power-on.md). This entry records a field result with no change to serial timing or application code.
