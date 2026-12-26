# Testing SPE-dash with Startup Lab

Use the **LAB (Startup Lab, localhost)** port to run the graphical dashboard against a simulated amplifier on the same computer. You can test the complete path from a browser button to the guest firmware and back to the display. You need neither an amplifier nor a virtual COM driver.

Use a checkout containing both [the Rust LAB port](../../core/src/lab.rs) and [the matching bridge](bridge.py). The v0.15.0 Startup Lab ZIP predates this handshake. The commands below use PowerShell, Python 3.12 and Rust with Cargo. Start each terminal in the **SPE-dash repository root**.

> **Keep the test isolated.** Use a separate server configuration and pass --serial LAB every time. Check the selected port before sending keys. Avoid AUTO and all physical COM, USB ID and D2XX entries. The port list may show attached hardware. Selecting a physical port could operate a real amplifier. Keep both services on loopback. The bridge accepts one local client and has no authentication.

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

Open [the local dashboard](http://127.0.0.1:18652/). Check **LAB (Startup Lab, localhost)** and **ONLINE**. LAB in the list means the client supports it. ONLINE means the firmware answered. Use the newer FA protocol for the examples here. The normal 115200 setting is fine. The command-line override can leave a different saved port in the JSON file, so retain the flag on restart.

## 3. Exercise the dashboard

| Test | Procedure and expected result |
|---|---|
| Live status | Compare the model, standby, band and antenna with the simulated panel. Switch between the full and compact views. |
| Key and readback | On the 2021 example in standby, press BAND + once and wait for 30 m. Press BAND - once to return to 40 m. Check the actual result before retrying. Both keys worked even though the server logged missing acknowledgements. |
| LCD and identification | Open MENU, INFO, READ FIRMWARE. This navigates the guest LCD. The example reported 09_11_21_B_V3, First Series, in 8.9 seconds. This identifies the fixture. |
| Settings | Open [Settings](http://127.0.0.1:18652/settings.html) and let the initial read finish. The server recorded a successful readAll in 286.7 seconds on this computer. Keep the page open to use SAVE BACKUP. Save lab files separately from real backups. |
| Restore experiment | Use a disposable SPE fixture. Save a baseline, change one visible setting such as keyboard beep, apply, read again and confirm the change. Choose RESTORE A BACKUP, review the proposed changes, apply and read again. Compare both inputs, banks, CAT and antenna assignments where available. A matching screen alone cannot establish that EEPROM stayed untouched. |
| Firmware-free keys and alarm | With the C example press ANT twice, waiting for 1 to 2 to 1. The server received both ACKs. Stop the C process with Ctrl+C and run **python run.py --serve --spi-loss**. After reconnect the browser showed **ALARM: AMPLIFIER PROTECTION**. Restart without the flag to clear the simulated fault. |

The measured times come from a headless simulated run. The browser check covered the web UI, identification and settings read on one SPE package. It did not complete a graphical restore on every package. The C example has synthetic meter fields and a small command subset. Its alarm is a deliberate test signal.

## How fast does the simulator run?

Add **--timing** to the headless command to see host seconds per simulated second. A reading of 6 means each simulated second took six real seconds. During that interval a one-second host pulse spans about 167 ms of guest time. The rate varies with CPU load, firmware activity, tracing and panel rendering.

On 09_11_21_B_V3 the first 2.1 simulated seconds took 5.26 host seconds. Four subsequent one-second standby samples took 4.41, 4.53, 4.47 and 4.44 seconds, averaging **4.46 times slower than real time**. During the separate dashboard settings read, the first CAT request and final standby LCD reads bracketed about 60 simulated seconds in 286.7 host seconds, roughly **4.8 host seconds per simulated second**. These are local measurements against the simulator clock. No physical amplifier was timed.

Use simulated timestamps to compare firmware behaviour. Use host time for browser latency, retries and control-line pulses. Dividing a complete settings job by a fixed factor will give a poor estimate of hardware performance because parts of the job wait on host timers.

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

Start the server as above, wait for **AMP OFF** with LAB selected and press **POWER ON** once. The browser test reached ONLINE 3.2 seconds after the command in one run. An earlier run took 23 seconds under load and triggered an unnecessary legacy retry. LAB now allows 45 seconds on the selected protocol and skips that retry. The physical serial defaults are unchanged.

On the panel enable the schematic wake model, cut simulated board power while leaving mains and logic available, keep both USB switches on and release REMOTE ON and other wake sources. Watch the board events for the optocoupler, startup and ON_ALIM hold. The headless **--power** option enables the same circuit with the guest already powered.

The newer FA dashboard sequence uses logical asserted states. The first two steps are issued together.

| Elapsed host time | DTR | RTS |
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

Raw clients send SPE bytes directly with no line endings or modem controls. The dashboard instead sends ASCII **SPELAB1** followed by LF and waits for **LAB1**. After that each host message is a one-byte tag, one-byte payload length and payload. Tag 1 carries serial bytes, tag 2 DTR and tag 3 RTS. Each line payload is one byte, 0 or 1. Replies after the handshake are raw UART bytes. These tags belong only to the local bridge. Never send the handshake to an amplifier.

## Results and troubleshooting

* **No LAB option** — build the server and web assets from this checkout. A previous binary may only support hardware and SIM.
* **Connecting or offline** — confirm one listener on 17332, one client, an advancing guest, both USB switches and a matching bridge version. Close any raw test client. The browser connects to 18652. Switching targets may require a fresh dashboard session and a new firmware read.
* **Slow or lost keys** — LAB raises the minimum response deadline to 3 seconds, command ACK to 1.8 seconds and offline interval to 8 seconds. Watch --trace and read back state before repeating a toggle.
* **EEPROM evidence** — [Menu Lab trials](../menu-settings/lab-roundtrip.json) compared initial and restored settings after changing beep on 25 supported builds. All matched. The initial read recorded writes on 21 builds. Each pair counts byte writes and value changes, including temporary changes. These are separate Python menu tests. The [paired-board test](restore28.py) returned ANT 1 to 2 to 1 on 40 m on [all 28 builds](restore-28.jsonl). Every restore wrote EEPROM. No bytes differed from the pre-test image at the end. Neither test establishes a complete dashboard restore across 28 builds.
* **Shutdown** — stop the server with Ctrl+C first. Disable TCP in the panel or stop the simulator with Ctrl+C. Keep the lab configuration and backups separate.

For bridge regression tests run **python test_bridge_lab.py** from tools/startup-lab. Append a supported package path to include the simulated wake test. See the [panel guide](GUIDE.md) for further experiments.
