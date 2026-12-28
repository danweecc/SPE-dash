# Restarting during the shutdown tones

When switching off a dual-PIC32 amplifier, press **QUEUE ON** to request a restart. **CANCEL ON** withdraws the request while shutdown continues. The compact client uses its power button for both actions. Keep the server connected to the same port. A queued request lives in the server process and is shared by all clients. Closing a browser tab does not cancel it.

A pulse during the Morse 73 can finish too soon or keep the old application powered while it waits for the logic supply to disappear. A standby reply during the tones can come from that old application. See the **Power-on during the Morse farewell** experiments in Startup Lab’s `hardware/ARMING.md`.

## What SPE-dash observes

| State in the status message | Behaviour |
| --- | --- |
| `shutting_down` | OFF accepted locally. The timer starts when the OFF command is sent and restarts on retransmission. Additional keys and fine tuning are blocked. |
| `waiting_off` | At least 3 seconds since OFF. Wait for **both** 5 seconds from OFF and 3 seconds without STATUS. |
| `off` | No online session. With a pending wake, issue one FA DTR/RTS sequence after the guard. Skip the other model's fallback pulse. |
| `starting` | For a queued wake, require replies to two STATUS polls at least 150 ms apart. |
| `running` | Communication established. Check STANDBY, warnings and other indications separately. |
| `unconfirmed` | No confirmation within 10 seconds. No automatic repeat. Check the amplifier and other remote power sources. |
| `disconnected` | Port unavailable. No queued wake survives a port close. |

Existing automation can send `{"cmd":"switch_off"}` followed by `{"cmd":"power_on"}`. Repeated ON commands coalesce. Check `powerState` and `powerOnQueued`. Send `{"cmd":"cancel_power_on"}` or a second OFF to withdraw a queued wake. Warning R, a failed OFF write or reaching 12 seconds without meeting the guard cancels the restart.

The core can also recognize an observed SHUTDOWN LCD frame or delay an ON request shortly after a loss of STATUS. A front-panel OFF can be invisible while replies still look normal. USB alone cannot prove the supply went low, distinguish a silent held CPU from an unpowered one, or verify EEPROM completion. Other controllers can hold REMOTE ON independently. The guard times are simulator-informed defaults. Avoid asserting other wake lines and investigate an unconfirmed result before retrying. The original 1K-FA retains its separate power sequence.

## Reproduce offline

[74 recorded trials](power-lab.csv) cover 37 original firmware pairs. The [loopback runner](../tools/power-lab.py) launches the Rust core against the virtual USB bridge. Each trial requests ON twice at one offset from dispatch, either 600 or 1,350 simulated ms. Both offsets fall inside the recorded OC4 tone train including spaces. Times in the CSV use bridge attachment as zero except delay_ms (requested offset) and off_gap_ms (release to wake).

All trials saw ON_ALIM release, exactly one subsequent wake assertion, a new CPU instance and a response header to a fresh LCD request. The recorded release-to-wake gap was 3.239 to 3.2605 simulated seconds. 36 builds reported running twice each. The 2011 2K-FA `17_05_11_A.pk1` has a different tone pattern and lacked baseline STATUS. The test sends OFF directly through the core for that image. Both trials correctly ended unconfirmed despite successful LCD probes. The LCD probe is test instrumentation only.

Use a native-enabled Startup Lab installation with its Python dependencies, a private firmware directory and the Rust toolchain. From the SPE-dash root in PowerShell use the following commands.

```powershell
$env:SPE_FAST = "native"
$test = cargo test --manifest-path core/Cargo.toml --locked --lib --no-run --message-format=json |
  ForEach-Object { $_ | ConvertFrom-Json } |
  Where-Object { $_.executable -and $_.profile.test -and $_.target.name -eq "spe_core" }
python tools/power-lab.py ../SPE-Startup-Lab $firmware $test.executable power-results.csv
```

The tests exercise the shared core. They do not click the graphical clients, operate a physical port or establish a safe minimum power interruption for an actual amplifier.
