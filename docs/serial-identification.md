# Identifying an SPE amplifier over USB or a COM port

Use **STATUS** for the model, **SYSTEM INFO** for the firmware release, and **SET → ANTENNA** for the band layout. Two units can display the same model and release yet require different menu navigation.

Use the existing remote-control connection. No separate radio CAT cable is needed. Here **CAT** means the front-panel key.

## 1. Identify the model without opening a menu

On the newer protocol (115200 baud, 8N1, no flow control), send `55 55 55 01 90 90` and validate the STATUS reply. Look for the model identifier among the first four fields.

| STATUS ID | Amplifier |
|---|---|
| `13K` | 1.3K-FA |
| `15K` | 1.5K-FA |
| `15T` | 1.5K-FA Taurus |
| `20K` | 2K-FA |

A newer STATUS frame starts with `AA AA AA 43`. Verify the 16-bit sum of its 67 ASCII data bytes, low byte first. Ignore any optional trailer. A valid model ID is enough for model detection. Firmware requires another step.

If the family is unknown, try the newer STATUS poll first, then the 9600 baud poll described below after a timeout. Accept only a valid response for the selected protocol. If neither responds, report **unknown**. A silent port does not identify an amplifier. Do not send keys until you have a valid STATUS.

## 2. Read the release on the newer models

Use one serial session. Check STATUS for standby and receive (`S` and `R`). If operating or transmitting, defer identification. Request the LCD with `55 55 55 01 80 80` and verify the home screen remotely. If another menu is open, stop rather than trying to exit a possible edit. No local display, physical buttons, server API or firmware file is required.

Commands use `55 55 55 01 cc cc`, with both copies of `cc` replaced by the hexadecimal code. After each key, request a fresh LCD frame with RCU_ON (`80`). An acknowledgement alone cannot confirm the screen. Separate six-byte acknowledgements from LCD frames starting with `AA AA AA 6A`. Read the full 371-byte LCD frame and decode the text rows using the [LCD protocol](https://github.com/danweecc/SPE-dash/blob/main/docs/amp-protocol.md). If a screen has not settled, poll again with a bounded timeout. Never repeat a key just because a reply was lost.

1. From home, press CAT (`0E`). Verify CAT SETTING REPORT or CAT SETTINGS REPORT.
2. Press CAT again. Read the EXPERT model line and release on SYSTEM INFO. A warning can replace the title, so inspect the content across rows.
3. Press CAT a third time if still on the report screen and verify home. Stop on unexpected navigation or CAT ERROR.
4. Check that the displayed model agrees with STATUS. Keep the full release text even for a previously unseen version. If the model disagrees or the release is unreadable, report that part as unconfirmed.

The following examples show LCD text from Menu Lab with spacing simplified.

```text
EXPERT 1.3K-FA
08_06_26_A_V3
First Series

EXPERT 1.3K-FA Hw:013
Rel.31_07_18_C/15s

EXPERT 2K-FA Rel.13_08_20_D/3s
```

Preserve the revision letter and suffix. The file `09_03_21_A.pk2` displays `09_03_21_B/15s`. Both standard June 2026 models, 1.3K and 1.5K, display `08_06_26_A_V3`. The release string alone cannot distinguish them.

## 3. Optional layout identification over the same connection

If only model and release are required, stop here. When the series is absent, the band list can still identify the layout. Only do this for a recognized menu profile from a confirmed home screen in standby and receive.

1. Send SET (`11`) and verify SETUP OPTIONS.
2. Use LEFT (`0F`) or RIGHT (`10`) to locate ANTENNA by the active label and help text. Check the LCD after every key. Stop if the selection repeats without a match.
3. Send SET once on ANTENNA. Verify the expected antenna page for the current bank or input. Read all the band labels without editing a value.
4. Leave this page with DISPLAY (`0C`) and check the LCD. If back at SETUP OPTIONS, use DISPLAY there to return home. Do not assume DISPLAY cancels other pages. Never send SAVE, OFF or INPUT for identification.

| 1.3K-FA samples | Evidence available remotely |
|---|---|
| October 2015 | Release and a 12-band grid |
| July 2018 | Hardware code `013` and a 12-band grid |
| September and December 2020, March 2021 | Same release text across different layouts. Check for 4 m. |
| November 2021 B and C through June 2026 V3 samples | Explicit First, Second or Third Series. Verify the grid as well. |

For example, both March 2021 fixtures reported **EXPERT 1.3K-FA, Rel.09_03_21_B/15s**. One included 4 m and the other omitted it. That extra band adds two cursor stops. A fixed sequence of keys could select the wrong setting.

Compare actual labels. The 2011 2K-FA sample omits 60 m. ANT5 and ANT6 are unreliable as model indicators because REMOTE ANT SWITCH can expose them on a 1.3K-FA.

Record the displayed series, hardware code and sorted band list separately. Leave missing fields unknown. A grid alone cannot reliably distinguish Second from Third Series. Neither a COM port number nor a matching layout uniquely identifies an individual amplifier.

The identification sequence recorded zero EEPROM writes across 55 simulated configurations on 25 firmware profiles. This is emulator evidence. If the LCD changes unexpectedly, a CAT error appears or the link drops, stop sending keys and re-establish the current state from fresh replies.

## 4. Original 1K-FA over the PC serial port

Use **9600 baud, 8N1**, no flow control. This family uses binary STATUS instead of remote LCD frames. The following sequence is based on the protocol guides and the behavioral decoder. It has not been verified on a physical 1K-FA here.

1. With console updates off, poll with `55 55 55 01 81 81`. Expect `AA AA AA 1E`, 30 data bytes and the low byte of their sum. All offsets below count from zero at the start of the complete 35-byte frame.
2. Byte 4 identifies the protocol generation. `80` indicates Series I. `A0` or `A1` indicates the Series II/III protocol. The low bit describes startup mode. There is no literal model field and these values cannot distinguish II from III.
3. Check that byte 5 has neither TX (`04`) nor OPERATE (`02`) set. If byte 6 already reads `03`, decode that CAT report directly. Otherwise, only from standby home (byte 6 equals `00`), send the remote CAT key `55 55 55 02 10 2C 3C`. Read STATUS again and require context `03`.
4. Read bytes 13–15 as three packed decimal date bytes and byte 16 as an ASCII revision letter. For example, `07 07 07 46` gives `07_07_07_F` in the synthetic test data. Reject invalid digits or letters. Other contexts reuse these bytes.
5. If you opened the report, follow the CAT cycle through the release screen and back home, checking STATUS after each step. The simulator reports `03` for both report screens and `00` on return to standby home. Stop on any unexpected context or missed reply. If the report was already open, leave it as found.

## Evidence and reference code

- [Serial framing, STATUS and LCD protocol](https://github.com/danweecc/SPE-dash/blob/main/docs/amp-protocol.md)
- [1K-FA STATUS decoder](https://github.com/danweecc/SPE-dash/blob/main/tools/menu-lab/status_1k.py)
- [All identification traces](https://github.com/danweecc/SPE-dash/blob/main/tools/menu-lab/identity.csv)
- [Model and release parsing](https://github.com/danweecc/SPE-dash/blob/main/core/src/menu/jobs.rs) and [hardware validation](https://github.com/danweecc/SPE-dash/blob/main/core/src/menu/hardware.rs)
