# Type-III compensation study (issue #26)

Component-selection study on a **simulated averaged model**. It claims no spec
row. The `LOOP` row it uses as a design target is proposed.

## Rerun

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

## Models and assumptions

- **PWM:** averaged CCM switch with duty = vc / 1.0 V. No input feedforward,
  no sample-and-hold delay.
- **Amplifier:** ideal (nullor) for the sweep. The amplifier sweep uses a
  single-pole model.
- **Load:** ideal current sink. **VDDC:** has no effect with the ideal
  amplifier. EN loading, switch on-resistance and dead time are not modelled.
- **Injection:** error summing junction, L = -returned / injected.
- Fixtures and parameters: `harness/loopstudy.py` (`fixtures()`).

## Candidate

R1 7.0 MΩ, Rz 10.4 MΩ, C1 6.2 pF, C2 54 fF, R3 284 kΩ, C3 1.3 pF, ramp 1.0 V.
It was picked by random search for the all-typical case. It does **not** meet
the targets over the sweep. A fixed 1 V ramp leaves loop gain proportional to
VIN / VOUT, which varies by more than 5× across the supply points, on top of
the L and C tolerance.

## Screening results (`records/20261228T173752Z-screen.json`)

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

## §0.4 results, all-typical fixture (`records/20261228T173844Z-6f1f8d52fe90.json`)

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

## What this says about the amplifier (#28)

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

## Not done

The matched averaged and ideal-switch load ramps (1 A/µs, 237.5 ↔ 250 mA) have
not been built or run. Issue #26 stays open for them. They are the only check
here of what the averaged model omits.
