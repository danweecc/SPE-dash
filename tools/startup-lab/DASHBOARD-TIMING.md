# Dashboard timing with Startup Lab

Use [dashboard_matrix.py](dashboard_matrix.py) with an extracted 13_08_20_A.pk1 file and a local spe-server build. This is a test of one virtual amplifier with the real web interface running in headless Chromium, not a physical display refresh benchmark. It launches a temporary server on 127.0.0.1 with an isolated config and LAB selected. The test replaces the port listing with LAB only. The actual status, LCD traffic, server and LAB2 transport run normally. Keep the machine's real amplifier disconnected and the lab port 17332 free.

## Results

All factors are simulated seconds per wall second. The [single amplifier](lcd-single.csv) and [worker](lcd-scaling.csv) workloads are from the [0.17.0 study](LCD-FLEET.md). Those include startup and scripted controls. [Dashboard samples](dashboard-results.csv) measure connected Standby after startup. Compare machines within a column. These workloads cannot isolate the exact overhead of connecting the dashboard.

| Processor | Single serial / dual | Live serial / dual | Best measured batch (workers) |
|---|---:|---:|---:|
| Apple M2 Pro | 5.74 / 6.66 | 4.34 / 5.36 | 43.38 (12) |
| Ryzen 7 9700X | 5.38 / 5.42 | 3.21 / 2.84 | 37.89 (14) |
| Ryzen AI 9 HX 470 | 4.41 / 3.12 | 2.67 / 2.40 | 39.83 (18) |
| Ryzen 9 5950X | 3.24 / 3.43 | Pending | 44.77 (24) |

The matched live test uses spe-server 0.5.16 built in debug mode with its embedded dashboard, a 1440 by 960 browser viewport and six 6-second simulated intervals in serial, dual, dual, serial, serial, dual order. Each interval requires ONLINE, active UART and SPI and no page errors. Each recorded 12,000 SPI transfers. The factor uses the median wall duration per mode. The browser remains connected between intervals. The browser builds and host load can vary. The 5950X simulator-only run reused an existing native library after a compiler error. The corresponding sources and state digests matched.

## Reproduction

From a checkout with the matching server and core, build the optional native helper and debug server. Install Playwright into a test environment. Use an installed Chromium browser with --browser or install the Playwright Chromium build. No public listener or existing dashboard configuration is needed.

~~~sh
cargo build --locked --manifest-path server/Cargo.toml
cd tools/startup-lab
python fast_blocks.py
python -m pip install playwright
python -m playwright install chromium
python dashboard_matrix.py library/13_08_20_A.pk1 ../../server/target/debug/spe-server --screenshot test.png
~~~

On Windows append .exe to the server path. The final disconnect is expected when the test closes the virtual bridge. End-to-end RF and tuning workloads can have very different speeds. See [active RF measurements](RF-PERFORMANCE.md) for that separate experiment.
