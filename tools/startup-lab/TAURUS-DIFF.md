# Taurus 1.5K-FA firmware comparison, May 2024 to June 2026

> **Updated detector model** · [Follow-up across 29 builds](DETECTOR-29.md) supersedes the high-mismatch results below. June rejects the modeled 6:1 load with the corrected input scaling. The 625-transition replay still matches.

**The 625-transition search survives unchanged in the June replay.** The largest tuning difference found is which conditions let a search start. The two releases also differ in hardware recognition, calibration defaults and the remote serial reply used by LAN accessories.

These are offline tests of the two supplied PK4 files. They do not establish accessory certification, physical detector calibration, relay timing, safe RF limits or suitability for a particular amplifier. No amplifier, updater, USB adapter or LAN-UNIT was connected. Do not use a simulated hardware identity or these fallback numbers to provision real equipment.

## Packages and startup

| Property | 02_05_24_A_T.pk4 | 08_06_26_A_T.pk4 |
|---|---|---|
| Startup Lab ID | 28 | 6 |
| CPU1 / CPU2 pages of 4096 bytes | 35 / 7 | 36 / 7 |
| CPU1 / CPU2 main offsets | 18208 / 4C08 | 18CD4 / 4C50 |
| EEPROM 009C decimal 61 | Standby, internal series 1 | Standby, internal series 1 |
| EEPROM 009C decimal 62 | Wrong Firmware | Standby, internal series 2 |
| EEPROM 009C erased | Wrong Firmware | Wrong Firmware |
| SYSTEM INFO with 61 | First Series | Series line blank |

Both processor digests changed. [Exact hashes and entry points](builds-lab.json) identify each file independently of its name. Code offsets throughout are hex relative to 9D000000 on the indicated processor. RAM offsets are relative to A0000000. Package checks include page sums, total sum and page order. They say nothing about real bootloader acceptance.

CPU1 reads the identity near AAE0 in May and A9A4 in June. May recognizes 3D hex. June tests the two consecutive values 3D and 3E. Treat a missing series line as unknown remotely. PK5 is a different profile. The panel uses decimal 61 only for fresh PK4 fixtures. Retaining or loading an EEPROM preserves its contents. Explicitly restarting with blank EEPROM can reproduce Wrong Firmware.

## TR0003 at 14.050 MHz

[Results and path hashes](taurus-14050.csv) · [All state and relay changes](taurus-14050.paths.csv) · [Search background](SEARCH-14050.md)

Both applications run together. The fixture uses identity 61, input 1, bank A, antenna 1, CI-V band selection, TUNE followed 500 ms later by virtual PTT, 10 W simulated drive and the same measured impedance of 82.814477745 + j27.411533437 Ω. Bare SWR is 1.9209. Elapsed time starts when both controls are active. The first active sample is at 503 ms. A transition is a change in the decoded L, C, C_IN, C_OUT tuple sampled every 0.5 ms. It can involve several contact bits.

| Model | Time to state 9 | Transitions | Distinct tuples | Final L / C / side | Minimum / final modeled SWR |
|---|---:|---:|---:|---|---|
| Ideal, side 0 at source | 31.358 s | 625 | 55 | 0 / 8 / 0 | 1.8378 / 1.8597 |
| Quiet detector | 29.948 s | 595 | 55 | 0 / 9 / 0 | 1.8378 / 1.8547 |
| Nominal detector and network | 11.571 s | 200 | 114 | 9 / 60 / 1 | 1.1213 / 1.1216 |
| Ideal, side 0 at load | 31.358 s | 625 | 55 | 0 / 8 / 0 | 1.8378 / 1.8597 |

Each row applies to **both releases**. All 2,197 logged records per package match across these four comparisons, including timestamps, state, relay commands, measured ratio, saved endpoint, pass and round. Quiet includes detector dynamics. Nominal changes noise, ripple and network losses together with fixed seed 701. A single paired run cannot separate those effects. Reversing the assumed capacitor placement on this sample does not identify its physical location.

In the ideal run, the first L step worsens the reading from 1.92 to 2.00. The C sweep finds a broad flat region around 1.84. The firmware keeps moving on equal scores, reverses on rising readings and traverses the same region again. The reading logged at a command edge can still describe the preceding settled setting. The trace shows 288 transitions each in states 5 and 6, accounting for 576 of the 625 moves.

