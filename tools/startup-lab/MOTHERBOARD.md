# Startup Lab 0.7.0 | Power, protection and board signals

[Native LCD benchmarks on four CPUs, distributed testing, ATU replay and analog trips](LCD-FLEET.md)

[RF, filter, antenna and ATU switching times](SWITCH-TIMING.md) · [Offline timeline](switch-timeline.html)

[Independent application resets and SPI2 recovery](SPI-RESET.md)

**0.8.0** — [25-build PA and calibration study](PA.md) · [Recovery prerequisites and virtual EEPROM editing](RECOVERY.md). New 256 KiB snapshots and automatic pre-install and pre-edit checkpoints. Earlier results below predate bank correction.

Use **RF & I/O** in the offline panel. Start with the June 2026 V3 application pair for the instrumented examples. The 25-build tests cover remote release, counting and I²C traffic. The analog demonstrations use 08_06_26_A_V3.pk2 only.

The [2011 Expert 2K-FA drawings](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf) are the electrical reference throughout. Sheet numbers below refer to that PDF. Sheets 18 and 26 identify two PIC32MX360F512L-80 devices. M means CPU1, P means CPU2. Cross-model wiring is a hypothesis, including on newer 2K boards. The [1K-FA diagrams](https://ok1hra.nagano.cz/Expert_Schematic_diagramsII.pdf) belong to a separate generation. No 1K firmware is included in the tests.

See [CPU1 bias versus power level](BIAS.md) for TX/RX edges, power-dependent ALC codes and RF0 polarity across three builds.

## Two independent analog trips

On sheet 15 the comparators each have a branch to the bias circuit and a conditioned, active-low processor input. This permits an analog response without waiting for an ADC conversion, an LCD warning or a change of mode.

| Detector and drawing annotation | CPU1 report | Bias branch | June V3 observation |
|---|---|---|---|
| U27, PD1/PR1, SWR > 2.5 | D4 and RC network, U23B, /SWR1_PROT on RA15 | D6 into U22C/D circuit | IN1: SWR EXCEEDING LIMITS |
| U28, PW_IN_MAX, 85 W | D1, U23A, /PW_IN_PROT on RA14 | D7 into bias circuit | IN1: INPUT OVERDRIVING |

**The drawing labels are simulation parameters.** They do not establish calibrated thresholds for the smaller models. The 1.70 and 1.80 firmware comparisons are separate from this hardware path. An alarm message alone cannot identify which path fired.

In **Power and faults**, Drive trip and SWR trip force just the digital inputs. In **Buzzer / ALC**, enable the optional 2K comparator approximation to couple the modeled RF source and load to those pins. During driven OPERATE transmission it evaluates input watts and modeled network SWR independently. A trip suppresses modeled forward power and asserts the corresponding pin. Both can assert together. The CPU output /ON_BIAS (RF1) remains separately observable. RC delays, detector tolerances, hysteresis, physical bias voltage and recovery are unmeasured. By default the model clears the request when its operating conditions cease. The optional comparator model allows independent pin delays and release holds. These are experimental settings.

* [Matched input test](drive-trip.json) starts at 5 W into 50 Ω, then steps to 86 W. Only RA14 went low. [Mismatch test](comparator.json) uses 5 W and a 175 Ω resistive load. Only RA15 went low. The model generated the trips and the application generated the displayed messages. In both traces the request cleared after 110.5 simulated ticks. This interval includes application behavior and is not a measured circuit time constant.
* [Direct fault runs](alarms.json) independently forced each input at tick 2500. By 2900 the June application had left OPERATE and TX. M AN5 at 270 gave EXCESS OVERHEATING. P RA14 (AL_3KW) high and peer AN0 or AN8 at 270 did not cause a shutdown during the 1500-tick observation. This does not exclude longer qualification or other conditions.

**ALC** on sheets 15 and 19 uses an MCP42010 via CPU1 SPI1 with /CS on RG12. June writes 0x11xx at M+7038 for P0 (ALC_LEVEL) and 0x12xx at M+7100 for P1 (shown unconnected on this drawing). The low byte is the code. U22A/B and DG201A route the signal with /ALC1 and /ALC2 on RG0 and RG1. The scope shows commands, selections and pot codes. The supply current limiter is a separate numerical approximation. No radio feedback loop or calibrated ALC voltage is implied.

![CPU1 instruments](scope.png)

## Power-up and remote release

1. With the panel paused, select **Power and faults → Wake circuit**, then **Hard cut**. Leave AC and Logic available. Enabling the circuit on a running legacy configuration can look like a remote release because the legacy fixture holds RG15 low.
2. Try Front ON, or attach and open the virtual USB port and run KTerm. For a sustained signal use either CAT REMOTE ON control. Hold one or both through at least 3600 running ticks, then release the last one. Watch remote, RG15 and PM2. Leave time for STORING DATA. A hard cut skips orderly shutdown.
3. Use Reset M or Reset P to restart an application independently. AC, Logic and PA isolate different failures. Virtual EEPROM persists across these simulated resets. No loader, physical power controller or programming interface is exercised.

On sheet 20 the FT232RL U14 drives the ISO2 LED through R77 from DTR# to RTS#. Assuming normal [active-low FT232R outputs](https://cdn.velleman.eu/downloads/29/infosheets/ft232r_datasheet.pdf#page=7), only **DTR deasserted and RTS asserted** forward-biases it. Equal levels give no LED drive. The opposite pair reverses polarity. Bridge EEPROM inversion is unknown. The [KTerm sequence](https://github.com/danweecc/SPE-dash/blob/main/docs/amp-protocol.md) starts asserted/deasserted, reverses for 1000 ticks, returns for 2000 and clears both. The separate RS232 DTR cable option models external DTR driving CAT pin 8 through an adapter as in the [1.3K manual](https://www.spetlc.com/images/download/1.3K-FA/User.Manual.EXPERT.1.3K-FA-EN-rev.3.2.Third.Series.pdf#page=82). Enable it only to simulate that wiring.

On sheet 26 D8–D10 combine DTR_USB and ON_RTX_1/2. R64 and D6 feed WAKE_UP_ALIM. Q10 and U18 present the combined indication low on P RG15 (pin 1). CPU2 sees no individual DTR or RTS identity here. T_ON via D21 and CPU1's PMD2 latched by U9 Q2 as ON_ALIM via U13/D20 provide separate paths to sustain power (16, 19).

June offsets below are hexadecimal relative to application base 0x9D000000. RAM numbers are offsets used by the lab.

* P+46C0 inverts RG15 into SPI2 type 07 bit 4. M+20C0 stores it at RAM 0x3B9. M+8444–84F8 uses state 0x448 and a 0x640 qualification count. A qualified assertion followed by release can post event 0x10A. M+189A8 checks the remote state for OFF. Holding it asserted blocked normal OFF in the fixture.
* Shutdown at M+163E8 includes checks near +14784 for values below 45 and 30. The second quantity remains unidentified. Callback +16508 follows a 1000 delay, +4FC0 clears PMD2 and +16528 waits. In [wake.csv](wake.csv), all 25 runs released RG15 at 3600 with no OFF key, reported bit 4 falling, showed shutdown and dropped the hold. The 93–134 EEPROM operations include repeated writes. Releasing remote power can change storage.
* [Power sequence](power-events.json) covers the two remote inputs and their last release. [Strict timing](strict.json) exposes a critical uncertainty. With the modeled 25-tick startup, the USB wake ends at 1000 and June CPU1 asserts hold at 1271.5. Grace defaults to 1500 ticks after reset to bridge this artificial gap. Set Grace to 0 and Apply to reproduce the cut. Actual rail hold-up and clock timing are unknown. Successful startup here cannot establish recovery from a broken application.

![Power controls](board.png)

## Supply, temperatures and fans

The user-reported presets use [RSP-2000-48](https://www.meanwell.com/Upload/PDF/RSP-2000/RSP-2000-SPEC.PDF) for 1.3K and [RSP-3000-48](https://www.meanwell.com/Upload/PDF/RSP-3000/RSP-3000-SPEC.PDF) for 2K. Nominal ratings are 48 V at 42 and 62.5 A respectively. Published setup/rise values at 230 V full load are 1500/60 and 1000/80 ms. Actual installed revisions, control wiring and startup behavior remain unverified. No module is assigned to 1.5K by inference.

Sheet 4 identifies P RF0 ON_3KW, RG0/1 SEL_VPA1/2 and RA14 AL_3KW. Follow RF0 defaults to active low for June V3. Select Active high for the two tested 2K builds. Supply ADCs enables a simplified voltage and current conversion using the divider and parallel shunts on sheets 23/34. The power estimate uses gain, 400 W simulation ceiling and available V × I × efficiency. The June [RF trial](board-rf.json) illustrates the calibration gap. Modeled 50 W and 1.89 A displayed as 227 W and 1.2 A. Do not use these readings as power predictions.

21 peers sampled AN0/1/2/8 (TMP2, VPA, IPA, TMP3 on the reference). Four 2K peers also sampled AN3/4/5. Sheets 21, 22 and 26 show shared RD0/OC1 fan PWM, four tach inputs RD8–11 via U18 and a separate CPU1 RD9/IC2 input for fan 5. Shared and Dual modes explore OC1 alone or OC1/OC3. June P+3CC0 and +3D28 use PR3=449. In a hot run commands rose from 71/4 to 431/431. FAN5 edges are synthetic at 50 Hz. Feedback permits individual stalls. PSU fan and thermal faults approximate rail loss, independently of the chassis fan controls.

## GPIO, expanders and filter isolation

[gpio.csv](gpio.csv) lists all 100 package positions per CPU, including supplies and unresolved nets. TRIS observations and whole-port read sites do not prove use of every bit. [pintrace.csv](pintrace.csv) records June activity. [Bus checks](expander-check.csv) cover seven samples per build, initial state then ANT, BAND+, L+, C+, INPUT and OPERATE. All 175 completed without VM faults. Individual key acceptance depends on state.

CPU1 used 7-bit 0x20 and 0x21 on all builds, plus 0x22 on 21 smaller-model builds. CPU2 used 0x21 on its own bus. The extra device's role remains unknown. IODIRB at CPU1 0x21 differs across June V3 (EC), June 2K (E0) and 2011 2K (00). Avoid assuming identical output masks.

Sheets 6, 12, 24, 28 and 29 suggest U1 GPA0–7 and GPB0–1 drive C0–9, GPB2–7 ANT1–6. U3 GPA0–6 drive L, GPA7 K_OUT, GPB0–1 C_IN/OUT and GPB2–4 a 74HCT238 selecting FLT1–7. ISO1–7 drive paired relays K1/2 through K13/14. ISO8 handles K_OUT. **I2C / filters** separates requested selection, optos, coil power and contacts. Try opening an opto, dropping 12V_F or freezing contacts. The 2011 FLT5 test covers open, stuck and recovery. Five ticks of relay travel are assumed. There is no measured filter loss or rejection curve.

![Bus controls](buses.png)

## Counting RF without CAT and hearing the buzzer

Enable **TMR4 + IC1** under Power and faults, then select the mode under Buzzer / ALC. Sheet 17 shows FREQ_PW_IN, NE592, R83 before the 74HC4040, Q2 pin 7, CPU1 RC3/T4CK and RD8/IC1. RD0 controls counter reset and gating. June M+2A34, +2A90–98 and +2AC0 operate the measurement, with IC1 activity at +1EB8. The model coalesces captures and assumes a 36 MHz Count clock.

See the [0.13.0 counter investigation](RF-COUNTER.md) for the three modes and clock evidence. The [historical nominal results](counter.csv) predate signed trim integration. The [new paired trials](rf-trials.csv) distinguish the schematic divider from the scaling inferred for firmware tests.

CPU1 RD3/OC4 drives Q8. June +4714/+471C/+4724 starts Timer 2 and +4784/+4790 stops it. The observed bus divider gives 36 MHz PBCLK at 72 MHz SYSCLK. PR2 around 18000 gives approximately 2 kHz. [Buzzer sample](buzzer.wav) is synthesized from [firmware timing](meter.json). Windows sound is opt-in. Save last minute as WAV exports recorded pulses.

## Reproduce offline

Run from the extracted directory after installing README dependencies. The first check needs no firmware. The others regenerate observations in place. Replace the paths with local files and the Menu Lab directory containing emulator.py and configured firmware access.

~~~text
python verify_board.py
python test_drive.py path/to/08_06_26_A_V3.pk2
python test_meter.py path/to/08_06_26_A_V3.pk2
python alarm_test.py path/to/08_06_26_A_V3.pk2
python test_power.py path/to/08_06_26_A_V3.pk2
python test_relays.py path/to/08_06_26_A_V3.pk2 path/to/menu-lab
python wake_test.py path/to/menu-lab
python counter_test.py path/to/menu-lab
python bus_test.py path/to/menu-lab
~~~
