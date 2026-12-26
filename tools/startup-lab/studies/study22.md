# SPE Expert 1.3K-FA switching and protection changes

> Archived offline study. The original workspace scripts and raw files mentioned below are only partly included here. See the [current experiments](../SWITCHING.md) and [safety guidance](../GUIDE.md).

Primary comparison of 09_11_21_C_V3.pk2 (15) and 21_09_22_A_V3.pk2 (16). June 2026 08_06_26_A_V3.pk2 (7) provides a later control. Numbers in parentheses are original manifest indices. Code offsets are from CPU1 0x9D000000. RAM offsets are low addresses with GP 0xA0008170. All timings are observations on the 0.5 ms dual-CPU simulator. No physical amplifier was connected.

## What changed in the update

The 2021 and 2022 packages have identical CPU2 application page numbers and bytes, including the 28,672-byte concatenated payload. CPU1 goes from 139,264 to 143,360 bytes in packaged pages. This is a page count, not an exact count of additional instructions. See [hashes and direct GPIO candidates](static22.json). This comparison covers application pages only. It cannot establish a bootloader change.

The same TRIS masks were observed on all fourteen ports. CPU1 TRISACLR uses 0x06F3 at +AF2C and +AFD8. RA7 was already configured as an output. The old +AF50 clears the group including bit 7. The new +B000 excludes bit 7 from the clear mask and +B008 writes 0x80 to LATA. The 2022 firmware clears/sets RA7 for switch (+2C34/+2D08), unkey (+2E64/+2EF0) and key (+2F94/+3044). On both inputs the ordinary key pulse lasted 10 ms and the release pulse 13 ms. Only bit 7 of CPU1 A differed in the observed changed-bit masks during startup, OPERATE, PTT, POWER, ANT and input selection. [Port masks](ports.csv) use M for CPU1 and P for CPU2 in the raw file. TRIS masks reflect the recorded writes applied to a reset value of FFFF, including unused positions. A matching mask cannot exclude a new peripheral function.

**RG14 was removed from a separate service path.** In 2021 the BIAS CHECK flag at 0x396 is consulted before drawing the message (+11CB4). The toggle at +13D00 calls +13488. This helper sets RG14 at +134A4 as it clears RF1, and clears RG14 at +134C8 as it sets RF1. The timeout path also clears RG14 at +3800. In 2022 the corresponding flag is 0x39B, display test +11F60, toggle +13F24 and helper +136C0. RF1 remains, but the RG14 operations disappear. The isolated replay in static22.py starts with the opposite RG14 level and stops before the display helper. The final LATA, LATF and LATG values confirm the distinction. Neither helper changes RA7. There is no evidence that RA7 took over the same physical net.

## How hardware identity affects the code

[Selector replay](selectors22.csv) executes all 256 values after the migration step for each of the three applications. This isolates the decoder, not a complete boot with every byte. At +A9AC through +A9EC, 2021 sets byte 0x3A7 only for decimal 14, 16, 22, 27, 33 and 35. This chooses between two switching paths. It is not a simple series number. At +AA98 through +AAA0, 2022 stores one to 0x3AC in the branch delay slot for every selector. The 2026 control also uses one at 0x3BC. Valid identity and OPERATE checks still apply elsewhere.

With an extended 7.14 MHz settling interval and MID selected, the 2021 application withdrew the RF1 request for 77 ms with representative selectors 13 and 23. Selector 33 gave 390.5 ms. Two additional experimental identities 14 and 22 produced Unicorn CPU exceptions during paired execution. Their isolated branch decisions are valid, their full behavior is unresolved. This is not a claim that these identities fault on hardware.

## Interband timing and RAM

The matched experiment holds PTT and steps from 7140 to 14200 kHz, after 1050 ms at the first frequency. Both displays showed MID. The new frame cadence and timing affect offsets from the RF step. Times below measure the complete sequence in this setup.

| Event in ms | November 2021, identity 33 | September 2022, identity 45 |
|---|---:|---:|
| RA7 low | absent | 91 |
| RF1 high, bias request withdrawn | 184.5 | 96 |
| First logged expander write | 196 | 101 |
| RF1 low, bias requested | 575 | 166 |
| RA7 high | absent | 171 |

Expander activity is a register transaction. A contact position, contact current or verified RF mute cannot be inferred.

