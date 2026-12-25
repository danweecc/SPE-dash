# SPE Expert SWR protection and antenna tuning

These offline tests cover 13 profiles for the 1.3K-FA, seven for the 1.5K-FA,
one Taurus and four 2K-FA profiles. The [firmware matrix](matrix.csv) identifies
the files by name and SHA-256. Two June 2026 profiles share an image. The
original 1K-FA has no firmware in this study.

[ATU hysteresis and save destinations](hold/README.md) compares fresh CAT lookup with RF counter history across all 25 profiles, plus a separate 1K Taurus reference.

## ATU tuning cycle and termination

The automatic tuner checks the antenna and input conditions, then tries successive
L and C settings. It can accept a very low SWR early. Otherwise it explores both
capacitor configurations and compares their endpoints. It can pass over a better
intermediate setting. A completed search can therefore replace an earlier match
even if the new SWR is worse.

| What happened? | What happens to the match? |
|---|---|
| Automatic tuning finishes normally | The selected result replaces the stored match. |
| Excessive antenna SWR at entry, bypass at entry or sustained loss of input during the search | The normal failure path requests a reload of the stored match. |
| The operator cancels | The June V3 key path stops tuning. Immediate restoration of the relays is unconfirmed. |
| Manual L± or C± adjustment | Changes the working match. The saved record is unchanged. |
| Accepted TUNE/SAVE on the manual page | Replaces the same record an automatic tune would write. |
| DISPLAY exits manual tuning without SAVE | Requests a reload and leaves the saved record intact. |

Read the [full tuning cycle and exit table](ATU-report.md), including
[loss of input RF](ATU-report.md#rf-loss-is-tolerated-briefly),
[how the tuner selects a match](ATU-report.md#how-the-winner-is-chosen) and
[why tuning can run for minutes](ATU-report.md#why-a-cycle-can-look-endless).
An internal event number in these reports is not a serial command.

## Manual tuning and the current match

[Manual tuning and bypass](Manual-and-bypass.md) shows the EEPROM writer calls
for a manual save and an automatic completion. A saved manual match remains in
use for that antenna, tuning sub-band and bank or input until another save
replaces it. The report also covers the 2011 2K-FA save exception and a
simulated change of TX input that stalled the search.

## SWR warnings and STANDBY

The [protection report](SWR-report.md) distinguishes SWR ATU from SWR ANT,
the 1.70 warning from the faster beep at 1.80, and both from the paths that
take the amplifier out of OPERATE. The four 2K-FA profiles differ from the
smaller units. Firmware countdowns are not safe RF exposure limits.

## Reproduce the evidence

Use a disposable copy of this directory. The scripts overwrite their CSV outputs.
Supply [Menu Lab](../../tools/menu-lab/) v1.3.0 with the original 25 matching
images in manifest order, Python and Unicorn. Keep assertions enabled.
From this directory, with the lab in its repository location, run

```sh
python trace.py ../../tools/menu-lab
python atu.py ../../tools/menu-lab
python exits.py ../../tools/menu-lab
python bypass_manual.py ../../tools/menu-lab
```

The first script generates [tuning.csv](tuning.csv), used by the others.
See [search trials](atu-cases.csv), [exit events](exits.csv),
[manual writes](manual.csv), [bypass trials](bypass.csv) and
[protection paths](timers.csv). The reports explain the other tables.
The matrix is a separate summary. No firmware is distributed here.

The replays run selected firmware routines with simulated inputs and intercepted
peripheral calls. They establish software behavior under those conditions.
They cannot confirm physical relay positions, EEPROM retention, analog trip
thresholds or which transitions external hardware permits. No RF was transmitted.
