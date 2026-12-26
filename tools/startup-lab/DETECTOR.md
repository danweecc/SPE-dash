# Detector settling and timed fine tuning

**Simulator only.** No hardware, transmitter, firmware upload or real EEPROM is involved. A simulated measurement window does not qualify a physical relay or establish a safe switching time.

[28 CPU1 applications](detector-audit.csv) · [Original paired firmware runs](paired-repeat.csv) · [C comparison by workload](detector-windows.csv) · [Earlier search](SEARCH-14050.md)

## Try the detector on the panel

Open **RF & I/O**, choose a **Detector** next to ALC, then Apply. Follow the [RF bench guide](BENCH.md) to connect a virtual load. Apply may send virtual CI-V if enabled. Ideal retains the previous instantaneous detector. The other three options affect the tuner-input PD1 and PR1 readings only. The separate antenna detector and analogue trip equations are unchanged. The original PIC32 applications continue to run their own algorithm. The experimental C fine pass runs separately on the host.

| Profile | Independent ADC noise, standard deviation in counts | Common amplitude fluctuation | Time constant multiplier |
|---|---:|---:|---:|
| quiet | 0 | 0 | 1 |
| nominal | 0.55 | 1.5% | 1 |
| stress | 1.25 | 5% | 10 |

The profile names describe test assumptions. None are calibrated against an amplifier. Changing profile resets the filter and random sequence. Applying the same profile preserves history. Disk snapshots preserve the active detector state. For a controlled comparison use the script below, which sets the same virtual memories and drive before each run.

## What the application measures

The [static audit](detector_audit.py) checks a unique pair of calls with AN0 and AN1 arguments, the countdown comparison with 33 and two shifts by five in each application. On June 2026 V3 CPU1, offsets from 0x9D000000 are as follows.

* 0x47C8–0x4830 selects AD1CHS, starts sampling, polls DONE and reads ADC1BUF0. Each call returns one conversion.
* 0xCC18 decrements the remaining calls. At 0xCD28–0xCD5C remaining counts 32 through 1 add one forward and one reverse sample to separate accumulators. On the zero call, 0xCC44 and 0xCC58 shift the sums right five bits, losing fractional averages. At 0xCCBC–0xCCC8 integer arithmetic divides 100 times the sum by the difference. A nonpositive denominator saturates the indication. At 0xCCFC a 1.00 reading can request confirmation.
* The typical 47 calls comprise 14 discarded calls, 32 sampled calls and a decision call. The 2011 2K uses 42 calls. At the simulated 1 ms cadence the first accepted sample is around 15 or 10 ms respectively. Minimum usable scaled forward is 26 on the 22 smaller packages and 21 on the six 2K packages. The older 2K scaling differs. See [termination behavior](../../docs/swr-atu/ATU-report.md).

## What the schematic supports

