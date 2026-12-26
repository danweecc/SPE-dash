# RF counter and clock audit

[RF, filter, antenna and ATU switching times](SWITCH-TIMING.md) · [Offline timeline](switch-timeline.html)

Startup Lab 0.13.0 · 25 application pairs · no amplifier, CAT stimulus or physical RF

[Clock sites by build](rf-clocks.csv) · [Paired execution](rf-trials.csv) · [Signed timer tests](rf-trim.csv) · [Earlier nominal trials](counter.csv)

## Result

The firmware expects the equivalent of **one TMR4 increment per eight RF cycles** under the 72 MHz CPU clock model. The 2011 drawing gives one per four. The factor of two is real in the comparison. No second divide-by-two stage was identified in the applications or drawing. The emulator now supports both interpretations and labels the inferred one. This resolves the functional simulation issue while leaving the physical difference open.

The distinction matters if the goal is to reproduce a board fault. Use the drawing mode to reproduce the mismatch. Use effective mode to test firmware behavior at the intended RF frequency. Direct mode is useful for removing counter timing and phase from a test.

## What the available drawing establishes

The electrical reference is the [2011 2K-FA schematic](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf). Page numbers count PDF pages. No equally detailed board drawing was verified for the 1.3K, 1.5K, Taurus or later 2K revisions. Reusing the electrical layout for those boards is an assumption. The two standard June 2026 V3 packages have matching application bytes and count separately.

