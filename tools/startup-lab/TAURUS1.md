# 1K-FA Taurus hidden functions • 08_06_26_A_T.pk5

[Model index](UNDOCUMENTED.md) · [Key trials](taurus1-keys.json) · [Cold restart and LCD](taurus1-lcd.json) · [Empty log and time tests](taurus1-extra.json) · [Tuning relay codes](taurus1-coarse.json)

> [!WARNING]
> These are virtual contact sequences for offline research. Accepting the service prompt leaves a persistent marker. Some keys write calibration, clear records or erase tuning memories immediately. Do not experiment on a real unit. The displayed values are synthetic and unsuitable as calibration references.

The [distributor's model list](https://expertamps.com/products/SPE-LAN-Box-Download-Info-c204641758) identifies PK5 as the **1K-FA Taurus**, PK4 as the 1.5K Taurus and excludes the original 1K-FA. The two June Taurus packages have byte-identical CPU2 applications and different CPU1 applications. The PK5 CPU1 identifies itself on SYSTEM INFO as EXPERT 1.0K TAURUS, 08_06_26_A. No conclusions about original 1K-FA firmware follow from this study.

## The service marker

| Before | Warning | Cold restart after acceptance |
|---|---|---|
| ![Standby](taurus1-accept-0.png) | ![Warranty prompt](taurus1-accept-2.png) | ![Star after TAURUS](taurus1-accept-7.png) |

In OPERATE on the main meter or the voltage page, DISPLAY + C+ opened the warning on an unmarked virtual board. The warning alone produced no store. In the acceptance trial RIGHT, SET, RIGHT, SET chose YES and saved. The last SET wrote 01 at EEPROM 00B1. **No calibration adjustment was required.** Recreating both CPU contexts with the retained EEPROM produced the star. A pre-marked board opened the editor directly. The marker does not report which setting was changed.

| Power and multiplier | Current offset and multiplier |
|---|---|
| ![Input power calibration](taurus1-editor-2.png) | ![PA current calibration](taurus1-editor-5.png) |

In the 40 m fixture the tested L+ and RIGHT keys wrote 806C and 808D on the main editor, 80A1 and 80A2 after DISPLAY, and 80A4 and 80DD–80DE in the voltage editor. Writes occurred on the adjustment. Addresses are hexadecimal and can depend on selection.

In **STANDBY**, DISPLAY + C+ instead armed XCTR_MUL. With virtual PTT asserted the arrows wrote 0032, even though the service marker remained FF. This is a separate calibration path.

## Technical log and counters

In STANDBY the POWER + C− chord enabled extra controls in SET → ALARMS LOG. Each of the following controls worked on the empty buffer. The control run without the standby chord left the ordinary header unchanged. Return to the ordinary header between tests.

| DISPLAY | CAT | OPERATE |
|---|---|---|
| ![Operating time and records](taurus1-log-13.png) | ![MAX carrier counter](taurus1-log-15.png) | ![Improper band switches](taurus1-log-17.png) |
| OP Time and technical records | CARRIERS in MAX | CAT NONE IMPROPER BAND SWITCHES |

No stores were observed from enabling the controls or viewing the headers. DISPLAY + L+ on the log page separately forces the in-memory count to ten, even unarmed. The screenshots above intentionally show these forced rows. The nonsensical times and NO ALARM entries come from erased slots. **Do not count these as actual alarms.** The separate empty-buffer trial omitted DISPLAY + L+.

## Manual tuning

![Timer correction](taurus1-manual-7.png)

SET → MANUAL TUNE, then DISPLAY + C+ revealed the bracketed signed correction. RIGHT and LEFT changed +001 to +002 and back, each writing 80D9. The coarse controls below affect a different quantity.

| Chord | Change per tested press |
|---|---:|
| POWER + C± | ±50 C codes |
| CAT + C± | ±10 C codes |
| POWER + L± | ±10 L codes |
| CAT + L± | ±5 L codes |

An erased fixture reported ATU BYPASS. With a virtual tunable antenna and a synthetic L=64, C=512 record, all eight changes appeared both in working RAM and on the relay bus. None wrote EEPROM during the press. This does not cover a subsequent tuning save. The increments are code units, not pF or µH.

## Other contacts and persistent effects

| Screen and keys | Observed effect |
|---|---|
| STANDBY, DISPLAY + INPUT | Restores LCD values, writing 7FFF–8000. |
| SYSTEM INFO, DISPLAY + L− | CPU1 at +195B8 checks page 11 hex and calls +4604 to select a buzzer pattern. No EEPROM write observed. |
| STANDBY, OFF + INPUT | 65,623 byte writes including 10000–1FFFF. The test ATU byte at 104B4 became FF. The seeded 00B1 marker survived. |
| ALARMS LOG, TUNE + OPERATE | Ordinary history clear issued 195 byte writes. The seeded marker survived. |
| ALARMS LOG, OFF + ANT | 221 byte writes. The marker became FF **and live calibration was written back**, including previously erased areas within 805F–80A5. This is not a selective undo. |
| SET → CONFIG / OTHER SETTINGS, OFF + ANT | Four seeded nonzero operating-time bytes at 0048–004B became zero. |
| STANDBY, DISPLAY + C− or OFF + C− | Recognized by the scanner. No visible change or store observed in this test. |

Both factory reset and the extended log write still displayed STORING DATA at the last observation. The extra 3000 ms produced no additional writes. Their final shutdown or restart was not established. Write counts include equal-value stores. The trace lists touched and changed ranges separately.

## Reproduction and limits

The [paired test](taurus1_keys.py) uses the digest-checked Startup Lab catalogue profile, ID 25. Virtual EEPROM 009C = 100 decimal produced standby, consistent with the comparison at CPU1 +A9A4. The test values 41, 61 and 255 produced Wrong Firmware. This is an emulator fixture, not a procedure for converting hardware. The current source panel supports PK5 at launch and in virtual flash. See [fixture handling](EARLY2K.md#startup-lab-integration). Firmware remains private.

The original CPU1 scanner at +4ABC ran over all 131,072 subsets of the 17 contacts. There were 17 distinct chord outputs, the same set as the June 1.5K Taurus. None required a third contact. Multiple contacts can also alias a single key. This test does not exhaust every long hold, ordering, boot condition or menu state. All EEPROM experiments used disposable copies. The two acceptance runs and pre-marked calibration controls are separate fixtures.

Run from Startup Lab with the existing research dependencies, Pillow for LCD capture and a private copy of the package. The commands replace only the local trial reports and captures.

~~~powershell
$fw = "08_06_26_A_T.pk5"
python taurus1_keys.py $fw
python taurus1_keys.py $fw --extra
python taurus1_lcd.py $fw
python taurus1_coarse.py $fw
~~~
