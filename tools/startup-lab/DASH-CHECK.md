# Testing SPE-dash with Startup Lab

Use the **LAB (Startup Lab, localhost)** port to run the graphical dashboard against a simulated amplifier on the same computer. You can test the complete path from a browser button to the guest firmware and back to the display. You need neither an amplifier nor a virtual COM driver.

These examples assume the full repository. If you downloaded the Startup Lab ZIP, run the simulator commands inside its extracted folder and build the dashboard from the [matching source](https://github.com/danweecc/SPE-dash/tree/startup-lab-v0.16.0) in a separate terminal. Use a checkout containing both [the Rust LAB port](../../core/src/lab.rs) and [the matching bridge](bridge.py). Build both sides together. The dashboard requires the LAB2 clock handshake. The v0.15.0 Startup Lab ZIP and LAB1-only bridges predate it. The commands below use PowerShell, Python 3.12 and Rust with Cargo. Start each terminal in the **SPE-dash repository root**.

> **Keep the test isolated.** Use a separate server configuration and pass --serial LAB every time. Check the selected port before sending keys. Avoid AUTO and all physical COM, USB ID and D2XX entries. The port list may show attached hardware. Selecting a physical port could operate a real amplifier. Keep both services on loopback. The bridge accepts one local client and has no authentication.

The [post-0.16.0 development version](REALTIME.md) also accepts **--realtime** for 1× pacing and **--record** for a new offline replay file.

## 1. Start one simulated amplifier

### A. Paired SPE applications, headless

Use your own supported firmware package. This example uses the 1.3K-FA build tested below. The file stays on your computer.

~~~powershell
cd tools/startup-lab
python -m pip install -r requirements.txt
python serve_lab.py "D:/downloads/09_11_21_B_V3.pk2" --cat-none
~~~

Wait for the message naming 127.0.0.1:17332. Leave this terminal running. The optional --cat-none seeds input 1 in the disposable EEPROM to avoid a CAT prompt **only for this build**. Omit it for other files. Add --trace to see incoming bytes and the first and last LCD rows. Repeating the command starts a fresh fixture. Configuration, identity and calibration are synthetic and can differ from an individual unit.

### B. Interactive front panel

For side-by-side LCD and key testing, use this command in place of serve_lab.py after installing the same requirements.

~~~powershell
cd tools/startup-lab
python panel.py "D:/downloads/09_11_21_B_V3.pk2"
~~~

Start **Run**, wait for standby and clear any startup prompt in the simulator. Keep **USB attached** and **USB open** enabled. On **Virtual serial**, click **Enable TCP 17332**. Leave the simulation running. Pausing it also pauses the bridge. Avoid local keys while a dashboard settings job is navigating menus.

### C. No vendor firmware

The [C example](c-lab/README.md) builds two original applications. It is useful for testing the dashboard connection, ANT and alarm handling. It has no SPE setup menus.

~~~powershell
cd tools/startup-lab/c-lab
python -m pip install -r ../requirements.txt
python -m pip install --target .tools -r requirements.txt
python run.py --serve
~~~

## 2. Start SPE-dash in a second terminal

~~~powershell
$cfg = Join-Path $env:TEMP "spe-dash-lab-only.json"
cargo run --locked --manifest-path server/Cargo.toml -- --config "$cfg" --host 127.0.0.1 --port 18652 --serial LAB
~~~

Open [the local dashboard](http://127.0.0.1:18652/). Check **LAB (Startup Lab, localhost)** and **ONLINE**. The port list shows LAB only when it was selected with --serial LAB (app: --local=LAB) or in the settings file. ONLINE means the firmware answered. Use the newer FA protocol for the examples here. The normal 115200 setting is fine. The command-line override can leave a different saved port in the JSON file, so retain the flag on restart.

## 3. Exercise the dashboard

| Test | Procedure and expected result |
|---|---|
| Live status | Compare the model, standby, band and antenna with the simulated panel. Switch between the full and compact views. |
| Key and readback | On the 2021 example in standby, press BAND + once and wait for 30 m. Press BAND - once to return to 40 m. Check the actual result before retrying. Both keys worked even though the server logged missing acknowledgements. |
| LCD and identification | Open MENU, INFO, READ FIRMWARE. This navigates the guest LCD. The example reported 09_11_21_B_V3, First Series, in 8.9 seconds. This identifies the fixture. |
| Settings | Open [Settings](http://127.0.0.1:18652/settings.html) and let the initial read finish. On this computer a [native LAB2 run](PERFORMANCE.md#graphical-dashboard-under-load) took 72.7 seconds. A historical pre-clock Python run took 286.7 seconds. Allow several minutes. Keep the page open to use SAVE BACKUP. Save lab files separately from real backups. |
| Restore experiment | Use a disposable SPE fixture. Save a baseline, change one visible setting such as keyboard beep, apply, read again and confirm the change. Choose RESTORE A BACKUP, review the proposed changes, apply and read again. Compare both inputs, banks, CAT and antenna assignments where available. A matching screen alone cannot establish that EEPROM stayed untouched. |
| Firmware-free keys and alarm | With the C example press ANT twice, waiting for 1 to 2 to 1. The server received both ACKs. Stop the C process with Ctrl+C and run **python run.py --serve --spi-loss**. After reconnect the browser showed **ALARM: AMPLIFIER PROTECTION**. Restart without the flag to clear the simulated fault. |

The original identification time above came from a headless simulated run before clock synchronisation. The browser check covered the web UI, identification and settings read on one SPE package. It did not complete a graphical restore on every package. The C example has synthetic meter fields and a small command subset. Its alarm is a deliberate test signal.

## How fast does the simulator run?

The figures below are for the Python backend. For the optional compiled helper see [native acceleration and accuracy tests](PERFORMANCE.md). After building the helper, add **--native** to the headless command.

Add **--timing** to the headless command to see host seconds per simulated second. A reading of 6 means each simulated second took six real seconds. At that rate an uncorrected one-second host pulse would span only about 167 ms of guest time. LAB2 instead waits for the simulated clock to advance. The rate varies with CPU load, firmware activity, tracing and panel rendering.

On 09_11_21_B_V3 the first 2.1 simulated seconds took 5.26 host seconds. Four subsequent one-second standby samples took 4.41, 4.53, 4.47 and 4.44 seconds, averaging **4.46 times slower than real time**. During the separate dashboard settings read, the first CAT request and final standby LCD reads bracketed about 60 simulated seconds in 286.7 host seconds, roughly **4.8 host seconds per simulated second**. These are local measurements against the simulator clock. No physical amplifier was timed.

Use simulated timestamps to compare firmware behaviour. Use host time for browser latency, retries and control-line pulses. Dividing a complete settings job by a fixed factor will give a poor estimate of hardware performance because parts of the job wait on host timers.

### What follows simulated time

The dashboard reads the guest clock directly. There is no speed multiplier to set. The clock starts afresh on each connection. It continues while the virtual USB adapter is connected and the board is off so that a power-on pulse can start the CPUs.

| Measured in | Examples |
|---|---|
| Simulated time | DTR and RTS transitions, power-on polling window, STATUS and LCD polling, response and ACK deadlines, post-command delay, menu redraw and storage waits, offline threshold |
| Host time | TCP connection and reconnect, stalled-clock detection, web UI refresh, logged ACK latency and total settings job duration |

A remote key is still one serial command. The guest firmware determines how long the key acts. LAB does not synthesize a physical key hold. The dashboard waits for an ACK or timeout and checks the resulting state. After an ACK the configured afterCmdMs delay now counts simulated milliseconds. The bridge does not accelerate the emulator.

For a timing trace append **--trace --timing**. Each incoming request and control-line change starts with the board time in milliseconds. Subtract those timestamps to measure spacing at the board. Compare against the server's host timestamps to see how much wall time passed. A software trace has scheduling jitter and does not establish exact electrical timing.

## How USB and serial fit together

~~~text
Browser  <--- HTTP and WebSocket on 127.0.0.1:18652 --->  spe-server
                                                             |
                                                    Rust serial interface
                                                             |
                                                       LAB transport
                                                             |
                                               TCP on 127.0.0.1:17332
                                                             |
                                                   Startup Lab bridge
                                                   /                \
                                  CPU1 UART2 RX and TX        virtual DTR and RTS
                                      SPE commands               wake circuit
~~~

| Interface | What it carries |
|---|---|
| Hardware USB serial | In normal hardware use the computer can access a USB serial adapter through a COM/tty driver or a supported direct FTDI interface. The dashboard exchanges binary serial bytes and can set modem control lines. |
| LAB | The Rust worker uses the same serial API for commands, LCD, STATUS and ACK. A local socket replaces the host driver and adapter. The bridge injects received bytes into **Main UART2** and returns guest TX bytes. It creates no OS port. USB enumeration, FTDI drivers, electrical levels, baud timing and cable faults are outside this test. |
| CAT1 and CAT2 | **Peer UART2** and **Peer UART1** respectively. Feed radio traffic separately in Virtual serial with the corresponding CAT mode enabled. Dashboard traffic does not automatically feed CAT or set the operating frequency. |
| REMOTE ON | Separate virtual input on the board. Change it from the panel. The LAB serial stream does not drive this input. |
| SIM | SPE-dash's built-in behavioural target. It does not run the paired applications in Startup Lab. |

### Power and disconnection

For routine dashboard work, start with the board already powered. To test wake from an unpowered state, stop the original simulator and relaunch from tools/startup-lab.

~~~powershell
python serve_lab.py "D:/downloads/09_11_21_B_V3.pk2" --cat-none --start-off --timing
~~~

Start the server as above, wait for **AMP OFF** with LAB selected and press **POWER ON** once. Allow the line sequence to finish before reading settings. LAB uses a 10-second simulated polling window and skips the legacy retry during wake. Physical serial defaults are unchanged.

In a LAB2 browser run with 09_11_21_B_V3 the first DTR transition occurred at 3938.5 simulated ms. The next two timed transitions occurred at 4933.5 and 6937.5 ms, giving offsets of **995 ms and 2999 ms**. The dashboard reported ONLINE after 4.0 host seconds. BAND + and BAND - returned the display to 40 m via 30 m, despite both missing ACKs. READ FIRMWARE succeeded in 10.1 host seconds.

On the panel enable the schematic wake model, cut simulated board power while leaving mains and logic available, keep both USB switches on and release REMOTE ON and other wake sources. Watch the board events for the optocoupler, startup and ON_ALIM hold. The headless **--power** option enables the same circuit with the guest already powered.

The newer FA dashboard sequence uses logical asserted states. The first two steps are issued together.

| Elapsed simulated time in LAB2 | DTR | RTS |
|---|---|---|
| Start | asserted | clear |
| Immediately after | clear | asserted |
| 1 second | asserted | clear |
| 3 seconds | clear | clear |

The 2K-derived model recognises RTS asserted with DTR clear while mains is present. The application must take over the hold. The bridge can stay connected with the board off. Losing virtual USB drops the connection and releases both lines. Host time and emulated time can diverge. The automated test replays the line steps in simulated time. Actual wall-clock wake reliability and wiring on other hardware series remain unverified. The C example accepts line events but has no wake circuit. The legacy 1K-FA has a separate protocol and is outside these tests.

### Independent serial check

Stop spe-server first. Leave the bridge running and the guest awake. Run this from a Python prompt or save it as a script. The raw binary request asks for an LCD frame. TCP reads may split a frame.

~~~python
import socket

with socket.create_connection(("127.0.0.1", 17332), timeout=5) as sock:
    sock.sendall(bytes.fromhex("55 55 55 01 80 80"))
    frame = bytearray()
    while len(frame) < 371:
        part = sock.recv(371 - len(frame))
        if not part:
            raise EOFError("bridge closed")
        frame.extend(part)
    assert frame[:4] == bytes.fromhex("AA AA AA 6A")
    assert sum(frame[7:-2]) & 0xffff == int.from_bytes(frame[-2:], "little")
    print(len(frame), "bytes, LCD checksum OK")
~~~

Raw clients send SPE bytes directly with no line endings or modem controls. The bridge also accepts old **SPELAB1** clients with raw UART replies. The current dashboard requires **SPELAB2** followed by LF, then **LAB2** and an initial clock frame from the bridge. Each subsequent frame in either direction has a one-byte tag, one-byte payload length and payload.

| Tag | Direction | Payload |
|---|---|---|
| 1 | Both | Up to 255 UART bytes. Reassemble the stream across frames. |
| 2 and 3 | Host to bridge | One byte, 0 or 1, for DTR or RTS respectively |
| 4 | Bridge to host | Eight-byte unsigned little-endian simulated microseconds. Sent at connection, approximately every 5 simulated ms and with returning UART data. |

The Rust adapter removes clock frames before the SPE parser sees any bytes. These tags belong only to the local bridge. Never send the handshake to an amplifier.

## Results and troubleshooting

* **No LAB option** — start with --serial LAB, and build the server and web assets from this checkout. A previous binary may only support hardware and SIM.
* **Connecting or offline** — confirm one listener on 17332, one client, an advancing guest, both USB switches and a matching bridge version. Close any raw test client. The browser connects to 18652. Switching targets may require a fresh dashboard session and a new firmware read.
* **Slow or lost keys** — The minimum LAB2 response deadline is 500 simulated ms, command ACK 300 simulated ms and offline interval 2 simulated seconds. Larger configured values still apply. Watch --trace and read back state before repeating a toggle.
* **Paused or reset board** — if clock updates stop for 15 host seconds with no incoming data, the client closes the link and retries. A backward clock disconnects the session. Resume the simulator and check the actual LCD before starting another operation.
* **EEPROM evidence** — [Menu Lab trials](../menu-settings/lab-roundtrip.json) compared initial and restored settings after changing beep on 25 supported builds. All matched. The initial read recorded writes on 21 builds. Each pair counts byte writes and value changes, including temporary changes. These are separate Python menu tests. The [paired-board test](restore28.py) returned ANT 1 to 2 to 1 on 40 m on [all 28 builds](restore-28.jsonl). Every restore wrote EEPROM. No bytes differed from the pre-test image at the end. Neither test establishes a complete dashboard restore across 28 builds.
* **Shutdown** — stop the server with Ctrl+C first. Disable TCP in the panel or stop the simulator with Ctrl+C. Keep the lab configuration and backups separate.

For bridge regression tests run **python test_bridge_lab.py** from tools/startup-lab. Append a supported package path to include the simulated wake test. See the [panel guide](GUIDE.md) for further experiments.
