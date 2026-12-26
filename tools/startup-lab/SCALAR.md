# Recovering a complex load from three scalar measurements

[Fit errors](scalar-summary.csv) · [Firmware comparison](c-lab/scalar-results.csv) · [Independent guest test](c-lab/scalar-holdout.csv) · [SPE runs](reference-matched.csv)

**Simulator only.** The experiment uses internally sampled forward and reverse amplitudes, idealized switching and a fixed load. No real PA is enabled, no actual board has been tested and no vendor update package is produced. This test does not establish safe relay switching, protection thresholds, or access to equivalent readings through the remote protocol. The raw readings have more resolution than rounded dashboard SWR.

## What three readings tell us

One scalar reading leaves a circle of possible impedances. With known changes to a lossless matching network, three suitably chosen readings can identify both components. The sign of reactance comes from how the mismatch changes after adding a known reactance. Assume a steady passive load referenced to 50 Ω, known capacitor placement, stable gain and no change of frequency, routing or load during the readings.

1. Take the zero-code reading.
2. Insert a known series inductance.
3. Keep the same inductance and add a shunt capacitor at the **source** end.

Normalize the load as z = r + jx = Z/50 and use h = ωL/50 and b = 50ωC. Both are chosen near 0.7 using actual available nominal codes. For SWR S, the magnitude ρ = (S−1)/(S+1). Equivalently the modeled voltage detectors yield ρ = reverse/forward. Transform each reading to A = (1+ρ²)/(1−ρ²) = (S+1/S)/2. Denote the three transformed readings by A₀, A₁, A₂.

For the first reading 2rA₀ = 1 + r² + x². The series step replaces x with x+h. A shunt element is easier to analyze in admittance, since A is unchanged under z → 1/z. With the series step still present the last reading becomes A₂ = A₁ − b(x+h)/r + b²(A₁−1/(2r)). Subtracting gives

~~~text
p = (A₁ − A₀)/h
q = (A₁ − A₂)/b + b A₁
u = 2(q − p)/(h + b)      = 1/r
v = p − hu/2              = x/r
Z = 50(1 + jv)/u
~~~

With positive h and b the denominator uses their sum. Independent L-only and C-only steps can instead lose information when their normalized sizes coincide. Very small steps, near-total reflection, inaccurate components and very small u amplify error. The three measurements locate a starting point. They do not certify a good final match.

## Measurement and calibration experiment

[scalar_fit.py](scalar_fit.py) supplies the true impedance only to the simulated circuit and the error measurement. The solver receives magnitudes and known circuit values. The 18 admitted TR0003 loads and 512 generated loads all reconstructed to within 1e−8 Ω with exact magnitudes and ideal parts. The other modes use 75 ms per setting with 60 accepted ADC pairs. Results include magnitude quantization. Error is the magnitude of the complex difference in ohms.

| Circuit and estimator | TR0003 median | Synthetic median | Synthetic 95th percentile |
|---|---:|---:|---:|
| Ideal components, quiet ADC | 1.233 | 0.468 | 6.144 |
| Ideal components, noisy ADC | 0.357 | 0.143 | 1.662 |
| Losses and tolerances, nominal inverse | 1.742 | 2.130 | 27.022 |
| Same noisy lossy measurements, exact component model | 0.394 | 0.130 | 1.760 |

With the nominal inverse on lossy hardware nine of 512 synthetic reactance signs were wrong. The calibrated simulation had none. Noise sometimes helps because fractional values survive summation when adjacent ADC codes occur. This does not imply that more noise always improves a reading.

The offline calibrated solver knows the synthetic network exactly. With normalized series impedance t and shunt admittance y, the input reflection is ((1−y)(z+t)−1)/((1+y)(z+t)+1). Squaring magnitudes gives a linear equation in |z|², r and x per probe. Solve the three equations and reject singular, poorly conditioned or nonpositive-resistance results. This is an optimistic calibration bound. The fixed-point guest uses the simpler nominal inverse. Neither path reads factory calibration.

[Network model](rf_network.py) uses a deterministic component set, ±3% uniform L/C variation, inductor Q 120, capacitor Q 500, 18 mΩ per closed bypass or selected capacitor contact and 5 pF stray shunt. These are adjustable assumptions. Loss can reduce reflected power by dissipating power internally. A lower SWR alone is not a measurement of power delivered to the antenna. In the panel select **RF & I/O → ATU → Lossy**, set the detector separately and press Apply. Default components remain Ideal.

## What actually runs on the processors

[scalar.c](c-lab/scalar.c) is a nonblocking fixed-point adaptation for the laboratory MIPS32r2 guest. It replaces the host search's broad initial scan with an impedance estimate. It is a separate experiment from the [earlier host tuner](tuner_search.c). The normal C routing demo and original SPE applications are unchanged by the guest selection. The simulator-only V_TUNE input is sampled by CPU1 during startup. CPU2 continues its SPI and fault checks, and both transmit permissions stay off. Virtual excitation is supplied separately. There is no real filter selection, PA sequencing, mechanical bounce or antenna switching in this experiment.