On the [2011 2K-FA drawings](https://speexpertamps.groups.io/g/main/attachment/18266/0/Expert+Exhibit+2K-FA_+Schematics.pdf), PDF page 33 shows the 1N34 pair, 220 pF detector capacitors, 1.87 kΩ series resistors, 10 nF shunts and tapped divider outputs with 1 nF each. Page 18 shows the 100 kΩ loads, 10 nF C72/C71 and U33/U32 buffers feeding AN0/AN1. Page 15 adds 10 nF C3 on PD1. The separate PEP hold capacitor is behind a buffer. Its long decay does not describe the raw ATU measurement.

The audit solves the passive nodal RC network with the diode node ideally clamped on recharge or open during decay. It includes the tap resistance on each side of the 5 kΩ trim. At the two ends and midpoint of travel the slowest poles span these approximate values.

| Channel | Driven | Decay | Midpoint used, rise / fall |
|---|---:|---:|---:|
| PD1 | 123–173 µs | 463–515 µs | 151 / 486 µs |
| PR1 | 59–74 µs | 297–330 µs | 69 / 312 µs |

These are small-signal approximations. The model leaves out diode conduction details, uncertain fitted modifications, coupling capacitors at RF, other active loading and real transceiver dynamics. Other models' circuitry remains unverified. The passive poles alone give little reason to extend the blanking interval. They say nothing definitive about relay motion or ALC recovery.

[Detector code](detector.py) uses one dominant exponential per direction, correlated drive fluctuation with a 6 ms time constant, independent Gaussian noise and 10-bit clipping. It retains the existing illustrative 50 counts per square root watt gain. It rounds each channel separately. Ideal mode historically rounds forward before deriving reverse, so quiet is a different numerical model even without noise.

## Original SPE firmware sensitivity

The [paired test](paired_detector.py) runs the original June V3 pair at 10 simulated watts. At 14.050 MHz the earlier Ideal run took 31.358 s. Quiet took 29.948 s. With nominal settings and only the deterministic noise start changed (701–712), 12 runs took 8.939–13.780 s and ended between 1.0421 and 1.8447 modeled SWR. All reached state 9. Fluctuations can break a run of equal scores and change the route through the L/C search. A shorter search can end at a worse match. This sensitivity also limits confidence in the earlier ideal results as predictions for hardware.

## C fine pass

The [host C routine](tuner_search.c) exposes refine separately from tune. Every comparison starts from the same completed coarse search for that load and noise sequence. The [bench](timed_search.py) holds the old load for 5 ms after a command and ignores the first 15 ms of every window including that hold. It samples every millisecond thereafter. The 47 ms coarse pass uses rounded mean reverse counts at fixed drive. The fine pass scales the ratio of accumulated reverse and forward sums by 100000 and checks the disagreement of two halves. This preserves sub-count information when samples vary. It cannot resolve identical integer samples.

The fine pass skips exploration for an already low reflection ratio, probes unequal combined steps for larger errors and tries adjacent settings. It requires improvement beyond a margin based on half-window disagreement. It remeasures the winner and returns to the starting point if the improvement fails confirmation. An invalid callback or inadequate forward reading aborts the pass. The caller remains responsible for handling aborts. An abort does not command a rollback. The optional adaptive timing mode (ms=0) starts with 75 ms and repeats once if the split readings differ by more than 0.0018 in reflection ratio and budget permits. The 5 s limit applies only to refinement. There is no flashable application or physical interlock implementation here.

Each policy saw 2,148 matched cases. These include 512 synthetic loads across nine HF frequencies under each of three profiles, with reflection coefficients sampled uniformly by area inside radius 0.55. The measured subset uses 18 previously admitted TR0003 points in both placements once under quiet conditions and eight noise sequences each under nominal and stress conditions. These repeated observations share loads and are not independent antennas. Synthetic cases test search behavior without reproducing firmware admission. The comparison uses final unrounded-network SWR reported to six decimals against the same coarse winner. Any difference at that precision counts, however small.

| Fine window | Mean extra simulated time | Improved | Worse |
|---|---:|---:|---:|
| 47 ms | 398 ms | 205 | 3 |
| 75 ms | 633 ms | 250 | 0 |
| 100 ms | 842 ms | 256 | 0 |
| 150 ms | 1,263 ms | 267 | 1 |
| 250 ms | 2,100 ms | 294 | 0 |
| Adaptive 75 + optional 75 ms | 746 ms | 270 | 3 |

**Use fixed 75 ms as the next simulator baseline.** Retain adaptive candidate selection. Variable timing improved more cases but regressed three in stress tests. Longer windows often changed little. On nominal TR0003 cases the 75 ms pass reduced mean SWR from 1.05624 to 1.05497. At 250 ms the mean reached 1.05489. The search can miss a better region before fine tuning begins. The next useful comparison would be robust coarse candidate selection under noise.

## Reproduce

Use [the native setup and package arguments](RF-PERFORMANCE.md#regression-suite) plus NumPy, Capstone and GCC. The sweep stays local. Use new filenames for each output.

~~~powershell
$sweep = "D:/downloads/TR0003.S1P"
python detector_audit.py $menuLab $pk5 $pk2016 $pk2017 audit-new.csv
python paired_detector.py $fw $sweep paired-new.csv
gcc -std=c11 -Wall -Wextra -Werror -O2 -shared tuner_search.c -o refine.dll
python test_windows.py ./refine.dll
python timed_search.py ./refine.dll $sweep trials-new.csv
python summarize_windows.py trials-new.csv summary-new.csv
python test_rig_state.py $fw
~~~

[Estimating the load and rechecking several coarse candidates in a PIC32 guest](SCALAR.md)