* At 15.940 s state 8 has counted eight rounds. At 15.941 s the first endpoint is stored as 184 and the other placement starts.
* At 31.263 s the last L trial is undone. State 7 follows at 31.310 s and state 8 at 31.357 s after another eight rounds.
* Both endpoints read 184. The first must be strictly better to be restored. State 9 accepts the second at 31.358 s. Both builds write three bytes at 104DE–104E0 in this fixture. The selected endpoint need not be the lowest instantaneous modeled SWR.

The limit here is the search rounds. A client cutting off at 30 s would miss completion. Monitor progress and terminal state separately from any timeout. A completed search can still leave a poor match.

## The entry guard changed

[Isolated boundary tests](taurus-boundary.csv) · [Full paired load tests](taurus-loads.csv)

The CPU1 tuner dispatch moved from D310 to D32C. All 18 case targets retain the same offsets relative to entry. The series test changed from unsigned (series − 2) < 2 to unsigned (series − 1) < 3 on the low byte. True selects 500, false selects 350. The state-zero comparison at D4BC / D4D8 uses antenna SWR in hundredths. Equality trips the guard. It sets mask 40 hex and selects state 12. This is separate from the search score at RAM 0312 / 031E and from the general PA protection logic.

| Injected antenna reading | May ID 61 | June ID 61 and 62 |
|---|---|---|
| 3.49 | Search helper reached | Search helper reached |
| 3.50 and 4.99 | State 12 | Search helper reached |
| 5.00 | State 12 | State 12 |

Each series code came from a paired boot. The boundary probe then ran the original CPU1 routine in isolation with that code and synthetic RAM, stopping before the search helper or on abort return. This isolates the comparison from detector conversion. It does not measure the SWR at the connector.

**June also changes how the comparison input is derived.** May stores the calculated ratio at 165D8 into 033E. June stores at 16518 into 034C, computes a second ratio at 034A capped at 549, and conditionally copies it to 034C at 16768–1676C when the series is 1 and the OPERATE byte at 03C0 is nonzero. Tuning enable is 03BF. OPERATE was clear in these TUNE runs. Series 2 skips that copy. The new ratio uses a different forward term. This distinction matters even with the same virtual ADC stimulus.

| Pure resistance at 14.050 MHz | State-zero reading, May 61 / June 61 / June 62 | May | June, both identities |
|---|---|---|---|
| 150 Ω | 2.85 / 1.46 / 1.34 | 161 moves, 10.302 s | 161 moves, 10.302 s |
| 200 Ω | 3.78 / 1.60 / 1.43 | Abort at 0.504 s | 289 moves, 16.318 s |
| 300 Ω | 5.58 / 1.75 / 1.52 | Abort at 0.504 s | 385 moves, 20.830 s |

These paired tests use the existing generic antenna detector and synthetic EEPROM. The readings are the last state-zero samples. Both aborts produced zero transitions and zero writes. Each completed search wrote three bytes and left L=C=0 with modeled SWR unchanged. The 300 Ω result particularly exposes the simulator's calibration limitation. **Do not interpret it as evidence that real June hardware will tune a 6:1 load.** Matching physical ADC transfer curves for both series remains open.

June also contains rapid-rise and absolute antenna SWR warnings absent from May's printable messages. The [June protection probe](guard_taurus.py) separately exercises the rapid and absolute paths at 82B0 and 83CC, with current qualification, history and a 500-count timer. The fault masks are 0400 and 0800. Those conditions must not be conflated with the state-zero guard. Absence of a message does not rule out other protection paths in May.

## LAN-UNIT and serial behavior

[36 serial and LCD observations](taurus-serial.csv) include complete short replies and the first 40 bytes of long replies. SYSTEM INFO was opened with CAT twice. Each packet had 500 ms to settle. Reopen rows cycle the page with virtual keys. All these operations produced zero recorded virtual EEPROM writes.

Both CPU1 images already have the antenna receive load at 2444 and the remote receive load at 26D8. The extended remote parser recognizes 94 at 27E0 and stores four octets at 2808–2814 in RAM 03C0–03C3 (May) or 03D0–03D3 (June). The high-command comparisons around 18EA8–1905C and 19A34–19BFC cover the same groups 80–89, 90–95 and 99. No new LAN-only command or transparent CAT forwarding path was identified there. Service commands were excluded from the live simulation probes.

