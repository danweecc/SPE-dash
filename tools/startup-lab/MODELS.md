# Load and temperature experiments

[Relay feedback, ADC sample timing and the ATU busy flag](RELAY-TIMING.md)

In the Load & heat tab enter kHz and press Open sweep for a NanoVNA-F S1P file or a NanoVNA-F Studio CSV. Select a frequency covered by the sweep before opening it. Apply ADC model resamples the selected file at the entered frequency. Use R + jX returns to fixed resistance and reactance. The model is optional and initially off. Disable restores the pre-model ADC inputs. Restart clears the model. Set CAT separately on the Inputs tab if you want the amplifier on the corresponding band. For automatic selection see Feedback below.

The [NanoVNA-F Studio reader and writer](https://github.com/danweecc/nanovna-f-studio/blob/main/src/trace_file.rs) supplied the format reference. Supported data are 50-ohm S11 Touchstone v1 (Hz/kHz/MHz/GHz, RI/MA/DB), Studio frequency_hz,s11_real,s11_imag with optional S21 fields, or frequency_hz,r_ohm,x_ohm. S21-only data and scalar SWR are insufficient. The loader interpolates real and imaginary S11 separately, converts with Z = 50(1+S11)/(1−S11), rejects repeated frequencies, and refuses extrapolation and |S11| ≥ 1 including invalid interpolation neighbors. It does not remove feedline effects. Ideally supply a calibrated sweep looking into the same cable and antenna from the amplifier end.

## RF model

At every processor slice plant.py reads the [working record for this CPU1 image](rf-layouts.json). For June V3 the locations are 07B2, 07B6 and 07B8. L is the 7-bit code times 0.05 µH. C is the sum of the selected nominal weights 2.5, 5, 10, 20, 40, 80, 164, 328, 660 and 1320 pF. For a load-side shunt the series inductor feeds the parallel capacitor and antenna. For a source-side shunt the capacitor is across the series combination of inductor and antenna. The side bit toggles this placement. Both hypotheses are available because the physical orientation is unknown. Bypass or invalid code fallback uses the bare load. No relay losses, stray reactance, switching transients or coupler errors are included.

At the chosen reference plane reflection magnitude is |(Z−50)/(Z+50)|. The illustrative forward count is 50 times the square root of the selected forward watts. Reflected amplitude is that count times reflection magnitude. No TX gives zero. Main AN0/1 represent the ATU input and AN2/3 the antenna detector pair. AN3 compensates the firmware's normal reverse multiplier. The assumed detector scale and powers are synthetic. This is not an absolute wattmeter model.

The firmware does not always use the same conversion. The tuning reader at +CC18 samples AN0/1 32 times per window and uses the amplitude ratio directly. The normal measurement path +16564 multiplies the forward reading by 1.63 in OPERATE or 1.65 in standby. For 100 Ω with zero L and C, AN0/1 = 250/83 yields approximately 2.00 ideal SWR and 1.51 on the normal OPERATE display. This discrepancy is preserved. Calibration and physical relay orientation remain unverified. The [paired experiments](PAIRED-ATU.md) now run the continuous automatic tune cycle in simulation.

## Reproducible tuner experiments

```powershell
$fw = "D:/downloads/08_06_26_A_V3.pk2"
python test_sweep.py
python test_plant.py $fw
python tuner.py $fw
python sweep.py $fw "D:/downloads/TR0003.S1P" 2 7032 7090 7148 7206 7264
```

The argument 2 is the 40 m band ID. Supply frequencies in kHz from the same band. Other IDs 0–10 are 160, 80, 40, 30, 20, 17, 15, 12, 10, 6 and 60 m respectively. The batch test runs an isolated main CPU at +D288. It seeds the tune flag, selected band and L=10, C=100, side=0, disables three low-level output helpers in the execution copy and supplies ADC readings at each invocation. The firmware measures and chooses the next relay codes. No SWR result is written into firmware RAM by the test. The stop bound is 3,000 groups of 47 calls. State 9 indicates completion, not a guaranteed good match. The selected record can differ from the last trial. The test omits host navigation, PTT sequencing, concurrent protection activity and EEPROM commit.

See summary.csv and tuner.csv for synthetic loads and sweep-results.csv for five exact samples from the local NanoVNA-F TR0003.S1P. No original instrument files are bundled. Antenna identity and calibration are unknown. The file has 501 samples with 23 non-passive or invalid samples under this rule. All five selected samples were usable. At 7148 kHz both orientation assumptions give about 1.017 selected SWR, but require 51 and 190 windows. At 7032 kHz one finishes at 1.07 and the other at 1.47. These are evidence that the assumed circuit matters, not measurements of amplifier performance.

## Heat model

Main AN5 follows a single thermal mass. The model uses 500 J/K, idle heat 4 W, a further 12 W in OPERATE and assumed 55% efficiency during simulated TX. Cooling is 2–12 W/K. Auto uses the build-specific CPU2 command pair where identified and PWM otherwise. See [fan response](fan-response.csv). Each step uses the exponential solution of the heat balance. The nominal clock is 36 million Count increments per second. Heat × accelerates thermal time only. The firmware converts AN5 at roughly 0.322 °C/count. Settings are illustrative and uncalibrated. Capture feedback is separately selectable in Inputs.

In heat.json a continuous run with thermal time accelerated 100× shows 24 °C in standby, 25 °C after OPERATE, 29 °C during a simulated 25 W transmission and initial cooling after PTT release. Row fields are time, model temperature, working L/C/side, AN0, AN1, AN5, LCD last row, operate flag and transmit flag. This test exercises the two running CPUs. It does not validate protection timing or a physical temperature limit.

## Feedback

The development version supports all 28 catalogued packages. See the [paired test results](closed-loop.csv). Enable the ADC model under Load & heat. In Feedback choose ANT1 through ANT6 and use Attach S11 for each connected load, then select Follow CAT. Send a frequency on Inputs and check the reported input, antenna and kHz. The selector uses the last valid frequency observed per input and the working band and antenna slot. The 2K uses input-specific assignments. Several builds share a single live CAT frequency field. A missing profile or unusable point suppresses simulated RF. A stale frequency can persist after CAT stops. Only the ANT1 change between two inputs has been exercised with a measured sweep.

Select Fan feedback to derive cooling from four simulated rotor speeds and generate two input capture pulses per revolution. Two peer commands each drive a pair. Assumed rotor and sensor time constants are 0.35 and 2.5 seconds. Stall fan removes drive and the rotor coasts down. The nominal range under drive is approximately 500–4000 RPM. Avoid simultaneous manual capture injection. See feedback.json for input switching and fan 1 coast-down. This does not establish actual fan wiring or firmware fault thresholds.

## Batch ATU comparison

Supply local files. Without --khz the program considers usable samples in the selected June selector range. Band IDs 0–10 correspond to 160, 80, 40, 30, 20, 17, 15, 12, 10, 6 and 60 m. The chosen band is a common stimulus across releases.

~~~powershell
python characterize.py TR0003.S1P --band 2 --khz 7032 7090 7148 7206 7264 --builds 08_06_26_A_V3.pk2 --out example.csv
python characterize.py TR0003.S1P --band 2 --khz 7032 7090 7148 7206 7264 --library path/to/menu-lab
~~~

[characterization.csv](characterization.csv) contains 250 isolated main CPU trials starting at L10 C100. All reached state 9. Selected SWR and window counts matched across 24 builds, with the 2011 2K profile differing. Calibration and fixture differences can affect this comparison. The isolated harness supplies ADC observations and replaces relay handling. It does not exercise the continuous dual CPU path or validate EEPROM persistence.

For each point both interpretations of the side bit are tested. best_sample is the lowest sampled SWR. selected comes from the final working record. best_possible searches all 128 × 1024 × 2 ideal combinations. For June at 7264 kHz the selection gave 1.3071 compared with 1.0229 in that search. nominal_ms uses a nominal delay per measurement window. observed_bit_changes counts differences between sampled codes and the final state, a lower bound on code transitions with no direct conversion to physical relay wear.