| RAM purpose | 2021 | 2022 | June 2026 |
|---|---|---|---|
| Main gate | 308 | 308 | 314 |
| Switching path selector | 3A7 | 3AC | 3BC |
| Fault inhibit | 39B | 3A0 | 3B0 |
| OPERATE | 39D | 3A2 | 3B2 |
| Switch request | 39E | 3A3 | 3B3 |
| TX | 3A3 | 3A8 | 3B8 |
| Remaining count | 220 byte | 220 byte | 220 halfword |
| Phase and active bytes | 221, 222 | 221, 222 | 222, 223 |
| Deferred bias flag | 3F4 | 3FC | 411 |

The main branch requires its gate and selector and a clear fault inhibit. A request latches active and enters phase zero. The 2021 selected path removes bias immediately and loads 30 counts for request 1 or 160 otherwise. It posts event 3 after 10 counts. In 2022 the corresponding values are 60 or 160. RA7 goes low first, bias is withdrawn at elapsed 10 ticks, event 3 is posted at 20 ticks and the conditional bias restart occurs with 10 ticks remaining. At zero, RA7 rises and the request, phase and active bytes clear. Each count is one 0.5 ms simulator slice here. A separate keying sequencer can defer bias. The 2026 long request uses 500 counts and event 3 at remaining 240. Its early bias withdrawal and much later restart give a 245 ms interval.

## Protection mechanisms

The paired [protection table](guard-builds-pair.csv), [alarm sites](guard-alarms-pair.csv), [SWR paths](guard-swr-pair.csv) and [other comparisons](guard-families-pair.csv) are extracts from the prior Startup Lab protection study. Raw limits are firmware units.

| Function | 2021 | 2022 |
|---|---|---|
| Thermal MID / LOW / trip / cooldown | 88 / 89 / 90 / 85 | 75 / 76 / 77 / 72 |
| MAX carrier raw threshold | 11000 | 10500 |
| First elapsed count causing reduction | 15001 or 60001 according to selector | 3001 |
| RA15 SWR qualification / gap | 100 / 10 | 20 / 4 |
| RA14 drive qualification / gap | 100 / 10 or 200 / 50 | same |
| Calculated SWR direct trip | 2.01, 5000 / 20 | same |
| SWR warning path | 8000 / 100 | same |

At +31CC through +31EC the old RA15 path required RAM halfword P at 34A to be at least 11 and at least Q at 348 on entry. The new +3220 through +3230 checks P >= Q before continuing and clears qualification state when it fails. The explicit floor disappears. A low RA15 loads 20 at +32A0, with a gap of four at +32E4. A calculated SWR value and an analog comparator input are different tests. The observed log label set was unchanged. An old mask 0x80 event 0x1E posting site (+834C) lacks a corresponding single-bit label and was absent in the new direct posting map. That does not prove removal of a functioning protection mechanism.

### Why the 2021 RF1 interval is longer than the switch countdown

The separate 16-bit counter at 0x23C loads 600 at +2FAC/+2FB0. The paired MID trace shows it at 600 with byte 0x226 in phase 3 and flag 0x3F4 set at 275.5 ms. It reached one at 575 ms. The actual caller of bias-on (+16484) was +2FDC. The 2022 image retains a 600-count path at +3060 but the two direct writers at +16DD0 and +170EC now clear the deferred flag. +3094 additionally checks the active switch latch. Neither matched 2022 run loaded 600. Bias-on (+166B8) came from +2CB4 at 166 ms.

**A reproducible transient.** In the matched 2021 SWR case PTT and drive were removed at 1800 ms. DISPLAY was pressed at 2700. The deferred path called +16484 from +2FDC at 3060.5 with PTT zero and RF1 went low until 3069. This 8.5 ms request appeared again with the caller hook installed. In the 2022 matched case RF1 was already high at acknowledgement and stayed high. RF1 is the requested state. Other gating, the physical bias voltage and emission of RF are unknown. A screen dismissal is not evidence of safe hardware state.

## Interrupted switching

See [46 timing trials](faults.csv) and the additional qualification, selector and caller records. Times start at the 7140 to 14200 kHz step. The transition suite applies the named disturbance from 105 to 1305 ms except that PTT release persists. The aligned15 suite starts at 199 ms and the matched suite starts 8 ms after observing RF1 high. In normal cases the onset column is the unused injection schedule. A displayed warning can lag the first fault posting.

