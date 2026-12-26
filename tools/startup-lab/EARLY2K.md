# 2K-FA • March 2016 and October 2017

[Paired application traces and scanner results](early2k.json) · [Reproduction script](early2k.py) · [Original model comparison](UNDOCUMENTED.md)

> [!WARNING]
> In the October 2017 virtual trial, simply opening the main calibration editor marked the unit. There was no warning or confirmation. Use disposable virtual boards only.

Both user-supplied ZIPs contain one PK1 and release_notes.txt. Both passed archive CRC, package checksum, page order, capacity, paired placement and readback checks. Both booted to 2K-FA standby. The CPU1 and CPU2 payloads each differ between versions. Each page is 4096 bytes.

| SYSTEM INFO release | CPU1 / CPU2 pages | Notes bundled with the file |
|---|---:|---|
| 16_03_16_A/3s | 26 / 6 | Elecraft CAT fix, compatibility improvements and minor corrections. The notes header says /15s. Both the embedded display and filename say /3s. The follow-up below resolves the application timeout. |
| 11_10_17_C/3s | 27 / 6 | Revised overcurrent protection and alarm handling, temporary RX-only antenna disabling using ANT and optimization. |

Both notes advise checking settings including CAT and antennas when coming from firmware older than 2013. These notes describe the releases. The simulator trials below did not test protection limits or radio compatibility.

## Findings on fresh virtual EEPROMs

* On both builds DISPLAY + C+ on the OPERATE main meter opened POWER_IN SETUP directly. **2017 issued a write at 00AD and left 01 there.** Recreating both processors with the retained EEPROM showed EXPERT 2K-FA * in standby. The 2016 run had no entry write, FF at 00AD and no star. Neither trial adjusted calibration. This narrows the change to the interval between the samples.
* On the voltage meter the same chord exposed V_PA MUL on both with no observed entry write. The separate standby chord followed by OPERATE did not expose POWER_IN SETUP in these runs.
* SET, two RIGHT presses and SET opened MANUAL TUNE. DISPLAY + C+ exposed the bracketed correction on both.
* SET, seven RIGHT presses and SET opened ALARMS LOG. In 2017 DISPLAY + L+ exposed ten rows from an empty fixture, then DISPLAY showed OP Time and encoded rows even without prior POWER + C−. Those apparent failures are erased records. In 2016 the buffer stayed empty and DISPLAY returned to standby. Neither direct sequence wrote EEPROM after startup.
* Executing the original key scanners across all 131,072 contact subsets per build yielded 16 distinct chord codes in 2016 and 17 in 2017. The added code is A2 (OFF + ANT). The follow-up below tests its page-dependent effects. A missing chord code does not mean a combination is harmless.

Run `python early2k.py DIRECTORY` from this source folder with both original ZIPs in DIRECTORY. This refreshes early2k.json using package-specific test profiles, the two original application images and a virtual EEPROM with operating time initialized to zero. The main trial starts a second pair with retained memory. The marker field reports the observed byte at 00AD. These tests do not establish physical recovery. No firmware is included.

## Continuous output and protection

[Instruction-level results](early2k-protection.json) · [Probe](early_protection.py)

Both packages implement the **three-second** high-output rule in the tested path. The 2016 /15s release-note header conflicts with the executable. CPU1 routines +D2BC (2016) and +DF10 (2017) were run with the transmit flag, eligible page and highest power code. The test advanced their own clock field, with output helpers stubbed. The clock advanced 1,000 counts in 1,000 ms in paired execution. Offsets here are hexadecimal relative to the CPU1 image.

| Internal output reading | Observation |
|---|---|
| 11,999 | No power reduction through 15,001 counts |
| 12,000 | Highest code 2 at 3,000 elapsed counts, MID code 1 at 3,001 |
| 12,000 with MID already selected | The high-power timer did not arm |

This measures a change of requested power level. It is not a three-second forced return to standby. The test checks an internal measurement and cannot establish a physical wattage or how a varying envelope is sampled. The 0x10 indication in the duty test belongs to a separate word from the module-fault mask.

The 2017 firmware adds a high-current, low-forward-output watchdog. Both ADC conversion routines were exercised on all 1,024 inputs. The 2017 branch at +2F24 arms at internal current **120 or higher** and forward reading **below 11** in an eligible transmitting state. Current code 120 first appears at raw ADC 149 in the isolated conversion. It does not represent 120 amperes. The 2016 image lacks this branch. Neither this comparison nor the release notes establish that this was the only overcurrent change.

* The 3,000-count countdown is separate from the output timer. At expiry +2F50 sets mask 20 hex and posts event 1D. The dispatch test produced **POSSIBLE FILTER FAULT**. This message alone cannot identify a damaged filter.
* With a gap starting 100 calls after arming, changing the forward reading from 10 to 11 for 1, 9 or 10 calls still allowed a trip on the original deadline. Gaps of 11 and 12 calls restarted qualification. Screen and TX gating were held constant. This sequence tested actual code from +2EA8 to +2FE0, with the event queue stubbed.
* Both dispatchers first logged SWR, input overdrive, overheating, combiner and possible module faults in that priority order under pairwise injection. The 2017 filter fault ranked behind every one of them. The test records the first logging argument, not subsequent handling of simultaneous alarms. The earlier firmware already contained a module fault path.

