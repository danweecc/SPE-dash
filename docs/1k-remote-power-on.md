# SPE Expert 1K-FA remote power-on over RS-232

**The original 1K-FA starts when the computer asserts DTR on the PC serial port.** Series I uses a 200 ms pulse. For Series II/III, SPE's Expert Console 2 defaults to a 6-second hold. RTS is not part of either 1K-FA sequence.

This guide assumes the only connection available is the PC serial link, possibly through a USB-to-RS-232 adapter. It covers the original 1K-FA. The newer Expert amplifiers use a different DTR/RTS sequence.

## Hardware confirmation

A user successfully powered a physical **Expert 1K-FA** on and off with the revised SPE-dash DTR handling. This confirms both dashboard actions on that installation. The report did not identify the hardware series, serial adapter or driver, so it cannot establish which timing branch ran or validate every adapter. The report covers explicit POWER ON and SWITCH OFF. Closing the app or disconnecting the port is a separate case.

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
| No previous valid 1K-FA reply | Generation unknown | Assert and hold when using the 1K-FA protocol. Release if a Series I unit answers. |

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

## Shutdown when exit/disconnect

In Expert Console 2, **Expert → Shutdown when exit/disconnect** controls how the **ON** button manages DTR. **A confirmed application exit always clears DTR**, regardless of the check mark. Whether that creates a high-to-low transition depends on what happened earlier in the session.

| Event | Checked (default) | Unchecked |
|---|---|---|
| ON receives no STATUS within the response timeout | Assert DTR and keep it high after the startup delay | Assert DTR and release it at the end of the startup delay |
| ON receives STATUS from an already running amplifier | Assert DTR without waiting for startup | Leave DTR in its current state |
| User changes the checkbox | Save the preference and display `Auto shutdown: ON` | Save the preference and display `Auto shutdown: OFF` |
| User confirms application exit | Clear DTR and close the port without sending OFF | Same |
| User confirms the OFF button | Clear DTR, send the OFF frame and wait 2 seconds | Same |

**Choose the preference before pressing ON.** The checkbox handler updates the registry and status bar without changing DTR. For example, start with the option checked, wait for startup to finish, then uncheck it. The status bar now says `Auto shutdown: OFF`, but DTR can still be high. Exiting can still cause a shutdown. Conversely, checking the box after DTR has been released does not immediately assert it.

If someone started the amplifier locally, pressing ON in Expert Console 2 with the option checked can give the PC power control over that already running amplifier. Merely receiving STATUS does not trigger this action. SPE describes the front-panel OFF key as ineffective while the PC holds power control.

### Exit, disconnect and explicit OFF

On a confirmed exit, the program clears DTR, stops and waits for the receive thread, then closes the serial port. The separate OFF button also sends `55 55 55 02 10 18 28` after clearing DTR.

Changing COM ports closes the old handle without sending the OFF frame. An unexpected cable pull or network failure may bypass the exit handler entirely. The resulting DTR level depends on the driver, adapter and any serial bridge. Do not rely on a lost connection to shut down the amplifier.

### Saved preferences

Expert Console 2 reads these per-user Windows registry values under `HKEY_CURRENT_USER\Software\SPE\Expert_Console`.

| Setting | Observed use |
|---|---|
| `DefaultResponseDelay` | Defaults to 500 ms for the initial response |
| `DefaultStartupDelay` | Defaults to 6,000 ms. The program rounds the loaded value down to a multiple of 100 ms. |
| `DefaultShutdown` | Defaults to `1` (checked) if the saved value is unavailable. Clicking the option saves the new value immediately. |

**Important uncertainty for unattended operation.** The Rev 2.0 guide describes deasserting DTR as a shutdown request when the PC controls power. It gives at least about 500 ms of low time and roughly one second for shutdown. The executable also has a path that releases DTR after startup. Code inspection establishes what the computer requests. It does not establish whether every physical revision stays on after that release. Verify that behavior on the target unit before relying on unattended restart or shutdown.

## How SPE-dash differs from Expert Console

The Expert Console 2 checkbox and registry settings apply only to that Windows program. In a networked SPE-dash installation, the server owns the serial port. Closing a browser tab or disconnecting a remote client leaves the server's serial session open.

The [SPE-dash power-control implementation](https://github.com/danweecc/SPE-dash/blob/main/core/src/amp.rs) releases DTR after the Series I pulse. When SPE-dash starts a Series II/III amplifier, it holds DTR as Expert Console 2 does by default. It releases DTR before SWITCH OFF, when the serial port closes, or after 30 seconds of silence from a previously responding amplifier.

**If the amplifier already answers, SPE-dash leaves DTR alone.** Expert Console 2 can assert it on an ON request with the checkbox checked. SPE-dash checks for STATUS through its normal polling loop.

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
4. Continue polling after startup. Record whether DTR is held or released. If testing the unchecked option in Expert Console 2, check whether STATUS remains available several seconds after release. If it disappears, report lost communication. Silence alone cannot prove shutdown.
5. If ordinary polling works when the amplifier is already on but remote startup fails, check whether the adapter, cable and any network serial bridge actually convey DTR.

## Evidence and reproducibility

The timing analysis used the [official SPE download page](https://www.spetlc.com/en/download-1kfa-2.html), the two programmer's guides cited above and static inspection of the Windows executables. The timing values come from software inspection. The separate [hardware confirmation](#hardware-confirmation) records the outcome without a waveform measurement. The hashes below identify the executables inside the downloaded ZIP files.

| SPE download | Executable SHA-256 |
|---|---|
| [Expert Console, Series I](https://www.spetlc.com/images/download/1K-FA/Expert_Console.zip) | `0e76ae386924cd1fe55d76a2a47a448f8768fb0a2012f1f49f76802335a7a670` |
| [Expert Console 2, Series II/III](https://www.spetlc.com/images/download/1K-FA/Expert_Console2.zip) | `018051aa0c071119112cc1f1d3a8ed6f55693310dd6884548af7b932fa7e6ca8` |

### Expert Console 2 code references

These virtual addresses refer to the Expert Console 2 executable identified above. The checkbox state is tested in the ON callbacks, while the confirmed exit path calls the DTR release routine directly.

| Virtual address | Observed function |
|---|---|
| `0x00408BEC` | Toggle the checkbox and call the preference writer |
| `0x00401E64`, `0x00401F18` | Save and load the shutdown preference, respectively |
| `0x00401FF0`, `0x00402098` | Read the startup and response delays, respectively |
| `0x00404394`, `0x0040435C` | Handle ON and send RCU_ON, respectively |
| `0x00408D5C` | Check for a response and decide whether to assert DTR |
| `0x00408E28` | After the startup delay, conditionally clear DTR and retry RCU_ON |
| `0x004029FC`, `0x00404230` | Handle application exit and the explicit OFF button, respectively |
| `0x0040A1F4`, `0x0040A214` | Assert and clear DTR through Windows `EscapeCommFunction` |
| `0x0040A11C` | Close the serial port handle |

For implementation details, see the [SPE-dash serial protocol](amp-protocol.md#power-on-control-lines-no-command) and [serial identification guide](serial-identification.md).
