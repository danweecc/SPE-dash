# Expert 1K-FA • Behavioral emulator and STATUS inspector

The first two model choices in panel.py simulate Series I (protocol 1.0) and Series II/III (protocol 2.0). Both work offline. The model uses the published menu structure and packet formats. Firmware execution and EEPROM evidence remain limited to the other models.

## Start with CAT

Extract the versioned kit and run the following from the extracted folder.

    python -m pip install -r requirements.txt
    python panel.py

1. Choose a 1K-FA revision. The model starts in standby with synthetic settings. Press CAT once. Both inputs are visible. Press Inspect to see the STATUS packet and latest observations since the comparison baseline.
2. Press CAT twice more to cycle through the example release and return home. Press INPUT to choose the other input. Press SET and then SET again to open its antenna table.
3. Read the complete table in Inspect. You do not need to scroll through ten bands. In this model the arrows move among assignments and SAVE. SET cycles the highlighted assignment. These controls are for offline use. On physical equipment NO may erase tuning memories.
4. Mark before records the model's saved state and clears the event history. Compare distinguishes pending edits, model commits and net saved differences. Save model exports a new JSON file containing the working state, saved state and events. Load model loads the saved settings only. Reset discards uncommitted model edits. New model returns to the initial example. Each revision has its own in-memory session.
5. Export STATUS writes the current 35-byte record. The page selector at the bottom also provides the original static illustrations. Select Interactive model again to resume. The illustrations do not change the running session.

## What one STATUS can tell you

The byte offsets below are zero-based. All context and status codes are hexadecimal. Each complete record has the three AA sync bytes, length 1E, the 30-byte payload and a final checksum equal to the low byte of the sum of bytes 4 through 33.

Byte 4 determines the revision. 80 indicates Series I. A0 and A1 indicate the later protocol with standby or operate startup respectively. Byte 5 has BEEP and CONTEST. Bit 7 of byte 5 is temperature scale on later models and a protection flag on Series I. Byte 6 is the display context. Bytes 7 through 17 are SETUP_0 through SETUP_10. Byte 18 contains band and input. Byte 22 contains active CAT and antenna.

| Context Rev 1 / Rev 2 | What is available | Inspection consequence |
|---|---|---|
| 03 / 03 | Bytes 7–9 give input 1 interface, model and rate codes. Bytes 10–12 give input 2. Bytes 13–16 carry the release. | One report covers both inputs. Do not open the selectors just to read these values. A rate code may be irrelevant for a nonserial interface. |
| 05 / — | Series I band report with the ordering in byte 7 and ten packed pairs in bytes 8–17 | Decoder accepts both nibble orders. The panel does not invent a key sequence for entering this context. Rev 2 uses 05 for DATA STORED. |
| 07 / 06 | SET cursor in byte 8 | A highlighted item is a navigation position. |
| 08 / 07 | Ten bands for the active input | Series I uses five bytes at 9–13 with the first band in the high nibble. Rev 2 uses bytes 8–17, one per band. Bits 0–2 and 4–6 hold the antenna codes and bit 7 selects the default slot. |
| 09 / 08, 0A / 09, 0B / 0A, — / 0B, 0C / 0C | CAT, Yaesu, ICOM, Ten-Tec or rate cursor in byte 8 | A pending selector must not overwrite the last CAT report. |
| 0D / 0D | L in tenths of a microhenry at byte 8 and C switch mask at 9–10 | Applies to the current input and sub-band. |
| 0E / 0E | Backlight level at byte 8 | May be a preview. |

A poll returns the current context. It cannot select another table by specifying an arbitrary context. The synthetic report starts with 01 00 03 02 00 03 07 07 07 46 00. That represents ICOM CI-V at rate code 3 and Kenwood at rate code 3, followed by the fixture release 07_07_07_F and a reserved byte. Code 3 maps to 9600. The release is an example only. Rev 2 Yaesu index 7 is labelled FT990 from the manual image, whereas the protocol table repeats FT900. Preserve raw codes when checking other releases.

## Standalone Python tools