| Remote probe | May | June |
|---|---|---|
| STATUS 90 / LCD 80 | 76 / 371 bytes | 76 / 371 bytes |
| 55 55 55 01 94 94 | 9-byte reply for synthetic serial 270F hex | Same |
| Initial address line | IP ADDR: 0.0.0.0 | Blank |
| 55 55 55 05 94 2A 01 A8 C0 27 | RAM changes immediately, old display stays until reopened | Open page shows 192.168.1.42 |
| 94 FF 00 00 00 payload | Reopen shows 0.0.0.255 | BLUETOOTH PORT ENABLED |
| Four zero octets after FF | Reopen shows 0.0.0.0 | Previous pixels persist until reopen, then blank |
| Bad checksum or address packet on antenna channel | No reply or address change | Same |

The address is announced in reverse octet order. This operation supplies a display value. There is no evidence here of DHCP, IP assignment, Bluetooth activation or a network stack on either PIC. The open-page refresh and Bluetooth label are June differences. The address announcement itself predates June.

The serial builder moved from 7D50 to 7E34. May calls a zero-terminated length routine at 19504. June checks byte index 7 for CR at 19FD8–19FF0 and sends 9 or 10 bytes. The lab changed only the virtual working serial at 04D2 / 04E6 for these tests.

| Working serial (hex) | May reply length | June reply length | Explanation |
|---|---:|---:|---|
| 1200 | 5 | 9 | Zero low byte truncates May |
| 1234 | 9 | 9 | Ordinary case |
| 12EE | 6 | 10 | Sum 0100 hex has a zero low byte |
| 12FF | 10 | 10 | Nonzero checksum with carry |

A client should validate header, length, checksum and terminator, time out truncated replies and keep identity unknown on failure. A successful 94 query alone cannot identify the firmware generation or prove LAN-UNIT compatibility.

At 14.050 MHz the antenna channel returned **FA00014050000;** and **IF00014050000** followed by 24 spaces and a semicolon. The same ASCII polls on the remote channel returned nothing. CPU2 CAT receiver loads moved from 37B0 / 3948 to 37D8 / 3970. CI-V selection worked on both inputs. CPU2 also has changes in its main loop, including additional 1000 and 4000 hex input-mask tests near 50FC and 56B4 in June. Their physical effects are unresolved. The tests establish separate polling and remote functions. They do not demonstrate feeding a radio frequency into the amplifier through the LAN remote protocol.

## Other changes and profile coverage

June adds CAT cable choices for each input, including standard and Y-cable text, plus waiting and missing-data messages. These strings alone cannot establish every radio-specific behavior. May's series strings are absent from the June image. On the tested fixture a blank June series line therefore does not imply failed identification.

[Calibration map comparison](taurus-fallbacks.csv) covers 73 fields at matching EEPROM addresses. **58 fallback values differ**, including 29 P0 and 26 RF table entries, I gain (69 to 108), P1 MID (175 to 195) and V gain (1010 to 995). At band index 4 the P0 LOW/MID/MAX defaults change from 55/100/160 to 61/91/128. These are firmware defaults, not measured calibration for any unit. Preserve original calibration separately. No cross-series restore was attempted.

The May profile has its own RF layout, 20-byte input stride versus June's 22, calibration and protection maps, startup hooks and isolated tuner entry. The panel, SET page, virtual technical log, both CAT inputs, PTT, power selection and snapshot restore were exercised. The paired RF suite passed all 29 labels. Older 28-row reports remain frozen. This is a focused application comparison, not a complete source-level reconstruction.

## Reproduce locally

Run from tools/startup-lab after following the [installation instructions](README.md). Supply your own files. Use the native backend as described in [Performance](PERFORMANCE.md) for the original timing environment. Choose fresh output names to retain the reference CSVs.

~~~powershell
$may = "C:\firmware\02_05_24_A_T.pk4"
$june = "C:\firmware\08_06_26_A_T.pk4"
python panel.py $may
python test_additions.py $may
python taurus_compare.py $may $june replay.csv
python taurus_boundary.py $may $june boundary.csv
python taurus_loads.py $may $june loads.csv --legacy
python taurus_serial.py $may $june serial.csv
python -m unittest test_taurus
~~~

The comparison also writes replay.paths.csv. The measured complex sample is embedded in search_builds.py. The original sweep file is unnecessary. The unit tests validate the checked-in evidence without firmware. The four replay tools run vendor code locally against virtual hardware only.