* Page 31 takes the input transformer sample to FREQ_PW_IN. Pages 14 and 15 show the CPU1 board connections and detector branch.
* Page 17, SCE-PE00083 M1 sheet 4, routes FREQ_PW_IN through U16 NE592 and C23. Zero-ohm R83 bridges the optional inverter U37D marked “non montare”. R83 is **before** U17. This path shows no flip-flop before the 4040. The single-ended amplifier and the optional inversion do not imply a frequency divider.
* U17 pin 10 clocks on falling edges. Pin 11 resets high. The wire to FREQ leaves **pin 7**. This is Q2 by the drawing's numbering and Q1 by [Nexperia's zero-based numbering](https://assets.nexperia.com/documents/data-sheet/74HC_HCT4040.pdf#page=4). Both mean the second stage, divide by four. The third stage at pin 6 would divide by eight and is drawn unconnected. The effective model makes no claim about a PCB trace at pin 6.
* Page 18, sheet 5, takes FREQ to U1 RC3/T4CK pin 8 and RD8/IC1 pin 68. RD0 pin 72 controls /GATE at U17. A low RD0 releases reset. A high RD0 holds the external stages cleared. CPU1 and CPU2 are marked PIC32MX360F512L-80 with separate 8 MHz 30 ppm crystal references on pages 18 and 26. The 32.768 kHz crystal on page 18 belongs to the DS1302.

## Clock audit

The application packages carry program pages, without the boot-flash configuration words needed to read the initial oscillator and exact PLL divisors. The simulator starts at application offset +1000. Clock rates below are inferred from firmware timing, not measured on an amplifier. One possible 72 MHz setup is 8 MHz divided by two, multiplied by 18 and divided by one. The packages do not identify this combination uniquely.

The static CSV lists candidate OSCCON sites in both applications. The trace CSV records the executed writes as application offset / SFR offset = value, all hexadecimal. In each of the 50 processors the observed startup writes repeated the following pair three times.

| Operation | Mask | Effect |
|---|---|---|
| OSCCONSET, BF80F008 | 00180000 | Set both PBDIV bits |
| OSCCONCLR, BF80F004 | 00100000 | Leave PBDIV = 01 |

The resulting [peripheral clock divider](https://ww1.microchip.com/downloads/en/DeviceDoc/PIC32MX_FRM_Sect06_OSC_61112C.pdf#page=6) is two. For June V3 the first CPU1 pair is at +AB94/+AB98 and CPU2 at +3E84/+3E88. Code at CPU1 +1A620 and CPU2 +5830 can request a source switch. It did not run in these trials. June 2K also contains a separate switch request with NOSC=011 at +150C4. A code reference alone does not establish the running source.

Two independent checks support the nominal rates.

1. All CPU1 images contain UART divisors 1874, 936, 467, 233. The first corresponds to 1,200 baud at 36 MHz PBCLK. Each live fixture had U1MODE=8000 and U1BRG=233, giving 9,615.38 baud at the nominal 9,600 setting using the [16× UART formula](https://ww1.microchip.com/downloads/en/DeviceDoc/61107B.pdf#page=22). PBCLK times two gives 72 MHz SYSCLK. This also corrects the earlier buzzer assumption. The June Timer 2 sample now produces about 2 kHz.
2. [CP0 Count](https://ww1.microchip.com/downloads/en/DeviceDoc/61113C.pdf#page=5) advances once per two SYSCLK cycles, independently of PBDIV. CPU2 adds 18,000 to Compare. CPU1 adds 18,000 plus signed timer trim. Both give a nominal 0.5 ms interrupt interval at 36 MHz Count. Applying PBDIV to CP0 a second time would be incorrect.

Making the nominal 4 ms gate last 2 ms through clock speed alone would require a 144 MHz CPU. That exceeds the [80 MHz device rating](https://ww1.microchip.com/downloads/en/DeviceDoc/PIC32MX_Datasheet_v4_61143D.pdf#page=13) and would also double the inferred UART baud rate.

## How a count becomes an operating frequency

June V3 CPU1 writes 800A to T4CON at +B168. This selects a [32-bit Timer 4/5 pair with external clock and 1:1 prescaler](https://ww1.microchip.com/downloads/en/DeviceDoc/61105E.pdf#page=10). PBDIV affects external-clock synchronization limits. It does not divide the number of accepted external pulses by two. IC1 refreshes an activity countdown at +1EB8. It does not perform the TMR4 arithmetic.

CPU1 reads signed trim at +29C0 and updates Compare via +1C4F0. At +2A34 it writes PORTD bit 0 from the table at +1C684 while preserving other latch bits. With valid signal and state gates, +2A90 reads TMR4, +2A94 shifts left once, +2A98 stores kHz and +2AC0 clears the timer. All offsets are relative to 9D000000 in the indicated application.

| Builds | RD0 low / high intervals | Open / reset at trim 0 | Repeat period | Stored kHz per count |
|---|---|---|---|---|
| 19 | 8 / 1 | 4 / 0.5 ms | 4.5 ms | 2 |
| 6 | 16 / 2 | 8 / 1 ms | 9 ms | 1 |

The longer gate occurs on 09_11_21_B_V3.pk2, 09_11_21_C_V3.pk2, 13_05_21_A.pk3, 01_07_21_A.pk3, 28_09_21_A_V3.pk3 and 18_10_21_B_V3.pk3. Use the table and instruction in the actual image to select behavior.

For a steady input in kHz, the ideal count is input × open milliseconds / divisor, before integer edge quantization. The firmware multiplies the count by either two or one. In both rows the product of open milliseconds and multiplier is eight. The drawn divisor of four therefore yields twice the input. The physical RF step for the drawing would be 1 or 0.5 kHz. The stored numeric step is 2 or 1 kHz. These are separate quantities.

### Timer calibration and validation

All 1,025 isolated CPU1 trim replays gave 17,980–18,020 Compare counts. The full range changes gate time by ±0.1111%. The two paired extreme tests used 80DF=00 so initialization would preserve the injected 80D9. With erased memory the June loader can replace 80D9 with 01. The 2011 test retained −1. A small difference from the ideal count is expected.

The emulator places the RD0 transition at the scheduled CP0 Compare within the CPU slice. It carries unused time forward, preserves RF phase through reset and splits a slice that could contain two Compare events. IC1 edges are coalesced. Processor latency, analog threshold crossings and PCB noise remain approximations.

The paired trials use CPU1 ADC stimulus and virtual PTT with both applications running. Each case runs for 100 simulated ms after the input change. The result is the firmware frequency variable, independent of LCD redraw or band-switch delay. The count column captures the last TMR4 read for driven cases. The last_closed column reports the model's last completed window, which can lag the read by one slice. The muted case uses zero for the count column and checks the actual result variable.

| Mode | Input kHz | Firmware kHz over 25 builds |
|---|---:|---:|
| Effective /8 | 7,148 | 7,148 |
| Pin 7 /4 | 7,148 | 14,296–14,298 |
| Effective /8 | 14,200 | 14,200–14,202 |
| Direct by firmware | 7,148 | 7,148 |
| Effective, signal removed | 0 | 0 |

These are functional checks against the chosen input scaling. They cannot identify which stage on a production board accounts for the missing factor. A production schematic or already-recorded simultaneous traces of known RF, U17 clock, FREQ and RD0 would distinguish input division from gate duration. No live testing is required to use this package.

## Using the emulator

In RF & I/O enable the RF source and **TMR4 + IC1** under Power and faults. Choose a model under Buzzer / ALC. The RF counter remains off by default. When enabled, **Effective /8 (inferred)** is selected for firmware tests. **Pin 7 /4 (drawing)** reproduces the schematic. **Direct by firmware** bypasses gate timing and injects the nearest count using the detected build multiplier. The old direct fixture always divided by two and underreported the six long-gate images. Allow multiple windows after changing modes.

Run these commands in a working copy. The first checks the bundled evidence without firmware. The others regenerate the CSV files using the configured Menu Lab path and the separately supplied firmware.

~~~text
python verify_rf.py
python rf_clocks.py MENU_LAB
python rf_trials.py MENU_LAB
python rf_trim.py MENU_LAB
python verify_rf.py
~~~
