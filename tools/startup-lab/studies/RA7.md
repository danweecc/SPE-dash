# CPU1 RA7 and switching in the SPE Expert amplifiers

> Archived offline study. The original workspace scripts and raw files mentioned below are only partly included here. See the [current experiments](../SWITCHING.md) and [safety guidance](../GUIDE.md).

## Electrical evidence

The [18 February 2011 2K-FA drawings](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf) name PIC32MX360F512L-80 on both processors. CPU1 SCE-PE000083 M1 sheet 5/7 (PDF p. 18) and CPU2 SCE-PE000084 M1 sheet 6/6 (p. 26) both terminate pin 92 TRD3_RA7 with an explicit no-connect X. On CPU1 the three adjacent assigned outputs are pin 90 RG0 /ALC1, pin 89 RG1 /ALC2 and pin 88 RF1 /BIAS. See also pp. 19 and 15 for downstream logic. These labels are a reference for interpreting smaller units, where the wiring remains unverified.

The [2K CPU1 photograph](https://speexpertamps.groups.io/g/main/photo/275356/3435615) and [lead detail](https://speexpertamps.groups.io/g/main/photo/275356/3435545) show a directly mounted package with traces running onto the main board. Residue obscures some pads. Pin 92 is ninth counting from 100 inclusively. There is no transferable carrier header map here. The [1.3K exhibit](https://fccid.io/2ADK5GC324809/Internal-Photos/Bottom-Wiew-Photos-of-all-Circuit-Boards-2466881) and [1.5K exhibit](https://fccid.io/2ADK5GC324810/Internal-Photos/internal-photos-3431021) reuse the same photos. The square hole patterns alone cannot establish a removable carrier or a pinout.

## Input attenuator hypothesis

[Group message 14097](https://speexpertamps.groups.io/g/main/message/14097) describes a late Series 2 unit. Message 14103 quotes that report. The exact-part search found these two hits. The reported wiring leaves the origin of the LED drive unknown. [Panasonic](https://na.industrial.panasonic.com/products/relays-contactors/lineup/semiconductor-relays/series/12439/model/12462) specifies a normally open 1 Form A device, with typical turn-on/off times of 0.5/0.05 ms. The owner's changeover-switch interpretation is unreliable. Neither the drive polarity nor the effect on RF can be inferred from the package alone. The report predates the first observed RA7 implementation. The timing is compatible with many switching devices.

Screened 987 emailed attachment filenames, with visual checks of selected candidates including [Series 3 bias detail](https://speexpertamps.groups.io/g/main/message/17304) and [PA board](https://speexpertamps.groups.io/g/main/photo/0/17895.14855.0). No verified connection. Generic filenames may conceal other relevant pictures. No independent attenuator state was recorded.

## Existing emulator traces

Run compare.py here with SPE-RA7-inhibition-study-v1.0.zip in the parent directory. The CSV contains 25 builds x 17 stages, 0.5 ms scheduler. Entries give elapsed ms from the stage start and the new latch level or SPI word. Blank event cells mean no observed transition. The two-bit RG1:RG0 value 2 means high:low. The key and normal stages held that value throughout all 25 runs. Nine show RA7 pulses in both. The four 2K runs have no observed pulses.

During normal (7140 to 14200 kHz with PTT held), relative to RA7 falling, the RF1 bias request resumed at +75 ms in September 2022, +80 ms in the 2023-24 group, +245 ms in 2026. RA7 rose at +80, +250, +250 ms respectively, except Taurus at +245. The 170 ms gap in 2023-24 is strong evidence of separate firmware control. In June 2026 standard V3 the pot writes at +109 and +157 to +157.5 ms sit inside the guard. The 2022 repeat pair occurs after it. SPI data does not measure analog ALC. The previous fault runs in inhibit-trip.jsonl cover four builds only.

Preserve RA7 as an independent timed output. A separate clamp, switch, external control or unused pin remains possible. No proof of PA inhibition, physical RF suppression or safe hot switching. No hardware accessed.