* CPU1 checks AN2/AN3 for antenna admission using the virtual standby reverse calibration and the 3.5 threshold. AN0/AN1 feed the search. Each window ignores the first 15 ticks then sums 60 pairs at 1 ms intervals. Three probe windows take 225 ms.
* The guest estimates normalized resistance and reactance in thousandths. It predicts both shunt placements and two single-axis candidates. It retains three distinct low-reflection settings and remeasures them before local refinement. Successive local steps test L/C offsets of 2/8, 1/4 and 1/1, including diagonals. Near zero C, the opposite placement gets an additional check. The guest verifies its winner and returns to the starting setting on a sufficiently worse confirmation.
* Settings go through the virtual I²C expanders. The guest writes changed bytes only to a private three-byte test record at 0x300–0x302 and checks readback. This is unrelated to the SPE production memory map. Loss of drive, PTT release, frequency changes, an unexpected grant or enable, SPI failure and thermal faults are tested as stop conditions. A failed estimate stops with no save. It does not guarantee restoration of the previous relay state.
* The 20 KiB CPU1 and 12 KiB CPU2 guest image spans include layout padding. The test uses emulator-only timer, GPIO and I/O behavior. Cross-compiling these programs does not make them deployable firmware.

## Matched firmware results

![Paired simulated tuning time and final SWR](scalar-results.png)

The [reference runner](reference_tune.py) uses 08_06_26_A_V3.pk2. The [guest runner](c-lab/scalar_bench.py) takes the same 18 loads at 10 simulated watts and two profiles. Quiet uses the ideal network with a stateful quiet ADC. Nominal combines the lossy network and the nominal noise profile. Both use the same disturbance sequence at half-millisecond intervals from first RF. Actual ADC sampling instants, commanded settings and initial memories differ. SPE uses the seeded fixture and the new instrument starts at zero codes. This is a comparison of controllers in a shared model, not an isolated algorithm speed test. The 18 frequencies were selected from the earlier admitted cases. They include development examples.

The original stop_ms includes 503 ms before active search. Compare spe_active_ms (stop_ms minus first_ms) with guest_ms (first probe to verified scratch record). SPE's post-search observation and subsequent EEPROM writes are excluded. Commands count changes in the decoded tuple and omit the initial setting.

| Across 36 pairs | Original June SPE | C guest |
|---|---:|---:|
| Mean active time | 9.152 s | 2.125 s |
| Mean final network SWR | 1.2393 | 1.0282 |
| Relay command changes | 6,141 | 974 |

The guest took less active time in 32 cases. SPE was faster on both 21.010 MHz cases and on nominal 7.206 and 14.282 MHz. At four decimal places the guest improved 24 matches, tied 11 and worsened quiet 7.206 MHz by 0.0006. The nominal 21.184 MHz admission and 21.126 MHz near-zero C behavior were used during development.

A separate [holdout](c-lab/scalar_holdout.py) used 512 new synthetic loads, nine frequencies, one noisy component set and no SPE comparison. 511 completed, all with lower modeled input SWR than the bare load. Median SWR was 1.0228 and 482 reached 1.10 or lower. The worst completed result was 1.2207. At 21.2 MHz, 171.24+j8.84 Ω, the inverse gave u near 0.134, below the guest's 0.15 plausibility bound. It stopped after three readings without writing a byte. The threshold is a conservative numerical guard for this test, not a physical rating.

## Reproduce from tools/startup-lab

Use the [C lab compiler setup](c-lab/README.md) and [native reference setup](RF-PERFORMANCE.md). Supply the June V3 image and local TR0003 S1P. Use fresh filenames, NumPy and Matplotlib. The guest runs on the Python-backed CPU pair. Only the reference regeneration needs an SPE image.

~~~powershell
$fw = "D:/downloads/08_06_26_A_V3.pk2"
$sweep = "D:/downloads/TR0003.S1P"
python scalar_fit.py $sweep estimates-new.csv
$env:SPE_FAST = "native"
python reference_tune.py $fw $sweep reference-new.csv
python c-lab/test_c.py
python c-lab/scalar_bench.py $sweep reference-new.csv comparison-new.csv
python scalar_report.py estimates-new.csv summary-new.csv comparison-new.csv chart-new.png
python c-lab/scalar_holdout.py independent-new.csv
~~~

The checked-in [reference](reference-matched.csv) can substitute for reference-new.csv. The holdout does not require the private sweep. The comparison checks each rounded load against the reference. Raw firmware, private sweep, DLL and generated guest images are excluded.
