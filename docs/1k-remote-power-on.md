# SPE Expert 1K-FA remote power-on over RS-232

**The original 1K-FA starts when the computer asserts DTR on the PC serial port.** Series I uses a 200 ms pulse. For Series II/III, SPE's Expert Console 2 defaults to a 6-second hold. RTS is not part of either 1K-FA sequence.

This guide assumes the only connection available is the PC serial link, possibly through a USB-to-RS-232 adapter. It covers the original 1K-FA. The newer Expert amplifiers use a different DTR/RTS sequence.

## Connection requirements

- Use **9600 baud, 8 data bits, no parity, 1 stop bit**, with flow control disabled. The radio CAT baud setting does not affect this connection.
- The adapter and cable must carry **DTR on DE-9 pin 4** alongside the serial data lines and ground. A three-wire cable can pass STATUS perfectly while leaving remote power-on unavailable.
- At the serial API, asserted means DTR on. SPE specifies more than +5 V for the asserted state and 0 V or below for the released state at the RS-232 interface. Use the adapter's DTR control. These are RS-232 levels, not USB or TTL pin levels.
- Keep RTS inactive for the 1K-FA. Some drivers assert DTR briefly on port open. Keep one session open and avoid repeated reconnects as a polling strategy.

See the wiring and control descriptions on page 4 of SPE's [Rev 1.0 guide](https://www.spetlc.com/images/download/1K-FA/Expert-Protocol-EN.pdf#page=4) and [Rev 2.0 guide](https://www.spetlc.com/images/download/1K-FA/EXPERT_Protocol_2.pdf#page=4).

## Choose the sequence from the last valid STATUS

An amplifier that is off cannot report its generation. Use a previous valid reply from the same amplifier if available. Silence alone cannot distinguish a powered-off amplifier from a disconnected cable or an incorrect serial configuration.

For the original 1K-FA, a STATUS frame starts with `AA AA AA 1E`, followed by 30 data bytes and the low byte of their sum. Validate the complete 35-byte frame before interpreting the first data byte, at zero-based frame offset 4.

| Byte 4 | Interpretation | SPE-dash DTR timing for the 1K-FA |
|---|---|---|
| `80` | Series I | Assert for 200 ms, then release |
| `A0` | Series II/III, configured to start in STANDBY | Assert and hold |
| `A1` | Series II/III, configured to start in OPERATE | Assert and hold |
| No previous valid 1K-FA reply | Generation unknown | Assert and hold when using the 1K-FA protocol |

The low bit of `A0` or `A1` describes the startup setting. It cannot distinguish Series II from III. Check the actual operating state after startup. Do not assume STANDBY.

## What SPE's Windows programs do

### Series I — Expert Console

| Time from ON | Action |
|---|---|
| 0 ms | Assert DTR |
| 200 ms | Release DTR |
| 2,200 ms | Send RCU_ON to request console updates |

The executable calls the Windows serial control function, sleeps for 200 ms, clears DTR and sleeps for another 2,000 ms. The second delay occurs **after** DTR is released. SPE's Rev 1.0 guide warns that keeping DTR high for more than 500 ms gives the computer power control and prevents front-panel OFF while DTR stays high.

### Series II/III — Expert Console 2

| Time from ON, using defaults | Action if the amplifier was off |
|---|---|
| 0 ms | Send RCU_ON and wait for STATUS |
| About 500 ms | If there is no valid response, assert DTR |
| About 6,500 ms | Apply the shutdown preference and send RCU_ON again |

The 500 ms response timeout precedes the 6-second DTR interval. An answering amplifier does not need the startup delay. SPE gives **3 to 4.5 seconds** as the typical hardware startup time. The **6 seconds** is the program's default allowance, not a measured minimum.

Static analysis found three settings in Expert Console 2.

| Setting | Observed use |
|---|---|
| `DefaultResponseDelay` | Defaults to 500 ms for the initial response |
| `DefaultStartupDelay` | Defaults to 6,000 ms. The program rounds the loaded value down to a multiple of 100 ms. |
| `DefaultShutdown` | Controls the **Expert → Shutdown when exit/disconnect** preference |

With the shutdown preference **enabled**, Expert Console 2 keeps DTR asserted while connected and releases it at shutdown. With it **disabled**, the program clears DTR at the end of the startup delay.

**Important uncertainty for unattended operation.** The Rev 2.0 guide describes deasserting DTR as a shutdown request when the PC controls power. It gives at least about 500 ms of low time and roughly one second for shutdown. The executable also has a path that releases DTR after startup. Code inspection establishes what the computer requests. It does not establish whether every physical revision stays on after that release. Verify that behavior on the target unit before relying on unattended restart or shutdown.

## How SPE-dash differs from Expert Console

The [SPE-dash power-control implementation](https://github.com/danweecc/SPE-dash/blob/main/core/src/amp.rs) releases DTR after the Series I pulse. For Series II/III it holds DTR until SWITCH OFF, until the port closes, or until the amp has been silent for 30 s, like Expert Console 2 with its shutdown preference enabled. It never asserts DTR for an amplifier that already answers. It checks for a valid STATUS through its normal polling loop. It does not reproduce the Windows application's console-update session.

| Purpose | Complete serial frame, hexadecimal |
|---|---|
| Expert Console enables console updates with RCU_ON | `55 55 55 01 80 80` |
| SPE-dash polls STATUS with RCU_OFF when console updates are off | `55 55 55 01 81 81` |
| Original 1K-FA remote OFF key | `55 55 55 02 10 18 28` |

None of these byte sequences supplies the power-on signal. **DTR is a separate modem-control line.** A serial bridge that forwards only data bytes cannot reproduce the pulse.

SPE-dash refuses power-on when the amplifier is online or the port is closed. If OFF is requested while DTR is held, it releases DTR first. If no amplifier answers after nine seconds, SPE-dash can try the other amplifier family's sequence once. That fallback addresses uncertainty about the connected model. It is not a second 1K-FA startup stage.

## Remote verification

1. Record the last valid STATUS generation, the port and the requested DTR transitions with timestamps.
2. On an explicit power-on request, check for an existing valid response before pulsing DTR. Keep the port open through the entire sequence.
3. Record the first valid STATUS and check the reported STANDBY or OPERATE state. A successful serial write alone does not confirm startup.
4. Continue polling after release. Record whether STATUS remains available several seconds later. If it disappears, report lost communication. Silence alone cannot prove shutdown.
5. If ordinary polling works when the amplifier is already on but remote startup fails, check whether the adapter, cable and any network serial bridge actually convey DTR.

## Evidence and reproducibility

The timing analysis used the [official SPE download page](https://www.spetlc.com/en/download-1kfa-2.html), the two programmer's guides cited above and static inspection of the Windows executables. No physical amplifier or electrical waveform was measured. The hashes below identify the executables inside the downloaded ZIP files.

| SPE download | Executable SHA-256 |
|---|---|
| [Expert Console, Series I](https://www.spetlc.com/images/download/1K-FA/Expert_Console.zip) | `0e76ae386924cd1fe55d76a2a47a448f8768fb0a2012f1f49f76802335a7a670` |
| [Expert Console 2, Series II/III](https://www.spetlc.com/images/download/1K-FA/Expert_Console2.zip) | `018051aa0c071119112cc1f1d3a8ed6f55693310dd6884548af7b932fa7e6ca8` |

For implementation details, see the [SPE-dash serial protocol](amp-protocol.md#power-on-control-lines-no-command) and [serial identification guide](serial-identification.md).
