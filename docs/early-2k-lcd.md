# LCD-only settings on early Expert 2K-FA amplifiers

Seven early releases answered the remote LCD command in Startup Lab but gave no STATUS replies. SPE-dash can now read and restore their settings over the existing serial connection. Use a client and server built from this revision. The downloadable menu list alone cannot add this transport to older releases.

## Using it

1. Connect to the amplifier as usual. Select **LAB** for a local Startup Lab session. Put the amplifier in Standby and leave the transmitter idle.
2. Wait for **LCD ONLY**. The connection check requires two separate checksummed standby screens. The dashboard continues checking for STATUS and resumes the normal display when it returns.
3. Open **Amp settings**, choose **Read settings**, and save a backup before making changes. Check SYSTEM INFO, both inputs and the antenna table. The March 2013 table must include 60 m.
4. Keep other controllers and the front panel idle throughout the operation. After restoring a backup, read settings again and compare. An interrupted restore may have saved earlier pages. Reconnect and read the actual configuration before retrying.

**LCD ONLY is a settings connection.** Live RF meters, alarm telemetry and normal operating keys remain unavailable. A standby screen cannot prove absence of RF. Do not transmit during menu operations. The power-supply fan options are **Normal** and **Quiet**. Preserve the original value. The amplifier labels Quiet for SSB only. Earlier backups with an empty fan page leave the fan setting unchanged.

## Qualified menu layouts

| SYSTEM INFO release | Package filename | Profile |
|---|---|---|
| 14_10_11_D | 14_10_11_D.pk1 | 24 |
| 12_05_12_G | 12_05_12_G.pk1 | 24 |
| 12_05_12_I | 120512_I.pk1 | 24 |
| 12_05_12_Jq | 120512_Jq.pk1 | 24 |
| 10_11_12_B | 10_11_12_B.pk1 | 24 |
| 23_11_12_H | 231112_H.pk1 | 24 |
| 19_03_13_R | 19_03_13_R.pk1 | 44 |

The [downloadable entries](../core/menu-libs/cleared.json) name the six releases that use the May 2011 menu library. Each input has 30 antenna slots. March 2013 has a [dedicated library](../core/menu-libs/44.json) with 33 slots per input. Do not substitute profile 24 for that release. The May 2011 reference itself was not part of this seven-release qualification.

## What we tested

The development server used the normal settings API over LAB2 loopback. All seven stock CPU pairs passed the six-page survey. We backed up both inputs, changed the two CAT selections, fan mode and an antenna assignment on each input, then read back, restored the original backup and compared again. The March trial included 60 m. The CAT sample used NONE and ICOM ALL at 9600 baud. A further two randomized trials per release changed four antenna assignments and the fan byte on disposable boards. Fresh reads after a cold restart verified the recovered settings.

The browser showed **LCD ONLY** for the seven early builds and **ONLINE** for the August 2020 D control. A settings request following a switch to Operate on March 2013 R was refused before a menu key was sent. The server checks a fresh settled standby frame at the start of the job and reads SYSTEM INFO again. It never manufactures STATUS data. Some CAT saves finish before the intermediate screen is visible. The engine verifies the selected input through the CAT report before continuing.

All results are from the [Startup Lab simulator](https://github.com/danweecc/SPE-Startup-Lab/tree/main/hardware/early-2k). They do not validate physical amplifiers, every radio option or byte-exact EEPROM recovery. A settings backup omits calibration, ATU memories and unrelated EEPROM bytes. Keep an independent full virtual EEPROM backup for firmware comparisons.
