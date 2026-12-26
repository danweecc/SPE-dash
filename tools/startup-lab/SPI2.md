# SPI2 between the two PIC32 applications

[REMOTE ON during SPI2 loss and recovery across 25 builds](SPI-LOSS.md)

Scope is the June 2026 V3 PK2 file identified in the README. Evidence combines the compiled receive and transmit routines with eight offline experiments. Offsets are hex relative to 0x9D000000 on the stated processor. M is the LCD and host processor. P is the smaller image, the CAT and SPI clock processor. This is an application protocol study. The cold boot path, exact chip variants and connector labels are unverified.

## Framing and scheduling

Each modeled exchange transfers one 32-bit word in each direction. Parse a numeric word with `type = word >> 26` and `payload = word & 0x03ffffff`. All types and words below are hexadecimal. CSV type columns are decimal. Displayed hex is the register value. Do not infer physical byte order or signal timing from the CSV. Zero fills unused slots. There is no extra framing or checksum visible in the normal single-word handlers. No request/response pairing is assumed.

P supplies the clocks. Timer code at P+275C checks the priority queue (+19CC), then the ordinary queue (+1928), then calls +5EFC. M processes the received word at +1F58, reinitializes SPI2, checks its own queues at +22A4 and preloads the next response via +1C1FC. Thus a value received at M cannot cause a reply in that same transfer. The store PCs observed were M+1C220 and P+5F20. P receive starts at +1F34. Both use interrupt vector 31.

In keys.csv the first peer report burst at model time 1003 carries types 07, 02, 05 and 06. The first main burst at 1565.5 carries 23, 21, 22 and 32. Normal peer reports recur roughly every 128 software ticks after startup. Main traffic may burst several times, especially during startup. The transfer rate of one word per half tick is a scheduler result. Polling, queue selection and word generation execute in the firmware. Wire-level timing, FIFO overrun and interrupt nesting remain approximations.

## P to M

| Type | M receive | Fields and effect | Evidence |
|---|---|---|---|
| 01 | 20E0 | Two 10-bit fields in bits 9–0 and 25–16, stored at RAM 033A and 0338. Event 0B. | Receiver only |
| 02 | 20FC | Same layout. Low is peer AN1, high AN2. RAM 0336 and 0334, event 0C. | ADC experiment |
| 03 | 211C | Same layout, RAM 0332 and 0330, event 0D. | Receiver only |
| 04 | 2138 | Low 16 bits to RAM 032C, event 0E. | Receiver only |
| 05 | 2148 | Low 24 bits to 04E4, event 0F. Input 1 CAT frequency in kHz under tested ICOM profile. | Two frequencies |
| 06 | 216C | Low 24 bits to 04B4, event 10. Input 2 CAT frequency in kHz. | Two frequencies |
| 07 | 20C0 | Bits 0–3 indicate recent qualified IC1–4 activity. Bit 4 is inverted peer RG15. Bits 23–8 also copied as a halfword. Event 0A. | GPIO, capture and temperature experiments |
| 10 | 219C | Low two bits select release (0), input 1 (1), input 2 (2). Value 3 falls through. | Both inputs and releases |

### PTT and state changes

In ptt.csv a low RF12 at 1900 generates 40000001 at 1900.5. Releasing it generates 40000000 at 2300.5. A low RD14 at 2700 generates 40000002 at 2700.5, followed by 40000000 at 3100.5. P+25FC checks RF12 before RD14 and uses the priority enqueue routine at +1970. M dispatches to +16A74, +16CBC or +16F00. These are logical GPIO assignments. No physical pin was measured. When the second input takes over, the selected-input bit in M type 23 follows it.

### CAT frequency

This fixture selected ICOM for both inputs. The synthetic CI-V broadcasts use FE FE 00 A4 00, five packed BCD frequency bytes least-significant pair first in Hz, then FD. The following results are in frequency.csv and frequency.json.

| P UART | Five bytes | SPI word | Display with input 1 selected |
|---|---|---|---|
| UART2 | 00 00 25 14 00 | 140037AA | 14,250 kHz, 20 m |
| UART1 | 00 00 10 07 00 | 18001BBC | Remains 20 m, other input reports 7,100 kHz |
| UART2 | 00 00 10 21 00 | 1400526C | 21,100 kHz, 15 m |

cat.csv reverses the first two stimulus destinations. UART1 produced 180037AA and UART2 produced 14001BBC. The main's USB-side UART2 is on a different processor. These tests do not demonstrate a frequency command on USB.

P+4714 and +4778 can emit zero even when a band remains selected. The values come from peer RAM 0264 and 0260 with input-dependent gating, a special code 020E selecting PORT E nibbles via +460C, and 07FF suppressing the value. The two main handlers skip updates while the transmit-state flag at 03B8 is set. M+19C3C onward distinguishes zero from a new valid value. The last 21,100 report in this trace is followed by zero at 3185 while 15 m is retained. Do not interpret every zero as a frequency change.