* With 420 ms of preceding 7140 kHz drive, the 2022 SWR stimulus left 93 counts at 0x220. The inhibit was set and the phase and active bytes remained one. Acknowledgement released the inhibit around 2846 ms and RA7 went high at 2892 ms. June 2026 held 231 counts and released at 2961. The 2026 raw records in transition.jsonl include 0x308 as a spare byte. Only timeout22.py samples the corrected 0x314 gate for June.
* Without pressing DISPLAY, RA7 rose at 6216 ms in September 2022 and 6386 ms in June 2026. Both returned to standby. In timeout22.jsonl the final stage inherited the name display, but the script issues no key. These were single events. A repeating fault or a latched warning can behave differently.
* With 1050 ms of prior drive in the September application, the same digital SWR input at 105 ms produced the fault flag at 126 ms but the RF1 request resumed at 166, RA7 rose at 171 and RF1 went high at 207.5. With 420 ms of prior drive the flag also appeared at 126 but the inhibit interrupted the countdown. LOW and MID both reproduced this difference. The qualifier and subsequent response are separate. This comparison does not isolate which pending task accounts for the difference.
* Sustained input overdrive and temperature input AN5=400 both produced warnings. In the 2022 short run bias was withdrawn at 235.5 and 359.5 ms respectively after ordinary guard completion. In June the overdrive event interrupted the longer guard. Loss of drive with PTT held did not prevent a bias request returning. Releasing PTT while RF was still presented suppressed restart. Disconnecting modeled SPI2 during the interval did not hold RA7 low. No persistent difference in final expander words appeared in the normal, RF loss, PTT release and link cases on the September image after release.
* CPU2 AN1 forced to 1023, CPU2 AL high and CPU1 RD9 low individually gave no warning in this window. The tests force sensor or logic inputs. They do not simulate a real power failure, all PSU fault lines or a controller brownout. No permanent lock was demonstrated.

## ALC and the two pot channels

[2K-FA sheets 15, 18 and 19](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf) give a reference circuit. The included schematic excerpts show the labeled connections. Those drawings do not establish 1.3K or 1.5K copper routing.

1. CPU1 SPI1 drives U12 MCP42010. The commands use RG12 chip select and 0x11xx for wiper 0, 0x12xx for wiper 1. CPU1 stores to SPI1BUF occur at +6E2C and +6EF4 in 2021 and +6F48 and +7010 in 2022. In the earlier three-level replay the paired LOW/MID/MAX codes were 49/95, 85/175, 130/230 on both builds for the tested context. They are band and calibration dependent.
2. The 2K drawing shows PA0 fed from +5 V through R73, PB0 to ground through R74 and PW0 to ALC_LEVEL. PA1, PB1 and PW1 have no-connect marks. For a nominal 10 kOhm pot with 256 steps the ideal unloaded PW0 voltage is 5 times (3.32 + 10 times code / 256) divided by 16.8. This gives 1.56, 1.98 and 2.50 V for those sample codes. See the [Microchip datasheet](https://ww1.microchip.com/downloads/aemDocuments/documents/OTH/ProductDocuments/DataSheets/11195c.pdf). These are ideal circuit estimates, not measured ALC output voltages.
3. U31 buffers the reference. R81/R82 attenuate it before the U22A comparison with detected RF from D11. D14 feeds U22B, whose feedback network includes C14, R31, R33 and D12. U24B/C analog switches route the resulting negative control through R32/R36 to ALC_1 or ALC_2. D13/D15 limit positive excursions. The U29/Q4/U30/U35 peak detector feeding PW_IN_PEP and the U28 overdrive comparator provide parallel monitoring and protection.
4. U13 buffers RG0 and RG1 and the separate RF1 bias request. [Paired observations](alc.csv) show RG1:RG0 = 10 on input 1, 01 on input 2 and 11 on standby. The selection persists across PTT transitions. Neither application shows RA7 simply selecting the ALC output. The smaller amplifier's second wiper destination remains unknown. Nothing here proves an RA7-to-ALC connection.

## Evidence and reproduction

Use the acquisition scripts individually with the matching Menu Lab path as the first argument inside Startup Lab 0.13.0. The firmware remains external. pins22 records GPIO, transition and aligned15 inject faults, matched22 controls power and prior drive, defer22 records the actual bias callers, timeout22 omits acknowledgement, qualify22 varies prior drive and power, series22 compares older identities, selectors22 isolates the post-migration decoder and static22 checks CPU2 equality and the bias helpers. Run summary22.py for tables with the original guard CSVs in place. Raw events MA, MF and MG are CPU1 masked latch values. MI is a bus command. Times in JSONL are relative to boot. In faults.csv each time=level is phase relative. No firmware, EEPROM dump or amplifier connection is included.
