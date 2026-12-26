# Technical ALARMS LOG in Startup Lab 0.14.1

## Try it on a disposable virtual board

1. Wait for STANDBY with simulated PTT released. In **Inputs → Alarm log**, select **Arm in standby** if enabled. This holds POWER and C− together. Wait for the key to release. On ten builds this step is unnecessary. Two legacy builds have no technical log.
2. On the main panel press SET, select ALARMS LOG with the arrows and press SET. Wait for the LCD to finish painting.
3. Press DISPLAY once. Keep the simulation running until the header reads **OP Time**. Press DISPLAY again for the ordinary log. SET leaves the log. Startup Lab automatically holds DISPLAY and releases it. Wait for release before pressing another key.
4. If the log is empty, **Show 10 slots** in Inputs can exercise the layout from the ordinary log page on a disposable board. It holds DISPLAY and L+ simultaneously. Wait for release before pressing DISPLAY. The action changes the in-memory record count and can expose erased data. It does not recover history. Discard that virtual session afterwards.

**Do not use real RF, induce alarms on equipment or use maintenance shortcuts to test this feature.** A blank EEPROM can show 1193046:28:15 because an erased 32-bit seconds counter reads as 4294967295. Empty records can show GENERAL FAILURE or implausible times. The illustrated [paired captures](UNDOCUMENTED.md#technical-records) use a firmware-recorded simulated alarm and a zeroed virtual operating-time counter.

## What went wrong

Menu Lab supplies decoded events to the application. Startup Lab closes virtual key contacts and runs the scanner. The original DISPLAY press lasted 125 model ticks even when the firmware requested a long hold. Waiting longer after release never supplied the missing contact time.

In 08_06_26_A_V3.pk2 the log renderer stores 1 at CPU1 RAM 0x02B5 at +11F68. Offsets are relative to 0x9D000000. At +4B88 the scanner reads this flag. Bit zero changes DISPLAY from 0x0C to 0x4C. The upper bits select the 500-count path at +4CE4. After debounce and countdown the key event is 0x10C. The short-tap trace showed the page at 0x13, access flag 0x03A4 set and no DISPLAY event. CAT events still worked. The handler at +12044 checks access and toggles RAM 0x0306 at +12058. The renderer selects +11ABC for technical rows or +1184C for normal rows. The original renderer is unchanged.

Startup Lab reads the scanner instruction sequence once per CPU1 image and consults the live flag when pressing DISPLAY. The hold includes extra time for debounce. There is no forced key event, page change or edit to the guest code for this fix. Scripts can request the old short press explicitly with **rig.press(12, hold=125)**. These timings are simulator ticks, not measured physical hold times.

| Extended log builds | Scanner code | Countdown | Virtual hold | Result |
|---|---|---:|---:|---|
| 19 other supported builds | 0x4C | 500 | 650 | Entered and returned |
| July 2018 1.3K and August 2020 A/D and June 2026 2K | 0x8C | 1000 | 1150 | Entered and returned |
| October 2015 1.3K and May 2011 2K | Legacy handler | — | 650 | No technical view |

All 23 extended builds ignored the original short DISPLAY tap. A separate uniform 650-tick trial reached 19 of them. The four longer-hold builds stayed on the ordinary screen until retested with 1150 ticks. Thirteen builds also require the standby arming step. See [per-build requirements](keys-builds.csv).

## Reproduction

[25 paired runs](alarm-auto.jsonl) · [Three simulated drive faults](alarm-faultlog.jsonl). Each step contains its label, time, LCD rows and cumulative EEPROM store count. The store counter is reset after entering the normal log. The simulated fault itself may write history. No additional stores were observed during the view tests. The two legacy trials did not attempt a return toggle.

Run these commands from Startup Lab with a local Menu Lab folder containing the first 25 matching packages. Use new output directories. The fault option tests three builds with a simulated comparator signal and no forced slot count. The panel test uses a private June V3 PK2.

~~~powershell
python alarm_trials.py ../menu-lab private/log
python alarm_trials.py ../menu-lab private/fault --fault
python test_alarm_panel.py private/08_06_26_A_V3.pk2
~~~

Run **python alarm_trials.py --verify** to check the bundled traces without firmware.