### Measurements and fan-related state

P+2878 samples AN0, AN1, AN2 and AN8. At +28E0 the accumulated sums are shifted right seven places after 128 samples. P+46E4 packs only AN1 and AN2 in type 02. AN1=222 produced 080000DE and AN2=333 produced 094D0000. Mixed values during changes are expected. Neither AN0 nor AN8 produced a separate type in this run. The main converts the pair at +19C0C via +8210 and +8250. The physical identities of those two analogue signals remain open.

P+465C builds type 07. IC1–4 interrupt paths at +1A8C, +1B30, +1BD4 and +1C78 refresh separate 100-tick counters if elapsed time is nonzero and the corresponding control value is at least two. IC1/2 consult peer RAM 0254, IC3/4 consult 025A. Timer code near +294C decrements them. A report can miss a short pulse or retain a recently stopped channel. In capture.csv each vector was requested 22 times at 10-tick intervals. At baseline only the first pair qualified. Raising RG15 cleared bit 4 in adc.csv.

In thermal.csv all four capture flags were injected every 10 ticks. Main AN5 changed 100 → 180 → 100. The display reported 32 → 58 → 32 °C. Main +3A5C, +3B58, +16530 and +131C0 connect the sampled value to the display. The conversion is min(150, floor((322 × averaged AN5 + 555) / 1000)). The corresponding type 23 words reached 8C202202 and 8C3A2202. P+21A0 stores the temperature byte at 025D. The two control values at 0254 and 025A changed from 12/1 to 41/41 and back. The status changed from 1C000013 to 1C00001F and back after the counters expired. These observations support fan supervision. They do not establish fan wiring, RPM calibration, or a precise temperature threshold.

## M to P

| Type | P receive | Interpretation |
|---|---|---|
| 21 | 2240 | Input 1 CAT configuration from M+CA64. |
| 22 | 2308 | Input 2 counterpart from M+CB10. |
| 23 | 20D0 | Operating state, input, power, band indices, temperature and control flags from M+C648 through CA60. |
| 30 | 2098 | Conditional port action through P+60CC gated by input and operate state. Receiver only here. |
| 32 | 23CC | Two bytes from per-input tables selected by band and level. P stores them at 0275 and 0274. |
| 35 | 2068 | Special service word validated against a fixed payload, queuing event 1. Static only in this study. No flash operation exercised. |

For 21 and 22 the low byte is a profile-specific parameter, the next seven bits are the CAT selection, bit 15 is stored separately, and bits 23–16 are a parameter indexed by selection. The ICOM fixture sent 840380FF and 880380FF. M+CAC4 through CB04 loads the input record, including byte 0B that can set bit 15. The peer compares the low 15 bits and parameter byte with its cache before reconfiguring. The upper parameter appears to be a rate selector. A full radio/address/rate sweep is still needed to label every encoding.

### Type 23 bit map

| Bits | Interpretation and confidence |
|---|---|
| 0 | Selected input, zero for 1 and one for 2. INPUT changed 8C002202 to 8C002203. |
| 3–1 | Three-bit routing value from M+C934, C950 or C978. Derived from lookup results, not proven to equal the displayed antenna number. |
| 5–4 | Selected power index. LOW to MID on input 2 changed 8C002203 to 8C002213. |
| 6 | OPERATE flag, conditionally inserted at M+C9BC. OPERATE changed 8C002213 to 8C002253. |
| 7, 25 | Alternate routing path and selector at C928–C980. Static interpretation. |
| 11–8 | Input 1 band index. Observed 2, 4 and 6 for 40, 20 and 15 m. |
| 15–12 | Input 2 band field. The 20 m UART1 test changed 8C002202 to 8C004202. M+C9F0 can substitute E transiently. |
| 23–16 | Display temperature byte in the Celsius fixture. |
| 24 | Conditional flag from M+CA10–CA50. Peer +50D0 can request a high control value. Precise UI meaning unresolved. |

Type 32 changed C8001414 → C8002814 when input 2 switched LOW → MID. M+CBB0 indexes separate data for each input and P+23CC extracts the bytes. This identifies the table selection, not its physical units.

## Evidence checks

Run verify.py against the supplied CSV and JSON files. Across 42,976 exchanges the first main latch was initially empty in each run, then the main loaded one word per interval and the peer loaded one per transfer. Check the load counts and delivery flags before relying on a modified trial. A register write is not proof of downstream application action. Use screen state, secondary responses and RAM together. The trace reports register store sites rather than the original enqueue caller. These conclusions apply only to the tested build and synthetic inputs.
