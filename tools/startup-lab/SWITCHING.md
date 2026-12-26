# RG14, bias requests and warning timing

[RF, filter, antenna and ATU switching times](SWITCH-TIMING.md) · [Offline timeline](switch-timeline.html)

**Scope** — 25 packages, 50 application images. These are firmware writes and offline observations. A pin change cannot establish RF suppression, contact position or drain current. The 2K reference drawings identify CPU1 RF1 as active-low /BIAS. Its interpretation on smaller units is a working hypothesis. Keep real amplifier tests within the [owner guidance](GUIDE.md#what-owners-can-compare-on-their-own-amplifier).

## RG14 has several roles

The September 2021 1.5K firmware is the clearest example of a timed RG14 switching output. The November 2021 1.3K firmware uses it in BIAS CHECK. The evidence does not identify a common physical destination. Package dates bound the observations. Missing releases could contain other variants.

| CPU1 build group | Count | Direction and latch | Evidence beyond initialization |
|---|---:|---|---|
| All four 2K, 2015 and 2018 1.3K, September 2020 1.3K, July 2019 1.5K | 8 | TRISGCLR excludes bit 14 | No dedicated operation identified |
| December 2020 and March 2021 1.3K | 2 | Output, starts high | Timed path with RC3 and RF1, described below |
| May, July and October 2021 1.5K | 3 | Output, starts high | No later dedicated write identified |
| September 2021 1.5K | 1 | Output, starts high | Low pulse during switching |
| November 2021 B and C 1.3K | 2 | Output, starts low | BIAS CHECK and timeout |
| September 2022 and later 1.3K, January 2024 and June 2026 1.5K, Taurus | 9 | Output, starts low | No later dedicated write identified. RA7 pulses in this group. |

[All sites by image](rg14.csv) · [Direct PORTG register candidates](portg.csv) · [Isolated conditions](isolated.csv). Offsets refer to each image at 0x9D000000. The scan follows nearby register definitions for direct register accesses and checks changes in paired runs. It cannot exclude computed addresses, peripheral overrides or unavailable boot code. Four CPU2 2K sites marked unresolved OR an unsigned byte into LATG after clearing bits 0–1. That byte cannot set bit 14. No independent CPU2 RG14 change was found. A BIAS CHECK string alone says nothing about the wiring.

### Early 1.3K

December sets RG14 at +A91C and March clears it at +AAA8 after initial setup. The helpers at +F4BC and +F704 set RG14 and arm RAM 0x2B3, optionally wait, then set RF1 high. Both a switching path and the warning path call them. March also sets RG14 and rearms at +F91C/+F92C during warning handling.

Both call the poller at +2DD8. In idle phase it needs RAM 0x37B (March 0x37C), the armed byte and RC3 high. It records a tick and advances phase. The next phase clears RG14 at +BAEC or +BC7C after leaving the inclusive start through start+2 interval. It does not continuously retest RC3. In 32 isolated combinations only those with all three inputs true cleared at +3 ticks. The BIAS CHECK display flag 0x375 made no difference to that poll. It separately gates the switching caller. In the standard paired runs the RC3-dependent clear was not observed. This is a conditional path, not proof that the board always supplies those levels.

### 1.5K revision change

28_09_21_A_V3.pk3 writes RG14 low at +2BC4, raises it at +2C84 and posts event 3 after 20 countdown calls. Isolated requests 1 and 2 held it low for 30 and 160 calls with either value of the BIAS CHECK display flag. In the paired 7140 → 14200 kHz run it was low from 184.5 to 264.5 ms. RF1 was high from 208.5 to 269.5 ms. In 18_10_21_B_V3.pk3 RG14 stayed high and RF1 itself was high from 184.5 to 264.5 ms. This makes RG14 a plausible earlier experiment in sequencing. A shared electrical net with RA7 remains unproven.

### November 2021 1.3K

In B and C the BIAS CHECK helper at +13488 sets RG14 at +134A4 while requesting bias and clears it at +134C8 when withdrawing the request. The timeout clears it at +3800. The [September 2022 comparison](studies/study22.md) shows the RF1 action continuing without those RG14 writes. Keep RA7, RF1 and RG14 separate in a board model.

## Warning dispatch can lag fault detection

On 21_09_22_A_V3.pk2 the SWR pin was asserted at 105 ms after the frequency step. Seven prior drive intervals (420, 500, 600, 700, 800, 900, 1000 ms) reached +106A0 at 125.5 ms. With 1050 ms of prior drive that happened at 198.5 ms. This is timing sensitivity in one fixture. It does not imply a threshold at 1050 ms.

| RAM or latch observation | 420 ms prior | 1050 ms prior |
|---|---:|---:|
| First sample with fault mask bit 0 at 0x3D8 | 126 ms | 126 ms |
| Queue read/write indices at 0x204/205 then | 10/10 | 38/39 |
| First sample with inhibit at 0x3A0 | 126 ms | 199 ms |
| RF1 requests bias again during step | No | 166 ms |
| Warning handler withdraws that request | Already withdrawn | 207.5 ms |

The interrupt path sets the mask and posts event 0x15 at +32C4/+32C8. The 64-entry circular queue starts at RAM 0x508. The late trace had equal indices 38/38 at 125.5 ms. At 198.5 ms they were 38/45. The reader then advanced to 39. During the delay, CPU1 repeatedly sampled in the display path around +4D4C through +4E1C, with stack evidence for +19BC8 → +61CC and +6258 → +5824. The warning path reached +19728 → +10668 and set the inhibit at +106A0. The foreground display work is consistent with delayed queue service. The trace shows no need to posit a different comparator threshold. PC hooks are timestamped at slice start, RAM at slice boundaries. The modeled delay depends on execution budgets and peripheral timing.

[Eight timings](queue25.jsonl) · [Two RAM and program counter traces](dispatch25.jsonl). Queue conclusions use RAM samples because hooks on previously translated routines may miss events.

## Deferred bias after release

[125 trials](switching.csv) · [Raw virtual events](guard25.jsonl). Each build ran a control and four disturbances. The fixture selects a representative identity, usually the highest tested series, with synthetic EEPROM, CAT NONE, MID and 1050 ms at 7140 kHz. At time zero it moves to 14200 kHz under simulated PTT. Eight ms after the first sampled RF1 high, it applies a 1200 ms SWR input, drive input, AN5 heat step or interprocessor link interruption. At 1800 ms the fixture removes PTT and drive. At 2700 ms it presses DISPLAY and observes a further 1200 ms after the press.

**Only two builds showed a fresh RF1 falling edge after PTT release.** Both used the representative Third Series selector 33. In all six cases RF1 fell at +16498 and rose 8.5 simulated ms later at +105C4. These are output latch requests. No RF was being supplied at the time. The fixture cannot establish gate voltage, current or RF output.

| 1.3K package | SWR | Overdrive | Heat | Control or link loss |
|---|---:|---:|---:|---|
| 09_11_21_B_V3.pk2 | 3260.5 ms | 3260.5 ms | 3231.5 ms | None |
| 09_11_21_C_V3.pk2 | 3060.5 ms | 3060.5 ms | 3031.5 ms | None |

Times are relative to the band step. Earlier [caller analysis](studies/study22.md) ties the C-build behavior to deferred state 3. The B build shares the output sites but recovers 200 ms later. A possible design precaution for independent firmware is to recheck PTT, faults and switch completion immediately before honoring a deferred bias request. Test that invariant after acknowledgement and when scheduled events overlap.

No other case showed the same post-release edge in the observation window. This says nothing about all timings or identities. At 1800 ms the LCD contained WARNING in 21 SWR trials and 23 each for drive and heat. September and December 2020 were already displaying standby for all three. The two oldest 1.3K builds still showed a meter screen for the SWR stimulus. Link interruption produced no WARNING at that sample. A missing warning screen cannot exclude a transient, another protective path or an unmodeled input. The digital comparator stimuli and synthetic heat do not measure real thresholds.

## Reproduce

Run **python verify_switching.py** without firmware to regenerate switching.csv from the supplied traces. The edge columns use time=level@PC after masking out unrelated bits. RG14 includes startup, so negative times precede the band step. The stage row field is unused. For a full rerun, work on a disposable copy of both tools with the first 25 matching images supplied privately under Menu Lab's firmware directory. The following scripts overwrite local evidence and the paired trials can take many minutes. The acquisition scripts use multiple processes.

~~~powershell
python rg14.py ../menu-lab
python rg_replay.py ../menu-lab
python guard25.py ../menu-lab
python queue25.py ../menu-lab
python dispatch25.py ../menu-lab
python verify_switching.py
~~~

These trials inject detector and counter inputs directly. They do not depend on the optional [radio feedback model](GUIDE.md#compare-radio-feedback-entirely-offline).
