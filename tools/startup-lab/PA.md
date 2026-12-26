# PA control and calibration across 25 builds

All findings are from offline emulation, disassembly and the cited drawings. Preserve complete unit-specific nonvolatile storage. Calibration code values are not target voltages, currents, safe limits or recommended replacements. See [Recovery and virtual settings](RECOVERY.md).

## Main result

All 25 CPU pairs reached Standby, responded to OPERATE and drove CPU1 RF1 low and high for three PTT cycles each. Taurus used virtual identity 3D. The other images started on erased virtual EEPROM. The first 40 m TX sample precedes the ADC stimulus. [Full table](pa-builds.csv) includes every application, both SPI1 store offsets, EEPROM references, levels, bias timing and CPU2 outputs. [Samples](pa-samples.csv) include full screen text. [Traces](pa-traces.jsonl) include commands, GPIO transitions and SPI2 PTT events.

| Family | Builds | First potentiometer P0 | Second potentiometer P1 | CPU2 voltage selection |
|---|---:|---|---|---|
| 1.3K | 13 | band and power dependent | three PSU levels | 00 in sampled TX |
| 1.5K standard | 7 | band and power dependent | three PSU levels | 00 |
| 1.5K Taurus | 1 | different power and temperature response | three PSU levels, additional write sites | 00 |
| 2K | 4 | band and power dependent | no writes found | MID 01, MAX 00 |

CPU1 SPI1 sends 11xx for P0 and 12xx for P1. The low byte is the code. On 21 builds both commands and all three PSU labels were found. The four 2K images have only P0 stores. Later smaller models cycled LOW, MID, MAX. Some earlier builds cycled MID, MAX, MID with these defaults. A missing level in this run does not prove absence under every hardware configuration.

### Per-build measurements

P0 and P1 values are decimal snapshots before injected RF on each of three successive transmissions. On/off are the first RF1 edge delays in simulated ticks from PTT assertion and release. Timing resolution is half a tick. Firmware defaults, board identity, ADC temperature and band all matter.

| Build | Levels | P0 | P1 | On / off |
|---|---|---|---|---|
| 17_05_11_A.pk1 | MID MAX MID | 90 155 90 | — | 6.5 / 0.5 |
| 13_08_20_A.pk1 | MID MAX MID | 78 120 78 | — | 6.5 / 0.5 |
| 13_08_20_D.pk1 | MID MAX MID | 78 120 78 | — | 6.5 / 0.5 |
| 08_06_26_A.pk1 | MID MAX MID | 78 120 78 | — | 6.5 / 0.5 |
| 14_10_15_A_15s.pk2 | MID MAX MID | 60 75 60 | 120 220 120 | 6.5 / 5.0 |
| 31_07_18_C_15s.pk2 | MID MAX MID | 109 117 109 | 175 230 175 | 6.5 / 5.0 |
| 30_09_20_D.pk2 | MID MAX MID | 86 155 86 | 175 235 175 | 2.0 / 13.5 |
| 02_12_20_C.pk2 | MID MAX MID | 86 155 86 | 175 235 175 | 2.0 / 9.5 |
| 09_03_21_A.pk2 | MID MAX MID | 86 105 86 | 175 235 175 | 2.0 / 9.5 |
| 09_11_21_B_V3.pk2 | MID MAX MID | 85 130 85 | 175 230 175 | 6.5 / 9.0 |
| 09_11_21_C_V3.pk2 | MID MAX MID | 85 130 85 | 175 230 175 | 6.5 / 9.0 |
| 21_09_22_A_V3.pk2 | LOW MID MAX | 49 85 130 | 95 175 230 | 6.5 / 5.0 |
| 19_09_23_A_V3.pk2 | LOW MID MAX | 49 85 130 | 95 175 230 | 3.5 / 5.0 |
| 26_07_24_A_V3.pk2 | LOW MID MAX | 49 85 130 | 95 175 230 | 3.5 / 5.0 |
| 22_10_24_A_V3.pk2 | LOW MID MAX | 49 85 130 | 95 175 230 | 3.5 / 5.0 |
| 15_04_26_A_V3.pk2 | LOW MID MAX | 49 85 130 | 95 175 230 | 3.5 / 5.0 |
| 08_06_26_A_V3.pk2 | LOW MID MAX | 49 85 130 | 95 175 230 | 3.5 / 5.0 |
| 29_07_19_A.pk3 | MID MAX MID | 63 132 63 | 166 230 166 | 6.5 / 5.0 |
| 13_05_21_A.pk3 | MID MAX MID | 86 105 86 | 175 235 175 | 2.0 / 24.0 |
| 01_07_21_A.pk3 | MID MAX MID | 86 105 86 | 175 235 175 | 6.0 / 24.5 |
| 28_09_21_A_V3.pk3 | MID MAX MID | 85 130 85 | 166 235 166 | 6.0 / 9.0 |
| 18_10_21_B_V3.pk3 | MID MAX MID | 85 130 85 | 166 235 166 | 6.0 / 9.0 |
| 24_01_24_A_V3.pk3 | LOW MID MAX | 49 85 130 | 95 175 230 | 3.5 / 5.0 |
| 08_06_26_A_V3.pk3 | LOW MID MAX | 49 85 130 | 95 175 230 | 3.5 / 5.0 |
| 08_06_26_A_T.pk4 | LOW MID MAX | 64 96 131 | 95 195 230 | 3.5 / 5.0 |

