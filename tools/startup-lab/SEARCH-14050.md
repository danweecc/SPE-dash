# Why 14.050 MHz takes 625 relay commands

[Native LCD benchmarks on four CPUs, distributed testing, ATU replay and analog trips](LCD-FLEET.md)

[Native I/O and worker benchmarks, the 2011 ATU round limit and alarm controls](IO-AND-TUNING.md)

[Full trace](search-14050.csv) · [28-build replay](search-paths.csv) · [Search comparison](search-comparison.csv) · [Paired RF setup](PAIRED-ATU.md)

**Simulation only.** The input is the measured TR0003 point 82.81448 + j27.41153 Ω. The experiment runs two original applications, synthetic detectors, a nominal switched network, 10 W of virtual drive and seeded virtual memory. A transition means one change of the decoded L, C, C_IN, C_OUT tuple at the 0.5 ms observation boundary. Neither physical relay travel nor RF safety is inferred.

![A repeated sweep across a flat region on both capacitor settings](search-14050.png)

## Why the search repeats

The input mismatch is 1.9209. In the June 2026 V3 PK2 run, adding one L unit at C=0 makes the firmware reading rise from 1.92 to 2.00. It returns to L=0. Increasing C then improves the reading until **all 17 settings from C=8 through C=24 read 1.84**. The reflected detector and firmware have finite resolution. The local comparator also truncates SWR hundredths divided by three. Equal scores allow further motion. In this case even the raw readings tie.

At C=25 the reading rises to 1.87 (score 62 versus 61). The firmware reverses, travels back across the entire flat region, sees 1.87 at C=7, and returns to C=8. Each subsequent L trial from there makes things worse. A new round begins anyway. Testing one axis at a time misses combinations with both L and C larger. With L=0 the two placements are electrically equivalent in this ideal network.

| Phase | Commands | What changed |
|---|---:|---|
| Side 1, first round | 1–46 | Two L moves and 44 C moves |
| Side 1, seven repeats | 47–312 | 38 changes per round, 1.880 s each |
| Change sides at 15.941 s | 313 | C returns to zero and the routing bits exchange levels |
| Side 0, first round | 314–359 | C before L on this side |
| Side 0, seven repeats | 360–625 | 38 changes per round again |

The 14 repeated rounds account for **532 of 625 transitions**. The steady C path is 8 → 25 → 7 → 8, comprising 36 moves. L goes 0 → 1 → 0. There are 55 distinct commanded tuples and 1,217 individual bit changes. The narrower set of distinct tuples reflects which starting L trials occurred on each side.

## Why it ends

At 15.940 s state 8 has counted eight complete rounds. At 15.941 s the first endpoint is retained and side 0 begins. At 31.263 s the last L probe is backed out. At 31.310 s state 7 is reached, at 31.357 s state 8 sees eight rounds and at 31.358 s state 9 accepts the second endpoint. **Both endpoint readings are 184.** Only a strictly lower first endpoint restores it. Neither the below-1.02 shortcut nor the low-input retry limit ended this run. There is no 30-second cutoff in this sequence.

The selected L=0, C=8, side=0 gave modeled SWR 1.8597. The lowest instantaneous value observed was 1.8378. State 9 caused three virtual writes at 0x104DE–0x104E0 for this fixture. For other stop paths see the [firmware analysis](../../docs/swr-atu/ATU-report.md).

June CPU1 offsets from 0x9D000000 include measurement 0xCC18, comparison 0xCE4C, round increment and limit 0xD860–0xD870, first endpoint 0xD894 and second comparison 0xD920. With GP 0xA0008170, RAM offsets 0x316, 0x3D8, 0x3DF and 0x3E0 hold ratio, first endpoint, pass index and completed rounds. The trace logs changes during forward RF. Filter event=move to count transitions. Status rows show state and score changes without a new command. The plant samples RAM before the new bus command takes effect, so the reading on a move usually belongs to the preceding code. Use the bus columns for the ordered commands.

