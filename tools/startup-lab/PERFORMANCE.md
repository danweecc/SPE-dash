# Dual-PIC32 execution speed

The measurements below are the v0.16.0 baseline. For the newer C peripheral callbacks, replay and integrated workload see [Real-time execution](REALTIME.md). Use SPE_FAST=hybrid in the development checkout to select the earlier combination of native block tracking and mapped registers.

Startup Lab has an optional native accelerator for the paired SPE applications. It keeps both processors on the same scheduling loop. The ordinary Python backend remains the default and the reference for comparisons. This experiment does not alter packages, connect to hardware or require firmware redistribution.

## Run it

Use the source checkout with the pinned requirements, a 64-bit little-endian Python environment and a trusted local GCC compiler. Tests here used Windows, Ryzen 7 9700X, Python 3.12, Unicorn 2.1.4 and GCC 16.2.0. Start in tools/startup-lab.

~~~powershell
python -m pip install -r requirements.txt
python fast_blocks.py
python test_fast_blocks.py
python serve_lab.py "D:/downloads/09_11_21_B_V3.pk2" --native --cat-none --timing
~~~

The compiler builds [block_hook.c](block_hook.c) locally under .native. Rebuild after changing the C file. Only load a helper built from trusted source. The binding uses private Unicorn handles and explicitly requires version 2.1.4. The local binary is excluded from version control. Override the compiler executable with CC if necessary.

Omit --cat-none for other packages. Follow the [LAB2 dashboard guide](DASH-CHECK.md) in a second terminal. The timing display reports host seconds per guest second, so **lower is faster**. This is the reciprocal of the real-time factor used below. Power control and serial deadlines still follow the LAB2 clock.

For the interactive panel set the backend in the current terminal before launching. The **Fast** menu choice in the panel only removes pacing. It does not select the native engine.

~~~powershell
$env:SPE_FAST = "native"
python panel.py "D:/downloads/09_11_21_B_V3.pk2"
$env:SPE_FAST = "python"
~~~

The native path applies to Chip and Device in the paired SPE emulator. The independent C guest runner uses its own execution loop.

## Where the time goes

In 450 simulated milliseconds of standby on 09_11_21_B_V3, the reference run made 10,466,139 Python calls. Both CPUs together entered the Python basic-block hook 1,805,292 times. The 5,400 Unicorn execution calls include foreground and interrupt work. There were 163,513 peripheral accesses. Avoid adding the inclusive times of the nested Unicorn callbacks together. Profiling itself also slows the emulator, so throughput below was measured separately.

1. **Block tracking.** The compiled hook updates a bitmap and records newly observed block addresses. Python merges those addresses at each execution return. The callback keeps the same instruction budget, foreground wait-loop limit, ISR behaviour and one-word delay-slot continuation at a page boundary. No polling loop is removed.
2. **Register access.** [MappedCPU](fast_blocks.py) maps the same 1 MiB peripheral region into Unicorn and a host memory view. Host-side aligned word accesses avoid allocating and copying a buffer on every read. Guest accesses still invoke the peripheral hooks. Other accesses use the original methods.
3. **Peripheral dispatch.** In a 100 ms standby sample, CPU2 alone read I2C control and status 14,800 times. [Device.io](lab.py) handles these and selected ADC and interrupt-register accesses directly in mapped mode. The original side effects and diagnostic record ordering are retained. Remaining accesses follow the existing handlers.

The default half-millisecond slice, conditional quarter-millisecond split, timer counts, interrupt priority and SPI delivery order are unchanged. Running unrestricted may get ahead of wall time. Neither the benchmark nor the helper guarantees a real-time deadline.

## Measured throughput

The first unprofiled comparison used the same five simulated seconds, including boot, standby, STATUS, LCD, both band keys, ANT, a link interruption and recovery. The clock covers Rig.advance only. It excludes initial package loading, disassembly, compilation, snapshot hashing and rendering. Each number is an observed run on one computer.