## Which bytes to preserve

| Region | Smaller models | 2K family |
|---|---|---|
| P0 LOW, MID, MAX base offsets | 805F, 806A, 8075 | 805F, 8069, 8073 |
| Spacing in bytes | 11 | 10 |
| P1 LOW, MID, MAX offsets | 80A3, 80A4, 80A5 | no comparable PSU triplet found |

Hex offsets are logical EEPROM addresses. The band index is added to each P0 base. Spacing alone cannot establish the active band list. Adjacent bytes have other functions. Copying the same address range between families risks changing the wrong setting.

June 1.3K CPU1 offsets relative to 9D000000 give the following evidence.

* +99BC–9A24 reads the three P0 tables into RAM starting at 0EF0, interleaved as three bytes per band. +671C references POWER_IN SETUP. The +7138 family uses power and band and applies corrections before jumping at +79A8 to +6FF4. +7038 writes P0. The [2K drawing, sheets 15 and 19](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf#page=19) labels the output ALC_LEVEL. This supports drive/ALC calibration. No RF voltage per code has been established on the smaller boards.
* +9EEC–9F80 loads the three P1 bytes with fallback values for erased fields. +6990–6A30 uses the string pointer table at +1DCA0 for PSU LOW, MID and MAX and displays the corresponding RAM byte. +70CC–7100 selects that byte using the low two bits of the current input's power field. +14514–1463C edits it and selects the corresponding EEPROM destination. P1 is a PSU command. [SPE's Taurus manual, section 7](https://www.spetlc.com/images/download/1.5K-FA_Taurus/User.Manual.EXPERT.1.5K-TAURUS.EN-rev.1.1.pdf) independently describes a PA rail selected by output level. The actual analog path and transfer function are still unknown.
* June Taurus contains additional P1 stores at +B8E0, +16DDC and +17108 sourcing LOW, selected level and MID respectively. Static store sites are separated from observed ones in the CSV. RA6 rose at MAX even in the earlier rejected-startup control. It cannot yet be assigned to stage switching.

**Independent controls.** On all four June builds a synthetic P0 table changed P0 commands. Standard V3 changed from 49/85/130 to 58/82/102. Taurus changed from 64/96/131 to 58/83/112. 2K changed from 78/120 to 92/107. P1 remained at the original levels. In separate runs changing just 80A3–80A5 to decimal 91/154/219 produced those exact P1 commands in all three smaller families with unchanged initial P0 samples. 2K remained at 78/120 with no P1 commands. [P0 experiment](pa-sequence.json) and [P1 experiment](pa-adc.json). These experiments used synthetic values and blank defaults. They do not establish a production calibration for any individual amplifier.

## Bias and amplifier configuration

The [2011 2K drawings, sheets 7 and 13](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf#page=7) show a 330 W MRF151G module with local gate-bias trimmers R8 and R12, temperature compensation, a separate ON-OFF AMP input and a 48 V feed. Six RF paths feed a combiner. This separates physical quiescent bias adjustment from digital supply selection. [SPE describes Taurus as dual LDMOS](https://www.spetlc.com/en/products.html). No trace proves that MAX adds a transistor or switches an RF module in or out. The 1.3K and standard 1.5K June command sequences matched. That cannot establish identical PA boards.

18 images contain BIAS CHECK text. In June 1.3K +14324 toggles a flag at GP−7DC5. +13AC0–13AF4 drives RF1 and updates a second state byte. +12264 selects the BIAS CHECK display. +3930–39AC includes a conditional 5000-count timeout that clears the flag and calls +10968 to deassert bias when its conditions hold. The display path can retain a current reading where the normal path zeros it (+5938). No direct potentiometer programming or persistent quiescent-current setpoint was identified in this toggle. Whether a technician adjusts a physical trim on newer boards remains open.

## PTT, routing and voltage selection

[Event traces](pa-sequence.json) log PTT requests, type 16 SPI2 frames, pot writes, GPIO, expander outputs, LEDs and LCD. The first June input 1 test started with the 40 m route already selected.

* At +0.5 ticks the peer changed expander 21 and sent 40000001. At +1 CPU1 issued the first pot command. The three smaller boards showed CPU1 expander 21 bit 7 high by +2 and RF1 low by +4. 2K asserted that expander bit by +1 and RF1 by +7. On the 2K drawings bit 7 is K_OUT. The filter selection stayed in place. No physical relay travel was measured.
* Release produced 40000000 by +0.5. RF1 went high by +5.5 and bit 7 cleared by +14.5 on the smaller builds. On 2K those delays were +1 and +2. These are end-of-step observations. The write-hook times in the matrix are half a tick earlier.
* Input 2 changed the active-low ALC mask to 01 before bias asserted. The BAND+ request left the displayed band at 40 m. This trial cannot establish a cross-band relay sequence. The peer's selected level message can lag physical output changes. Do not infer contact closure from a software command alone.
* RF0 in 2011 2K followed transmit. The later tested 2K units held it high during OPERATE RX too. Smaller models held it low in OPERATE. The 2K peer sometimes clears and reasserts a select bit within one slice. Compare stable samples and keep the raw transitions.

## ADC experiments

[Sensor sweeps](pa-sensors.json) isolate main AN5 and peer channels. [Forward power samples](pa-adc.json) use raw inputs with no closed-loop PA. Initial conditions are LOW on smaller models and MID on 2K. Samples are LCD readings, not calibrated external measurements.

| June model | CPU1 AN0 at 100 / 160 / 220 | CPU2 AN1 at 350 / 600 | CPU2 AN2 at 40 / 80 | P0 with CPU1 AN5 at 0 / 72 / 100 / 140 |
|---|---|---|---|---|
| 1.3K and standard 1.5K | 18 / 46 / 87 W | 27.6 / 47.3 V | 2.1 / 4.3 A | 49 / 49 / 52 / 53 |
| Taurus | 18 / 46 / 88 W | 27.2 / 46.6 V | 0 / 0 A | 64 / 66 / 68 / 68 |
| 2K | 26 / 67 / 128 W | 27.5 / 47.1 V | 3.2 / 6.9 A | 78 / 78 / 78 / 78 |

Temperature indicated 0, 23, 32 and 45 °C. June standard V3 +16530 evaluates min(150, floor((322 × sample + 555) / 1000)). The result feeds the P0 correction path via GP−7E14. At these settings the displayed watts approximately follow 0.0018 × AN0² on the smaller units and 0.00265 × AN0² on 2K. The current meter has memory. Some readings persisted after the input was removed. Taurus current sensing remains unresolved. These observations do not justify using the same shunt, gain curve or ADC scaling on every board. No physical bias current has been established.

## Preservation regression

Earlier Startup Lab releases dropped the EEPROM address bits encoded in the I²C device byte. June +40A0 encodes address bits 15–17 there. 0.8.0 separates eight 32 KiB banks and uses a 256 KiB logical image. The supplied tests were rerun with corrected decoding. Older reports in the package are historical observations unless explicitly retested.

In the [April to June 1.3K simulation](pa-preserve.json) we seeded unique test bytes in all eight banks, 33 P0 bytes and the three PSU codes. Immediately after June startup and OPERATE the full image was unchanged. After OFF, 121 distinct bytes differed, including adjacent 805B–805E and 80A6 onward. All watched table bytes, identity and bank markers survived. This verifies application behavior in this one synthetic case. It excludes the absent loader. Ordinary settings backups do not preserve complete calibration or boot code.

## Reproduce

Run from this directory with Menu Lab configured for all 25 local images. Each generator replaces its own output. Only verify_pa.py runs without firmware.

~~~text
python pa_matrix.py path/to/menu-lab
python pa_report.py path/to/menu-lab
python pa_calibrate.py path/to/menu-lab
python pa_sequence.py path/to/menu-lab
python pa_sensors.py path/to/menu-lab
python test_preserve.py path/to/15_04_26_A_V3.pk2 path/to/08_06_26_A_V3.pk2
python test_checkpoint.py path/to/08_06_26_A_V3.pk2
python verify_pa.py
~~~