The command-line model and decoder use only the Python standard library. No serial port is opened. All example filenames for exports must be new.

    python one_k.py --rev 2 --keys "ccciss" --out demo.bin
    python status_1k.py demo.bin > observed.json
    python one_k.py --rev 1 --keys "s>>>>>s>s" --save series1.json
    python one_k.py --rev 1 --load series1.json --keys "c"
    python verify_1k.py new-traces

Keys are c CAT, s SET, < and > arrows, i INPUT, - and + band, a ANT, o OPERATE, m MODE, l and L inductance, k and C capacitance, t TUNE and r model reset. OFF and DISPLAY in the behavioral model have no assumed storage effects. Unverified actions are blocked and logged. These are local test symbols only.

The samples1k folder includes raw concatenated records and JSON event lists for both revisions. status_1k.py accepts one or more files of aligned 35-byte STATUS records from the same revision. It validates each frame, preserves the 11 bytes as hex and records the frame number, input, context and field provenance. It does not merge cursor positions into saved configuration or certify permanence. Keep captures from different devices or releases separate. Raw serial logs containing ACKs, noise or partial records need framing first.

Model.exchange accepts a complete KEY_ON request or the RCU_OFF poll 55 55 55 01 81 81 and returns a synthetic STATUS in polled mode. The poll does not navigate the model. On hardware RCU_OFF changes streaming mode if enabled. This model omits streaming, ACK timing and transport. Model.packet returns the current record directly. Model.press takes one key. The modeled storage notice lasts until the next key, which is then handled at home.

## Confidence and limits

- The packet layouts and field definitions come from the [Rev 1 guide](https://www.spetlc.com/images/download/1K-FA/Expert-Protocol-EN.pdf) and [Rev 2 guide](https://www.spetlc.com/images/download/1K-FA/EXPERT_Protocol_2.pdf), especially pages 7–25. Menu references include the [Series I manual](https://www.spetlc.com/images/download/1K-FA/serie1/EXPERT1K-FA-EN.pdf#page=19) and [Series III manual](https://www.spetlc.com/images/download/1K-FA/serie3/EXPERT1K-FA-EN-rev.3.2.pdf#page=47).
- The model approximates press and release with a CAT cycle. Cursor wrap, initialization, adjustment increments, per-band tune examples, default slot after editing, fixed-rate branches and commit timing are assumptions. The later antenna screen uses a separate local cursor for the slot. The STATUS default bit remains the default, independent of cursor movement.
- Confirming a final choice copies the working configuration into the model's saved state. This deliberately makes pending edits visible in comparisons. The model does not establish when a physical unit writes, whether it clears tuning memories, or how OFF and DISPLAY affect pending edits. No physical reset or save procedure follows from these experiments.
- The initial BEEP, CAT, antenna, release, frequency, sub-band and temperature values are fixtures. RF, PA timing, alarm behavior and automatic tuning are outside scope. Screens are local reconstructions. A successful test verifies internal behavior and packet compatibility only. Hardware verification requires real captures.

## Program memory

The [2007 CPU board schematics, pages 9–10](https://ok1hra.nagano.cz/Expert_Schematic_diagramsII.pdf#page=9) show an 80C196KB processor and external program flash U11, marked AM29F010-70PC. U12 is volatile SRAM. The serial EEPROM on the processor drawing is a separate device. The [AMD data sheet](https://ardent-tool.com/datasheets/AMD_Am29F010.pdf) gives the full flash size as 131,072 bytes. On this drawing A16 is grounded and write enable is tied high. The board can address only the lower 64 KiB of U11 and cannot assert its write enable through the normal bus. Address decoding can limit the visible range further.

The published [serial guides](https://www.spetlc.com/en/download-1kfa-2.html) provide no documented command for exporting the program image. Displaying the version or reading STATUS setup bytes does not retrieve program memory.

For an owner-authorized archive, first record the version screen, amplifier series and CPU board revision. Have a qualified service technician confirm the actual flash marking and package. Board revisions can differ. If it matches the drawing, a compatible external programmer in read mode should be able to capture U11 separately. Preserve the whole raw chip, including the upper half, and compare two independent reads byte for byte. Keep the original dumps and SHA-256 digests private. Avoid erase, program or update operations. No physical read has been attempted. A raw 80C196 image would need a separate execution backend from the PIC32 Menu Lab profiles.
