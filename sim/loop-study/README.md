# Type-III compensation study (issues #26 and #40)

Component-selection study on **simulated behavioural models**. It claims **zero
spec rows**. The `LOOP` row it uses as a design target is proposed, and the
limits and grading conventions are the existing ones.

Two candidates are kept:

| Candidate | PWM ramp | Amplifier | Where |
|---|---|---|---|
| fixed (#26 baseline) | 1 V, no feedforward | ideal (nullor) | [sections for #26](#baseline-26) |
| ff (#40) | 0.1 x VIN | fitted to the committed AC trace | [#40](#feedforward-candidate-40) |

## Feedforward candidate (#40)

### Rerun

Python standard library only (3.12 used); no PDK or ngspice. From the repo root:

    python3 sim/loop-study/search_ff.py --trials 30000     # candidate search (seed 40)
    python3 sim/loop-study/run_study.py --candidate ff --workers 2 --checkpoint /tmp/ff.jsonl
    python3 sim/loop-study/baseline_sweep.py --workers 2   # fixed/nullor, same method
    python3 sim/loop-study/sensitivity.py                  # parasitic sensitivity
    python3 sim/loop-study/run_transient.py                # averaged vs ideal-switch ramps
    python3 -m unittest sim/tests/test_loopstudy.py

Add `--typical` to the second command for the 24 all-typical cases only. The
3480-case sweep took 33 minutes with two workers on a shared host.
`--checkpoint` makes it resumable.

### Models

- **Ramp and feedforward.** Ramp height = `kff` x v(ff), `kff` = 0.1 V/V.
  The sensed node is the die supply, `vin_d - gnd_d`, through a first-order lag
  at fsw/pi (637 kHz at 2 MHz, the group delay of an integrating ramp).
  Linearized: `d(vsw) = D d(vin) + d(vc)/kff - D d(vff)`, so the supply term
  cancels below the lag corner and the input draws constant power.
- **Amplifier.** Rational fit (3 zeros, 4 poles; four parallel first-order
  sections) to `sim/error_amp/corners/20261228-200332-9175576/ac-tt_27c_1.80v.txt`.
  Sections as (gain, pole): (40388, 27.1 Hz), (-0.485, 4.80 MHz),
  (-0.323, 21.1 MHz), (0.268, 328 MHz). Worst misfit over the trace:
  0.14 dB and 0.24 deg (0.011 dB and 0.10 deg up to 1 MHz).
  - **Frequency limit:** the data is 1 Hz to 100 MHz. Above that the model is
    extrapolation.
  - **Load limit:** it is the voltage gain into the trace's load (14 Mohm in
    series with 10 pF, parallel 0.5 pF). The candidate's feedback arm is a
    different, heavier load. The model has zero output impedance, no swing or
    slew limit, one PVT point (tt, 27 C, 1.80 V) and no supply pin.
- **Parasitics kept (spec 0.2/0.3):** winding capacitance 3 pF from board SW to
  VOUT; 0.5 pF pad shunts on `vin_d`, `sw_d`, `gnd_d`, `fbd` to board ground;
  bond wires, input capacitor and ESLs as in the baseline.
- **Fixture dimensions.** L, C, DCR, ESR, input ESR and wire R/L are live.
  VDDC capacitance and ESR are **inert** (the amplifier model draws no supply
  current), so the 16 VDDC fixtures repeat the four package cases with typical
  external parts. 3480 cases therefore contain fewer distinct circuits.
- VREF is referenced to die ground, as in the baseline, so the settled VOUT at
  1.8 V is 1.783 V (ground-wire IR drop times the divider ratio).

### Compensation values

R1 4.5 Mohm, Rz 617 kohm, C1 14.8 pF, C2 300 fF, R3 29.3 kohm, C3 1.15 pF.
Zeros at 17.4 and 30.6 kHz; poles at 877 kHz and 4.7 MHz.

`search_ff.py` picked all but C2 on a simplified low-frequency loop. It had
picked C2 = 121 fF, which left package-resonance poles near 7 GHz unstable in
some typical cases; C2 was raised by hand. **No capacitor is below 100 fF**
(the baseline's C2 is 54 fF). Sensitivity
(`records/20261229T024024Z-ff-sensitivity.json`, typical fixture, 250 mA,
VIN 3.0 and 5.5 V at each setpoint, 6 cases):

| Variation | Stable cases of 6 |
|---|---|
| C2 = 100 or 150 fF | 4 |
| C2 = 200 to 600 fF | 6 |
| 20 to 300 fF added from the inverting input to die ground | 6 |
| C1 or C3 moved by -20 % or +20 % | 6 |

So C2 needs at least 200 fF, leaving about 100 fF below the 300 fF value. That
stability rests on amplifier behaviour at GHz, which is extrapolated.

### AC results (`records/20261229T023646Z-ff-55c460d753cb.json`)

3480 cases, §0.4 root-isolated contacts, Routh test on the reclosed circuit.
No case is ungraded. Each case records its contacts, margins and dispositions.

Fixed baseline (`records/20261229T031619Z-baseline-161ad3f29c64.json`) and feedforward candidate, same method:

| Passes of 3480 | fixed/nullor | ff |
|---|---|---|
| Crossover wholly in 100-200 kHz | 0 | 256 |
| Phase margin >= 45 deg | 77 | 2158 |
| Gain margin >= 10 dB | 2158 | 2642 |
| Stable reclosed poles (Routh) | 2738 | 3336 |
| All four | 0 | 256 |
| Failing at least one / ungraded | 3480 / 0 | 3224 / 0 |

**Read the improvement with care.** It changes the ramp, the amplifier and the
compensation values together, so it is not attributable to any one of them.
Much of it is the loss of GHz contacts that an infinite-bandwidth amplifier
creates. With contacts above 100 MHz left out (a diagnostic, not a grade) the
ideal-amplifier baseline does **better**: all four in 910 cases against 256,
and crossover in band in 1918 against 256. The finite amplifier costs
crossover.

By setpoint (passes of 1160):

| VOUT | Crossover | PM | GM | Stable | All four |
|---|---|---|---|---|---|
| 1.0 V | 256 | 1080 | 1160 | 1160 | 256 |
| 1.8 V | 0 | 658 | 902 | 1160 | 0 |
| 2.5 V | 0 | 420 | 580 | 1016 | 0 |

- **The all-typical fixture passes 0 of 24**: crossover 0, PM 18, GM 18,
  stable 24. All 256 full passes are endpoint fixtures at 1.0 V.
- **The candidate does not meet the targets.** The amplifier has about 15 dB of
  gain at 200 kHz, and the upper crossover falls as VOUT rises (below 10 MHz:
  up to 106, 78 and 70 kHz at 1.0, 1.8 and 2.5 V). A bounded random search
  found nothing better; that is not a proof that no type III network can.
- Feedforward removes VIN from the low-frequency gain. It does not remove the
  VOUT dependence set by the divider.
- Limiting cases: lowest unity 5.37 kHz (2.5 V, 3.0 V, `Llo_Clo_Dhi_Ehi_Ilo_Pr125l15`);
  highest 8.9 GHz (2.5 V, 3.0 V, `Llo_Chi_Dhi_Elo_Ihi_Pr125l15`); worst PM
  -179 deg (2.5 V, 3.0 V, `Lhi_Clo_Dlo_Ehi_Ilo_Pr075l25`); worst GM -27.9 dB
  (1.8 V, 3.0 V, `vddc_Cvlo_Evlo_Pr125l25`).
- **Contacts above the amplifier data.** Every case has contacts above 100 MHz
  and 870 have unity contacts there. Leaving those out, as a diagnostic and not
  a grade: PM passes 2720, GM 3480, stable 3336, all four 256. So every
  gain-margin failure and 562 phase-margin failures rest on extrapolated
  amplifier behaviour against the package model.

This is behavioural fixture coverage. Converter PVT, mismatch and extracted
verification are outside it.

### Averaged and ideal-switch load ramps

`run_transient.py`, record `records/20261229T032225Z-tran-3489c81fdf27.json`.
Steps of 237.5 <-> 250 mA at 1 A/us, both PWM trigger phases.

**Points and fixtures.** Both use C 8 uF, DCR 100 mohm, ESR 3 mohm, input ESR
3 mohm, ESL 1 nH, wires 0.1 ohm / 2 nH, 3 pF winding, 0.5 pF pads, 4.7 uF input
capacitor, 50 mohm feed.

| Point | VOUT / VIN | L | fsw |
|---|---|---|---|
| nominal | 1.8 / 3.3 V | 2.2 uH | 2.0 MHz |
| near boundary (DR-0001 §6) | 2.5 / 5.5 V | 1.76 uH | 1.7 MHz |

**Method.** Both models use the AC candidate's circuit, amplifier sections,
feedforward lag and load history (`harness/looptran.py`).

- This is **not ngspice**. The circuit is linear between switching events, so
  states are advanced by matrix exponentials; events are located to h/65536.
- Switched model: ideal switch (10 mohm), no dead time, one latched pulse per
  clock, comparator blanked for 20 ns.
- Averaged model: duty solved at every knot, linear between knots.
- h = T/200, T/400, T/800. 600 cycles to settle, 600 after the step.
- The trailing mean follows §0.4 on the averaged trace. The switched VOUT has
  volt-scale ringing from the ideal edges that the grid cannot resolve, so its
  trailing mean comes from the **exact integral** of VOUT at the knots, linear
  between them. The between-knot error is **estimated** from second differences.
- §0.4 edge-refinement windows are not used. The settling bound uses the
  slowest averaged-model pole, so it is model based and not a proof.

**CCM.** In all 8 runs the refined switched trace has one pulse per clock and
valley above +1 mA, over 640 cycles from the pre-step windows to the end.
Smallest valley: 138 mA nominal, 2.7 mA near boundary.

**Results** (T/800; limit |S - A| <= 0.3 A). A is averaged, S switched.

| Point | Step (mA) | Trigger | Peak A / S (mV) | Peak | Recovery A / S (us) | Recovery |
|---|---|---|---|---|---|---|
| nominal | 237.5 to 250 | turn-on | 3.94 / 3.97 | pass | 31.54 / 41.29 | **fail** |
| nominal | 237.5 to 250 | turn-off | 3.94 / 3.98 | pass | 31.54 / 41.07 | ungraded |
| nominal | 250 to 237.5 | turn-on | 3.94 / 3.98 | pass | 31.54 / 38.80 | pass |
| nominal | 250 to 237.5 | turn-off | 3.94 / 3.97 | pass | 31.54 / 39.00 | ungraded |
| near boundary | 237.5 to 250 | turn-on | 3.41 / 3.26 | ungraded | 30.58 / 80.62 | **fail** |
| near boundary | 237.5 to 250 | turn-off | 3.41 / 3.24 | ungraded | 30.58 / 80.64 | **fail** |
| near boundary | 250 to 237.5 | turn-on | 3.41 / 3.25 | ungraded | 30.57 / 38.62 | pass |
| near boundary | 250 to 237.5 | turn-off | 3.41 / 3.25 | ungraded | 30.57 / 38.62 | pass |

Peak: 4 pass, 4 ungraded. Recovery: 3 pass, 3 fail, 2 ungraded.

- **Supported bounds** (margin M = 0.3 A - |S - A|; per-resolution intervals
  are in the record). Peak uncertainty is under 5 uV averaged, 0.28 to 0.43 mV
  switched nominal and 0.94 to 1.08 mV near boundary, where M spans zero
  (lowest about -0.23 mV, highest 1.02 mV).
- **Recovery is marginal at nominal**: S/A is 1.23 to 1.31. The two ungraded
  runs are an interval spanning the limit (turn-off, up) and a final entry that
  moved 0.44 us between T/400 and T/800 (turn-off, down).
- The recovery band is about +/-0.4 mV. Unbalanced edge ringing moves the
  continuous mean by amounts of that order, so switched final entry is
  sensitive to it. The 80 us near-boundary results have not been traced to a
  cause.
- The models agree on settled VOUT to within 0.25 mV.


## Baseline (#26)

### Rerun

Python standard library only; no PDK or ngspice. From the repo root:

    python3 sim/loop-study/screen.py --workers 2
    python3 sim/loop-study/run_study.py --typical --ideal-only --workers 2
    python3 -m unittest sim/tests/test_loopstudy.py

| Script | Coverage | Method |
|---|---|---|
| `screen.py` | all 3480 cases, reference checks, amplifier sweep | contacts sampled 1 kHz to 100 GHz (screening); exact Routh pole test |
| `run_study.py --quick` | 152 cases | §0.4 root-isolated contacts, each checked by a direct circuit solve |
| `run_study.py` | 3480 cases, §0.4 analysis | hours of runtime; **no record committed** |
| `run_study.py --typical` | all-typical fixture, 24 supply points | as above |

Records are written to `records/`. Each holds its inputs and results.

### Models and assumptions

- **PWM:** averaged CCM switch with duty = vc / 1.0 V. No input feedforward,
  no sample-and-hold delay.
- **Amplifier:** ideal (nullor) for the sweep. The amplifier sweep uses a
  single-pole model.
- **Load:** ideal current sink. **VDDC:** has no effect with the ideal
  amplifier. EN loading, switch on-resistance and dead time are not modelled.
- **Injection:** error summing junction, L = -returned / injected.
- Fixtures and parameters: `harness/loopstudy.py` (`fixtures()`).

### Candidate

R1 7.0 MΩ, Rz 10.4 MΩ, C1 6.2 pF, C2 54 fF, R3 284 kΩ, C3 1.3 pF, ramp 1.0 V.
It was picked by random search for the all-typical case. It does **not** meet
the targets over the sweep. A fixed 1 V ramp leaves loop gain proportional to
VIN / VOUT, which varies by more than 5× across the supply points, on top of
the L and C tolerance.

### Screening results (`records/20261228T173752Z-screen.json`)

Sampled contacts, ideal amplifier. Of 3480 cases:

| Check | Cases failing |
|---|---|
| Stable reclosed poles (Routh) | 742 |
| Crossover wholly in 100-200 kHz | 2976 |
| Phase margin >= 45 deg | 2928 |
| Gain margin >= 10 dB | 1916 |

162 cases meet all four in this screening. These are not §0.4 passes. With the
ideal amplifier, package resonances add contacts at GHz frequencies. Counting
only contacts below 10 MHz, 1324 cases are stable with both margins met. The
record names the limiting cases.

Reference checks (all-typical, 1.8 V, 3.3 V, 250 mA), all within tolerance:

- LC resonance: 37.937 kHz closed form, 37.933 kHz model (tolerance 0.1 %).
- DC plant gain: 3.279 closed form, 3.290 model (tolerance 1 %).
- Displaced zero (fz1 moved to 1 MHz): below 10 MHz the case goes from PM 48 deg
  and GM 19 dB to PM -19 deg and GM -24 dB, and becomes unstable.

### §0.4 results, all-typical fixture (`records/20261228T173844Z-6f1f8d52fe90.json`)

Root-isolated contacts, ideal amplifier, 24 supply points, none ungraded:

| Grade | Pass | Fail |
|---|---|---|
| Crossover band | 0 | 24 |
| Phase margin | 1 | 23 |
| Gain margin | 16 | 8 |
| Stable poles | 18 | 6 |

At 1.8 V, 3.3 V, 250 mA the poles are stable and the low-frequency crossover is
120 kHz with 48 deg. The case still fails the three margin grades because of
contacts at 1.8 GHz and 6.7 to 7.2 GHz (worst PM -174 deg, GM 5.0 dB). The
endpoint fixtures have no committed §0.4 record.

### What this says about the amplifier (#28)

All-typical, 1.8 V, 3.3 V, 250 mA only, single-pole amplifier:

| GBW (A0 = 70 dB) | Stable | PM | GM |
|---|---|---|---|
| 10 MHz | yes | 40.0 deg | 10.1 dB |
| 20 MHz | yes | 44.4 deg | 13.8 dB |
| 30 MHz and above | **no** | 45.7 to 47.9 deg | 15.4 to 19.0 dB |

- No tested single-pole amplifier is both stable and at 45 deg. A0 of 60 or
  80 dB changes little. The higher-GBW cases need more roll-off at high
  frequency than one pole gives. This is not a finished requirement.
- **Swing:** the DC control voltage is 0.19 to 0.85 V over the 24 supply points,
  with a 1 V ramp. Transient headroom is extra.
- **Drive (hand estimate, not simulated):** moving the output at 1 V/us takes
  about 54 nA into C2 and up to about 0.1 uA through Rz. The PWM comparator's
  input load is not modelled.
- C2 = 54 fF is comparable to on-chip parasitics.

## Outstanding after #40

The matched load ramps #26 left open have been run (#40, above). Not covered:

- A candidate that meets the targets (needs more amplifier gain-bandwidth, or a
  different control choice).
- An amplifier model valid above 100 MHz, into the selected feedback arm, with
  output impedance, swing, slew and supply coupling.
- Transients over fixtures and PVT beyond the two points run; trigger phases
  other than turn-on and turn-off; dead time, switch resistance, comparator
  delay.