## Service and alarm memory

[Page trials](early2k-switch.json) · [Cold restarts](early2k-restarts.json)

On the 2017 image the marker is read into RAM 037C and compared against FF for the display. The main editor stores 01 at EEPROM 00AD through +10650. A second path at +BFF8 writes the RAM copy and the service log operation at +1312C writes FF. The retained-EEPROM tests restarted fresh application contexts, without reusing volatile flags.

| Disposable virtual trial | Byte writes in action | Marker after restart |
|---|---:|---|
| Enter main power editor on a fresh board | 1 | 01, star |
| Enter voltage editor on a separate fresh board | 0 | FF, no star |
| Ordinary TUNE + OPERATE history clear, pre-marked | 141 | 01, star |
| Factory reset, pre-marked | 65,614 | 01, star |
| Extended OFF + ANT log action, pre-marked | 172 | FF, no star |

The extended operation touches 805F–809A as well as history and 004C–00AD. **It can overwrite calibration and is not a selective marker reset.** The factory trial included the full 10000–1FFFF tuning region. On FAN NOISE the same OFF + ANT contacts zeroed four seeded operating-time bytes at 0048–004B and preserved 00AD. On the voltage page the test recorded no writes. The label “config” in the page trial denotes that voltage-page control. The 2016 scanner did not have a separate OFF + ANT event.

## Temporary RX-only switching

[Fixed-policy traces](early2k-fixed.json) · [Menu-save controls](early2k-switch.json) · [Restart trial](early2k-restarts.json)

The fixture used ANT3 for receive only, first with ANT1 for TX and then with ANT1 and ANT2 available. The bus columns in each transition are elapsed simulated ms, CPU1 antenna mask, K_OUT and CPU2 expander 21 hex. In these fixtures masks 0, 3 and 5 represent ANT1, ANT2 and ANT3. Mask zero therefore cannot be interpreted as all RF paths disconnected.

| Trial with two TX choices | 2016 | 2017 |
|---|---|---|
| Initial receive | ANT3 | ANT3 |
| First ANT press | ANT3 | ANT2 |
| PTT asserted | ANT2 | ANT2 |
| PTT released | ANT3 | ANT2 |
| Next ANT press | ANT3 | ANT3 |
| Next PTT asserted | ANT1 | ANT1 |
| PTT released | ANT3 | ANT3 |

In 2017 the first press suspended the RX-only route until the next ANT press in this sequence. PTT release did not restore it. A separate restart after one press restored ANT3. With a single TX choice the same toggle selected ANT1 for receive, then restored ANT3. In 2016 receive stayed on ANT3 after each press. No PTT edge wrote EEPROM. Each accepted ANT press wrote 22 bytes at 8100–8115 on both builds. With two TX choices the 40 m byte at 8105 alternated between 13 and 03 hex. Even a one-choice press issued writes. The temporary override is distinct from the saved TX selection.

In the scripted two-choice trial the 2017 receive mask changed 36 ms after the first press. The preceding RX menu save trial also shows a press during STORING DATA can be missed. These are bus commands in a synthetic rig, without RF or contact timing measurements.

## Startup Lab integration

The [source catalogue](builds-lab.json) retains the original IDs 0–24 and adds 25 for 1K Taurus PK5, 26 for March 2016 PK1 and 27 for October 2017 PK1. [All 28 startup trials](startup-28.csv) passed the checksummed remote LCD, both interrupt streams, active SPI in both directions, SET and no Wrong Firmware screen on the chosen fixtures. The two byte-identical June V3 labels remain separate rows.

Launch the source panel with the extracted package. Fresh PK5 launch seeds only virtual identity 100 decimal. Installing into a running board preserves its existing EEPROM, including an incompatible identity. Explicit blank restart remains blank. Neither changes the source package. The three added builds have panel, keypad, bus and virtual installation support. PA and heat models and the calibration inspector require separate verified maps and are unavailable for these builds. Prior 25-build studies retain their original scope. No released ZIP or Menu Lab catalogue is changed here.

Run in Startup Lab with private files. The archive directory contains each original ZIP and a matching subfolder holding its extracted PK1. The scripts write their named reports locally. The last command needs only the bundled results.

~~~powershell
$older = "path/to/2K-FA-2016-2017"
$pk5 = "path/to/08_06_26_A_T.pk5"
$march = "$older/16_03_16_A_3s/16_03_16_A_3s.pk1"
$oct = "$older/11_10_17_C_3s/11_10_17_C_3s.pk1"
python early_protection.py $older
python early_switch.py $older
python early_switch.py $older --fixed
python early_restarts.py $oct
python test_additions.py $pk5 $march $oct
python startup_28.py MENU_LAB_DIRECTORY $pk5 $march $oct
python verify_additions.py
~~~