## Cross-build results

All 27 later builds issued the same ordered list including the starting tuple, verified by hashing the sequence without timestamps. They finished in 31.353–31.381 simulated seconds after PTT. The 2011 2K-FA run used PTT first, four rounds per side, 321 transitions, 625 bit changes, and 15.6425 s from the second control (add 300 ms from PTT). All 28 selected 0/8/0 and issued three writes. The 2011 record begins at 0x104DB and PK5 at 0x1051A. Times include simulated scheduling. This establishes equivalence for one stimulus only.

## Where the capacitor goes

The [2011 2K-FA schematic](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf) supports the existing **side 0 at source** default. The contact interpretation below is inferred from the drawing, without a live continuity check.

* PDF p. 6 shows U3 MCP23017 address 0x21. GPB0 is C_IN and GPB1 is C_OUT. Pages 11–12 trace C_IN via R20/ISO20 and K24A, C_OUT via R23/ISO23 and K25A.
* Page 10, SCE-PE000081 M1 sheet 2, shows one capacitor bus. K24B connects it before L1–L7 at RF_3. K25B connects it after the inductors ahead of the SWR meter. On both selectors pin 4 is common, pin 5 is tied back to common and pin 3 goes to the RF node. Pin 3 is the resting path as drawn, consistent with the inductor shorts and ANT1 default. Energizing a selector opens that end. The signal name alone can therefore be misleading.
* All 28 runs showed the same settled control levels. Side 0 produces GPB0/GPB1 = 0/1, leaving K24 on the source. Side 1 produces 1/0, leaving K25 on the load. The CSV encodes these triples as 001 and 110. The command evidence is shared across models. Smaller-board wiring and component values remain unverified. Keep the alternate placement available. This L=0 result cannot discriminate placement by itself.
* The [older 1K-FA drawing](https://ok1hra.nagano.cz/Expert_Schematic_diagramsII.pdf) on PDF p. 24 instead shows separate L_IN and L_OUT groups, intermediate C_OUT and separate C_IN positions including unpopulated components. Its topology cannot be assumed identical.

## C experiment

The [host C search](tuner_search.c) receives only frequency and reflected ADC counts at constant forward drive. It has no knowledge of load impedance. It probes axial and diagonal changes, reduces spacing, remembers each measured tuple, accepts strict improvements and retains the best reading globally. It caps fresh probes at 112, stops early at reverse count ≤1 and handles negative detector returns as aborts. Cached measurements assume a stationary load and constant power.

The [comparison](compare_search.py) preserves the June application's admission decisions. Of 65 frequencies, 47 were refused in both orientations. Those 94 rows are excluded. The other 18 were compared twice using the same synthetic network and 10 W detector. The two long runs use the completed extended results. Every C winner was then [recalled](test_search_recall.py) through the original paired application's virtual memory and checked against I2C commands and modeled SWR.

| Metric across 36 admitted comparisons | SPE | C search |
|---|---:|---:|
| Mean modeled final SWR | 1.354 | 1.030 |
| Command changes | 7,608 | 2,408 |
| Changed control bits | 13,219 | 6,584 |
| 14.050 MHz, side 0 at source | 1.8597 | 1.0421 |
| 14.050 MHz command changes | 625 | 77 |

C improved 20 results, tied 12 and worsened four by at most 0.0012 using recorded precision. It used more commands in three runs and more bit changes in six. At 14.050 MHz its selection was L=10, C=60, capacitor at the load. It used 77 probes and one return to the winner. At 47 ms per position that budgets 3.666 s. This is an estimate for measurement windows alone. It excludes admission, switching interlocks, actual settling, communications and save. The host program neither runs as PIC32 firmware nor models all forbidden intermediate codes, changing loads or protection. It is unsuitable for driving physical relays.

## Reproduce locally

Use the [native setup and private packages](RF-PERFORMANCE.md#regression-suite) and TR0003 sweep. Run in this folder. Use new output filenames. The plot reads search-14050.csv. The example uses Windows GCC and a pre-existing c-lab/build folder.

~~~powershell
python trace_14050.py $fw new-trace.csv
python search_builds.py $menuLab $pk5 $pk2016 $pk2017 new-paths.csv
python plot_search.py
gcc -std=c11 -Wall -Wextra -Werror -O2 -shared tuner_search.c -o c-lab/build/tuner_search.dll
python compare_search.py c-lab/build/tuner_search.dll $sweep new-comparison.csv
python test_search_recall.py $fw $sweep new-comparison.csv
~~~

The trace scripts use the one measured complex impedance embedded in search_builds.py. The C comparison checks the private sweep against the recorded input values. Plotting requires matplotlib.

## Why retuning the same memory can still take seconds

[23 virtual retunes](retune.csv) using the June V3 application and the measured loads. Run from this directory with the original TR0003 sweep and a new output filename.

~~~powershell
python retune.py $fw $sweep repeat.csv
~~~

Each case restores a single previous result to the matching virtual EEPROM record in a fresh fixture. The runner checks the initial L, C and side after CI-V selection. This isolates the starting memory from previous changes in heat or other state. The original comparison used the standard seeded fixture, which already contains two 40 m records. It was not a fully erased amplifier.

At 10 W all 18 admitted source-default points finished at the same modeled SWR as before. Five took 0.571–0.712 s with no command changes. The other 13 took 8.798–30.982 s. Two were slightly slower than the original run, at 7.032 and 24.954 MHz. A stored result helps most when the internal reading meets the early exit condition below 1.02. For example, 7.148 MHz took 0.571 s with no moves while 7.206 MHz took 10.396 s and 188 moves. The model's unrounded SWR is distinct from the firmware's quantized reading.

At 14.050 MHz, starting from either side at L=0 C=8 took 30.982 s, 617 changes and three write requests. Only the side bit changed in memory. Starting from the C prototype's L=10 C=60 side=1 match still took 20.830 s and 410 changes to return to 1.0421 with no net byte change. At a fixed L=0 C=8 side=0 seed, changing only simulated input from 5 to 10, 15 and 20 W gave 26.658, 30.982, 32.486 and 32.486 s. The ideal network is unchanged. Integer detector readings change the number of steps before reversal. These are sensitivity tests of a synthetic detector, not suggested operating powers.

## Should fine tuning take longer?

[Fine search data](fine-search.csv) and [offline experiment](fine_search.py). With NumPy installed and the C library above, run the following.

~~~powershell
python fine_search.py c-lab/build/tuner_search.dll $sweep new-fine.csv
~~~

At fixed 10 W, replay the C search at 18 admitted frequencies in both orientations. Expand a square on its winning side out to four code steps in each axis. Skip previously sampled settings and keep only strictly better reverse ADC scores. Compare separately with the exact minimum modeled SWR among 128 × 1024 × 2 combinations per frequency. This mathematical bound ignores code availability, nonlinearities and parasitics. The C search cannot see the impedance or this bound.

The extra square scan averaged 62.5 new probes, or 2.94 s of nominal 47 ms windows, without improving any detector score. At 17 of 18 frequencies the original score already matched the score at the exact modeled minimum. At 14.050 MHz, C=60 and C=61 at L=10 on the load side give 1.0421 and 1.03335 respectively, both reading three reverse counts. Waiting longer with a stationary, noiseless integer detector supplies no extra information.

At 24.896 MHz, an exploratory alternative tried L ±1 combined with C ±8 or ±6 when the original reverse count exceeded four. After excluding known settings this used six extra probes per orientation and improved modeled SWR from 1.0812 to 1.0617 (six to five counts). The minimum was 1.05977. The step choices were made after inspecting this example and need independent validation. These 282 ms cover probe windows alone. Neither this pass nor any change to settling time is enabled in the C tuner. Physical settling and noisy readings require separate tests.

[Detector timing, noisy paired replays and adaptive C refinement](DETECTOR.md)
