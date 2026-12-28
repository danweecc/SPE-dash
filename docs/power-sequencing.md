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
| `lcd_only` | A 2K-FA standby display replied to two separate polls. Only OFF is available. No live meter or STATUS data. |
| `unconfirmed` | No confirmation within 10 seconds. No automatic repeat. Check the amplifier and other remote power sources. |
| `disconnected` | Port unavailable. No queued wake survives a port close. |

Existing automation can send `{"cmd":"switch_off"}` followed by `{"cmd":"power_on"}`. Repeated ON commands coalesce. Check `powerState` and `powerOnQueued`. Send `{"cmd":"cancel_power_on"}` or a second OFF to withdraw a queued wake. Warning R, a failed OFF write or reaching 12 seconds without meeting the guard cancels the restart.

The core can also recognize an observed SHUTDOWN LCD frame or delay an ON request shortly after a loss of STATUS. A front-panel OFF can be invisible while replies still look normal. USB alone cannot prove the supply went low, distinguish a silent held CPU from an unpowered one, or verify EEPROM completion. Other controllers can hold REMOTE ON independently. The guard times are simulator-informed defaults. Avoid asserting other wake lines and investigate an unconfirmed result before retrying. The original 1K-FA retains its separate power sequence.

## When a second controller holds REMOTE ON

**If another controller holds REMOTE ON through the beginning of the USB pulse, releasing it later can leave the amplifier OFF.** The dashboard has no separate input for the external line. It cannot tell whether a silent processor has actually lost power. Resolve the independent wake source and check the state before requesting another start. SPE-dash does not send a second pulse on a queued restart.

The bridge tests use the original applications and the Rust power controller. The external line rises 1.2 seconds after bridge attachment, after OFF was accepted. The USB pulse starts at about 5.0–5.1 seconds and lasts approximately one second. The line was asserted either [before the queued request](held-power.csv) or [after the queued request](remote-power.csv). Each release time was tried on all 37 builds in both orders.

| External release from bridge attachment | Observed outcome across the two orders |
| --- | --- |
| 3.50 s, before USB wake | 74 restarts. 72 STATUS confirmations and two LCD-only confirmations |
| 5.55 s, during USB wake | 74 unconfirmed. USB kept the old session powered until the pulse ended, then logic turned off |
| 7.20 s, after USB wake | 74 unconfirmed. Logic turned off at external release |

When REMOTE ON is present **before OFF**, all 37 simulated applications displayed POWER HELD BY REMOTE. In both the boot-held and later assertion tests 36 builds returned warning R. The 2011 build displayed the refusal without that STATUS warning. During OFF from LCD ONLY, the core polls for a checksum-valid LCD refusal. The 2011 `refusal` test starts the amp, applies REMOTE ON, sends OFF and immediately queues ON. The observed refusal cancelled the queued wake. A later release may itself cause shutdown. See Startup Lab `hardware/SHUTDOWN.md` for timing, independent reset tests and EEPROM recovery limits.

### USB reconnect and FTDI line order

In the 37 USB rows, the harness disconnected at 1.3 s with a restart pending, reopened the bridge, and simulated the driver initially asserting both lines. SPE-dash now clears RTS before DTR on open and line release. Reversing this order can momentarily produce the modeled wake combination (DTR false, RTS true). The test checks after each line write. No queued wake was replayed during seven simulated seconds after reopening. The CSV label `disconnected` records the cancelled transaction, even though the port was reopened. No physical FTDI driver, connect-time glitch or operating-system enumeration delay is simulated. A driver presenting the wake combination before the client owns the handle is beyond the client's control.

### What LCD ONLY means

For a queued FA wake, or a direct start on a known FA connection, the core can request LCD frames during the second half of the 10-second confirmation interval when STATUS is missing. It checks the 371-byte frame, signature, little-endian checksum, 2K-FA model and standby screen labels. Two replies to distinct requests must arrive at least 300 ms apart and no more than four seconds apart. Each request expires after 750 ms. A repeat without a new request cannot qualify. LCD monitoring continues and confirmation expires after four seconds without a valid screen. The core keeps probing STATUS. LCD evidence never populates operating telemetry or enables OPERATE. A different screen, including a menu or a warning, may prevent confirmation. This identifies a responsive front panel, not the firmware date or a verified CPU2 reset.

The 2011 `direct` row starts from an already unpowered rig. The two 2011 queued trials and the direct power-on test require continued LCD confirmation through 16 seconds from attachment. Select the FA protocol for this use. An already running amplifier with no STATUS at initial attachment is outside this wake test.

## Reproduce offline

[74 recorded trials](power-lab.csv) cover 37 original firmware pairs. The [loopback runner](../tools/power-lab.py) launches the Rust core against the virtual USB bridge. Each trial requests ON twice at one offset from dispatch, either 600 or 1,350 simulated ms. Both offsets fall inside the recorded OC4 tone train including spaces. Times in the CSV use bridge attachment as zero except delay_ms (requested offset) and off_gap_ms (release to wake).

All trials saw ON_ALIM release, exactly one subsequent wake assertion, a new CPU instance and a response header to a fresh LCD request. The recorded release-to-wake gap was approximately 3.24 to 3.26 simulated seconds. 36 builds reported running twice each. The 2011 2K-FA `17_05_11_A.pk1` has a different tone pattern and lacked baseline STATUS. The test sends OFF directly through the core for that image. Both now report LCD ONLY. An independent LCD probe after the core exits is additional test instrumentation.

Use a native-enabled Startup Lab installation with its Python dependencies, a private firmware directory and the Rust toolchain. From the SPE-dash root in PowerShell use the following commands.

```powershell
$env:SPE_FAST = "native"
$test = cargo test --manifest-path core/Cargo.toml --locked --lib --no-run --message-format=json |
  ForEach-Object { $_ | ConvertFrom-Json } |
  Where-Object { $_.executable -and $_.profile.test -and $_.target.name -eq "spe_core" }
python tools/power-lab.py ../SPE-Startup-Lab $firmware $test.executable power-results.csv
python tools/power-lab.py ../SPE-Startup-Lab $firmware $test.executable remote-results.csv --remote
python tools/power-lab.py ../SPE-Startup-Lab $firmware $test.executable held-results.csv --remote --held
```

The tests exercise the shared core. They do not click the graphical clients, operate a physical port or establish a safe minimum power interruption for an actual amplifier.
