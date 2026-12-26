# 2K-FA • March 2016 and October 2017

[Paired application traces and scanner results](early2k.json) · [Reproduction script](early2k.py) · [Original model comparison](UNDOCUMENTED.md)

> [!WARNING]
> In the October 2017 virtual trial, simply opening the main calibration editor marked the unit. There was no warning or confirmation. Use disposable virtual boards only.

Both user-supplied ZIPs contain one PK1 and release_notes.txt. Both passed archive CRC, package checksum, page order, capacity, paired placement and readback checks. Both booted to 2K-FA standby. The CPU1 and CPU2 payloads each differ between versions. Each page is 4096 bytes.

| SYSTEM INFO release | CPU1 / CPU2 pages | Notes bundled with the file |
|---|---:|---|
| 16_03_16_A/3s | 26 / 6 | Elecraft CAT fix, compatibility improvements and minor corrections. The notes header says /15s. Both the embedded display and filename say /3s. The actual carrier limit was not tested. |
| 11_10_17_C/3s | 27 / 6 | Revised overcurrent protection and alarm handling, temporary RX-only antenna disabling using ANT and optimization. |

Both notes advise checking settings including CAT and antennas when coming from firmware older than 2013. These notes describe the releases. The simulator trials below did not test protection limits or radio compatibility.

## Findings on fresh virtual EEPROMs

* On both builds DISPLAY + C+ on the OPERATE main meter opened POWER_IN SETUP directly. **2017 issued a write at 00AD and left 01 there.** Recreating both processors with the retained EEPROM showed EXPERT 2K-FA * in standby. The 2016 run had no entry write, FF at 00AD and no star. Neither trial adjusted calibration. This narrows the change to the interval between the samples.
* On the voltage meter the same chord exposed V_PA MUL on both with no observed entry write. The separate standby chord followed by OPERATE did not expose POWER_IN SETUP in these runs.
* SET, two RIGHT presses and SET opened MANUAL TUNE. DISPLAY + C+ exposed the bracketed correction on both.
* SET, seven RIGHT presses and SET opened ALARMS LOG. In 2017 DISPLAY + L+ exposed ten rows from an empty fixture, then DISPLAY showed OP Time and encoded rows even without prior POWER + C−. Those apparent failures are erased records. In 2016 the buffer stayed empty and DISPLAY returned to standby. Neither direct sequence wrote EEPROM after startup.
* Executing the original key scanners across all 131,072 contact subsets per build yielded 16 distinct chord codes in 2016 and 17 in 2017. The added code is A2 (OFF + ANT). Its action was not tested. A missing chord code does not mean a combination is harmless.

Run `python early2k.py DIRECTORY` from this source folder with both original ZIPs in DIRECTORY. This refreshes early2k.json using package-specific test profiles, the two original application images and a virtual EEPROM with operating time initialized to zero. The main trial starts a second pair with retained memory. The marker field reports the observed byte at 00AD. These research profiles do not enable uploads, add GUI support or establish physical recovery. No firmware is included.
