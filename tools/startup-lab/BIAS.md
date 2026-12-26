# CPU1 bias versus power level

**0.8.0** — [25-build PA and calibration study](PA.md) · [Recovery prerequisites and virtual EEPROM editing](RECOVERY.md). New 256 KiB snapshots and automatic pre-install and pre-edit checkpoints. Earlier results below predate bank correction.

In the [2K reference schematic](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf) sheets 15 and 18, CPU1 RF1 (pin 88) is an active-low bias command. The analog protection circuit can intervene separately. A low latch indicates a request. It cannot establish the actual gate voltage or quiescent drain current.

## PTT to bias

Sheets 3, 21 and 26 show PTT_1/2 and CAT1/2 pin 11 (/RELAY_1 and /RELAY_2). The latter pass through U18 to CPU2 RF12 and RD14, package pins 40 and 47. CAT pin 8 is remote wake, pin 5 is ALC. In the panel select Released, Input 1, Input 2 or Both. Both is a keying conflict test with the single-source RF model muted. PTT and RF are independent.

In the [June V3 PTT trace](ptt-bias.csv), asserting both from idle caused CPU2 to send 0x40000001 at tick 2500.5. CPU1 enabled bias and selected ALC1. Releasing only PTT1 at 2730 gave 0x40000000 at 2730.5 followed by 0x40000002 at 2736.5. ALC2 was then selected. Asserting PTT2 alongside an already active PTT1 caused no new type 16 frame. Final release raised RF1 again. This establishes input 1 priority for these sequences. The snapshots cannot resolve bias during the short handover. See [SPI2 dispatch](SPI2.md) and run python test_ptt.py with the June V3 file path to repeat.

## Matched load, input 1, 40 m

[June V3 samples](bias.csv) and [every RF1 transition](bias-edges.csv) from test_bias.py, using a 5 W source at 7148 kHz and a virtual 50 Ω load. POWER was pressed between transmissions. Pot values are decimal command bytes.

| Setting | RF1 RX → TX → RX | P0 | P1 | CPU2 RG1:RG0 |
|---|---|---:|---:|---|
| LOW | 1 → 0 → 1 | 49 | 95 | 00 |
| MID | 1 → 0 → 1 | 86 | 175 | 00 |
| MAX | 1 → 0 → 1 | 133 | 230 | 00 |

M+0xB074 set RF1 high during initialization. Every PTT assertion was followed 3.5 simulated ticks later by a falling edge at M+0x16A4C. Each release was followed 5 ticks later by a rising edge at M+0x1099C. There were no additional RF1 edges during the power changes. In OPERATE, /ALC1 was low and /ALC2 high throughout. The log records digital output latch writes only.

## PTT only, no RF plant

For a like-for-like comparison the following trials omit RF feedback. P0 connects to ALC_LEVEL on the 2011 design. P1's connection on V3 is unknown. A blank means no command observed.

| Application | Sequence | P0 | P1 | CPU2 RG1:RG0 | RF1 assert / release PCs |
|---|---|---|---|---|---|
| [June standard 1.5K](08_06_26_A_V3.pk3-bias.csv) | LOW MID MAX | 49 85 130 | 95 175 230 | 00 00 00 | [+16A4C / +1099C](08_06_26_A_V3.pk3-bias-edges.csv) |
| [June Taurus 3D](08_06_26_A_T.pk4-id3d-bias.csv) and [3E](08_06_26_A_T.pk4-id3e-bias.csv) | LOW MID MAX | 64 96 131 | 95 195 230 | 00 00 00 | [+16820 / +10708](08_06_26_A_T.pk4-id3d-bias-edges.csv) |
| [2011 2K](17_05_11_A.pk1-bias.csv) | MID MAX MID | 90 155 90 | | 01 00 01 | [+D228 / +D254](17_05_11_A.pk1-bias-edges.csv) |
| [June 2K](08_06_26_A.pk1-bias.csv) | MID MAX MID | 78 120 78 | | 01 00 01 | [+121FC / +12228](08_06_26_A.pk1-bias-edges.csv) |
| [June 1.3K V3](08_06_26_A_V3.pk2-bias.csv) | LOW MID MAX | 49 85 130 | 95 175 230 | 00 00 00 | [+16A4C / +1099C](08_06_26_A_V3.pk2-bias-edges.csv) |

The 1.3K and standard 1.5K matched across every sampled GPIO latch, RF1 edge and potentiometer command snapshot. This is compatible with shared control logic. The [Taurus latch samples](08_06_26_A_T.pk4-id3d-latches.csv) show an additional CPU1 RA6 bit high at MAX in this sequence. The same change appears with the rejected identity. There is insufficient evidence to assign it to an amplifier stage.

**Taurus negative control.** At M+0xA9A8 the application reads virtual EEPROM 0x009C and tests for 0x3D or 0x3E. Both gave Standby. With erased 0xFF, [Wrong Firmware](taurus-screens.json) remained visible even as the displayed power changed. In that run RF1 remained high, /ALC1 and /ALC2 remained high and neither pot received a command. Phase labels describe requested stimuli. They do not prove successful operation. The unqualified pk4 CSV files use erased EEPROM. This also limits the interpretation of the other matrices using blank EEPROM. All identities are simulated and apply only to these experiments.

The two 2K applications cycled back to MID. LOW was not exercised on them. Both changed the reference SEL_VPA lines. Their CPU2 RF0 was high on TX and low in standby. On the 2011 build RF0 returned low in RX, while the June 2K kept RF0 high in OPERATE RX. June V3 showed RF0 low in OPERATE and high in standby. Use **Follow RF0** with **Active high** for the 2K trials, unchecked polarity for June V3. The default leaves rail control independent. Rail dynamics and voltage selection are uncalibrated.

In all five builds with accepted startup RF1 acted as a transmit enable. The tests found no evidence of a power-dependent RF1 level or PWM. Power-dependent analog bias through another path remains possible. Do not transplant the 2011 P1 wiring assumption or the observed pot codes into a calibration table for other models.

Run from the lab directory using local firmware and a configured Menu Lab.

~~~text
python test_bias.py path/to/08_06_26_A_V3.pk2
python bias_compare.py path/to/menu-lab 08_06_26_A_V3.pk2
python bias_compare.py path/to/menu-lab 08_06_26_A.pk1
python bias_compare.py path/to/menu-lab 08_06_26_A_V3.pk3
python bias_compare.py path/to/menu-lab 08_06_26_A_T.pk4 0x3d
python bias_compare.py path/to/menu-lab 08_06_26_A_T.pk4 0x3e
python bias_compare.py path/to/menu-lab 08_06_26_A_T.pk4 0xff
python bias_compare.py path/to/menu-lab 17_05_11_A.pk1
~~~
