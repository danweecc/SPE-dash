# RF and connector controls • Startup Lab 0.7.0

Version 0.7.0 adds optional [board models](MOTHERBOARD.md). The limitations on wake and RF counting below describe the default 0.6.0 controls.

Open **RF & I/O** on the main toolbar. Leave the amplifier running so the firmware can sample inputs. Pause freezes the virtual clock, including pulses. No USB device, COM port or amplifier is accessed.

## Radio and antennas

![RF bench at 7148 kHz](bench.png)

Use an April or June 2026 V3 application for RF feedback. Start in Standby after startup. In the June default fixture the initial antenna is ANT1.

1. Connect an S11 sweep or a 50 Ω termination to each antenna socket being tested. Ranges in the list are kHz. Use Clear to disconnect a socket. The same assignments are available on Feedback and last across virtual installs within this session.
2. Select radio input 1 or 2, enter whole kHz, drive watts and gain in dB. Apply commits the source. With Send CI-V checked it also sends one ICOM frequency message through the selected peer UART. Watch the CAT field for the main firmware's frequency. Allow several hundred ticks. Other CAT profiles may ignore it.
3. Select PTT on and RF on. These are independent. Firmware TX and the matching selected input must be active before the synthetic detector readings appear. The amplifier selects the antenna via its working bank, band and slot. Use its ANT key or menus to change that selection. Assigning an S11 file only changes the connected load.
4. To test carrier loss press Mute RF while keyed. To simulate a stale CAT report uncheck Send CI-V and apply another frequency. A same-input edit keeps RF enabled. Changing input disarms RF. Stop RF + PTT releases both. Release bench also restores the original ADC settings. Closing the window releases bench drive but leaves connector settings active.
5. To test thermal and fan effects set ambient, acceleration and shunt orientation on Load & heat before enabling the model. Fan feedback and stall switches remain available on Feedback. Release the bench before changing the manual model.

A missing assignment or invalid sample suppresses all four RF detector channels. This avoids extrapolation. It does not simulate an open circuit. ANT5 and ANT6 can be wired even when the firmware cannot select them.

### What the numbers mean

The selected generator frequency drives S11 interpolation and the ideal L/C network. CAT is a separate UART stimulus. There is no synthesized RF waveform, independent hardware frequency counter or calibrated input power sensor. The panel reports model values alongside actual virtual ADC inputs. It does not force band, tuning state, TX or SWR into firmware memory.

Standby passes drive through at unity. OPERATE multiplies it by 10^(gain dB / 10). Gain defaults to zero dB and is independent of the LOW/MID/MAX selection. Output is limited to 400 W to stay within the illustrative detector range. The ideal reflected watts are forward watts times the squared reflection magnitude at the tuner input. The legacy model uses the same forward amplitude at both detectors. Absolute power and mismatched network loss are uncalibrated. See [MODELS.md](MODELS.md).

The June test with TR0003.S1P at 7148 kHz, 5 W in Standby gave AN0–3 of 112, 38, 112, 34. With CAT unchanged and RF moved to 7090 kHz at 25 W the result was 250, 65, 250, 59. A 50 Ω load gave 250, 0, 250, 0. The second input also reached the expected 25 W reading.

## USB and port pins

![Virtual USB and port pins](ports.png)

* **USB attached** and **USB open** both default on. Either off blocks new host commands to main UART2 and disconnects the virtual TCP client on its next poll. Queued UART bytes can complete. The TX counter is cumulative guest output. Try Request LCD in Standby, allow 300 ticks, then disconnect and repeat. A normal reply adds 371 bytes.
* **DTR and RTS** are logical assertions. USB must be attached and open. A held level resumes on reconnect. **KTerm lines** replays the [SPE-dash sequence](https://github.com/danweecc/SPE-dash/blob/main/docs/amp-protocol.md) in modeled ticks. DTR on / RTS off immediately changes to DTR off / RTS on. At 1000 ticks this reverses and at 3000 both release. The first two transitions share a timestamp. Manual USB or handshake changes cancel the sequence.
* **REMOTE ON** and **Aux 1–3** operate independently of USB. Toggle latches a line. Pulse inverts its current request for the chosen duration and restores it. Reset lines removes all test wiring and restores default USB settings. CPU restart or installation also resets the lines.
* **Test pin** optionally routes each signal to a virtual PORT input. M means main and P means peer. High means asserted drives one. Low inverts it. Unwired releases the override. The monitor shows effective PORT values as hexadecimal words. P RF12 and P RD14 are reserved for PTT and M RB10–14 for the keypad. Options describe the model's A–G register space. Physical pin availability, direction and wiring are unverified.
* For a reproducible demonstration assign REMOTE ON to P RG15, High, and pulse for 500 ticks. The June peer firmware changes SPI type 07 from 0x1C000010 to 0x1C000000 during the pulse with default capture inputs. This is a test connection only. It provides no evidence that RG15 is wired to REMOTE ON.

The emulator starts with running applications. The USB model covers serial data and logical controls. USB enumeration, electrical polarity, physical DTR and REMOTE ON wiring and the board power latch are unknown. Nothing automatically powers the CPUs on or off when a line changes.

## Repeat the checks

Use your own local files. The RF regression expects the original TR0003.S1P measurements. The port test needs only the June package.

~~~powershell
python test_bench.py 08_06_26_A_V3.pk2 TR0003.S1P
python test_ports.py 08_06_26_A_V3.pk2
~~~