| Implementation stage | Host seconds for 5 simulated seconds | Factor vs real time |
|---|---:|---:|
| Reference Python | 18.111 | 0.28× |
| Compiled block tracker alone | 7.750 | 0.65× |
| Tracker and mapped memory before dispatch optimisation | 5.134 | 0.97× |
| Complete native path | 4.237 | 1.18× |

The intermediate timings describe development stages. To isolate individual effects in the current checkout, SPE_FAST accepts python, blocks, mapped and native. The mapped mode includes the direct peripheral handlers and uses Python block tracking.

[Three native repeats and phase timings](speed-results.csv) gave totals of 4.237, 4.254 and 4.252 host seconds. The median was 4.252 seconds, about **4.26 times the throughput** of the reference run. Standby alone went from 4.398 to a median of 0.866 host seconds per simulated second. The final profile recorded 1,433,856 calls with the same 5,400 Unicorn runs and 163,513 peripheral accesses. The remaining major costs are entering Unicorn, memory callbacks, and peripheral dispatch.

### Graphical dashboard under load

The headless native simulator and a local SPE-dash web dashboard used the same 2021 package with LAB2. The virtual board started off. POWER ON reached ONLINE in 1.5 host seconds. BAND + and BAND - changed 40 m to 30 m and back. Both continued to lack a command ACK, so the test checked the displayed band. Identification took 2.2 seconds and a full readAll completed in **72.7 seconds** with SAVE BACKUP enabled. This test did not write a restore.

The final 63 one-second simulated windows during the read took about 72.4 host seconds, or **0.87× real time**. This includes firmware activity during sustained menu navigation and serial traffic. The historical 286.7-second settings read used a different transport timing policy. Use the controlled phase benchmark above to isolate the emulator speedup. No timing here measures a physical amplifier. Panel redraw, extra probes, tracing, RF models and competing processes can reduce throughput further.

## Accuracy checks

[All 28 package pairs](speed-matrix.csv) matched at six checkpoints each with the same [RX fixture](rx28.py) on both backends. The comparisons follow startup, STATUS, LCD, ANT, PTT assertion and PTT release. A match establishes equivalent observed state, including when a fixture ignores a command. It does not establish that each command is supported by every firmware.

[Snapshot comparisons](speed_check.py) cover the timestamped SPI trace and loss count, CPU registers and CP0 model, interrupts, last block, budget and coverage, RAM, peripheral memory, GPIO state, ADC sample counts, watchdog activity, recent I/O, display and LEDs, EEPROM contents and transaction history, and UART queues. The 2021 benchmark also matched at all nine phase boundaries, including both band changes and the SPI interruption.

On 08_06_26_A_V3 the [counter and protection test](test_meter.py) produced byte-identical meter.json, comparator.json and buzzer.wav with both backends. This exercised the RF divider, PTT, ADC feedback and SWR alarm. The native [checkpoint test](test_checkpoint.py) also passed the eight-bank EEPROM checks. These tests establish agreement with the reference model at sampled points. They do not independently validate the hardware model, every intermediate instruction or every load and fault combination.

## Reproduce the comparison

~~~powershell
$fw = "D:/downloads/09_11_21_B_V3.pk2"
$reference = Join-Path $env:TEMP "spe-startup-reference.json"
$env:SPE_FAST = "python"
python speed_check.py $fw --save $reference
python speed_check.py $fw --profile
$env:SPE_FAST = "native"
python speed_check.py $fw --compare $reference
python speed_check.py $fw --profile
$env:SPE_FAST = "python"
~~~

For the complete matrix, run **python speed_matrix.py** with the same four arguments as rx28.py. Supply the Menu Lab directory holding the first 25 packages, then paths to 08_06_26_A_T.pk5, 16_03_16_A_3s.pk1 and 11_10_17_C_3s.pk1. It runs four workers. Avoid simultaneous throughput measurements during this check.

If a new firmware diverges, retain the reference backend and compare the blocks and mapped modes separately. In particular, future changes to the reference register handlers must also be reflected in the mapped paths. Keep the delay-slot and register tests in the regression suite.
