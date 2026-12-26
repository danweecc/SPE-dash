# SPE-dash connection check

The [existing Startup Lab](README.md) can run paired SPE applications with their remote command handler. Its optional bridge exposes the main UART2 byte stream on localhost. The normal SPE-dash port selector does not directly open this raw TCP endpoint. The built-in SIM port is a different behavioural model. The [original C pair](c-lab/README.md) currently only emits internal diagnostic bytes.

## Repeat the Rust connection test

Use a full checkout with the matching core source, Rust/Cargo and Startup Lab's Python requirements. Run this from tools/startup-lab with a private package. No running dashboard, GUI or virtual COM cable is needed.

~~~powershell
python dash_check.py D:/downloads/09_11_21_B_V3.pk2
~~~

The check creates a disposable copy of spe-core, adapts its existing test port to an ephemeral IPv4 loopback socket and starts a fresh paired Rig. The Rust Amp worker, framing and settings identification logic run against the simulated SPE applications. Only the temporary test copy is changed. The adapter depends on the layout of the Rust test module. It forces the newer protocol and uses a 3000 ms response deadline and 1800 ms key acknowledgement deadline. The temporary build and EEPROM are discarded. The adapter has no USB enumeration, DTR, RTS or physical power control.

On the 09_11_21_B_V3.pk2 fixture the default 150 ms deadlines permitted online status but the settings identification job timed out. With the extended deadlines the worker reported online, requested LCD frames, used CAT key commands to open the report and SYSTEM INFO, and identified build 0, EXPERT 1.3K-FA, First Series, firmware 09_11_21_B_V3. The fixture returned to the normal display. Identification took about ten wall-clock seconds. Two successful runs returned the same result. This checks the shared Rust connection code and identification flow. It does not verify the graphical dashboard, all packages, backup or restore, or real hardware series detection on an individual amplifier.
