# Oscillator and PWM ramp characterization (issue #42)

Standalone simulation of [`design/oscillator`](../../design/README.md#oscillator-and-pwm-ramp-issue-42-design-note)
for the 2.0 MHz target tier. It is design-stage evidence: `FSW` and `TRIM-F`
stay Proposed and no spec row is graded.

## Records

- [`20261229-194825-5cefab0`](records/20261229-194825-5cefab0.md), bundle
  [`corners/20261229-194825-5cefab0/`](corners/20261229-194825-5cefab0/).
  C-full, typical R and C, 268 decks in two fleet jobs. The command exits 1:
  15 extra `VDDC` = 1.89 V cases fail the terminal assertion (below).

## Summary of record `20261229-194825-5cefab0`

The record holds the per-point values; this is a reading of it.

**Trim sweep** (27 °C, VIN 3.3 V). All five sections are monotonic in code with
32 distinct settings. The targets are missed as follows.

| Section | Endpoints (MHz) | Largest gap (kHz) | Misses | Selected code |
|---|---|---|---|---|
| tt | 1.3929 .. 2.6079 | 40.45 | gap > 40 kHz | 15 |
| ss | 1.4333 .. 2.6797 | 41.88 | low end > 1.40 MHz; gap | 14 |
| ff | 1.3537 .. 2.5315 | 39.61 | high end < 2.60 MHz | 17 |
| sf | 1.3940 .. 2.6105 | 40.47 | gap | 15 |
| fs | 1.3925 .. 2.6046 | 40.85 | gap | 16 (**unresolved** against 15) |

The `fs` choice is unresolved: code 16 leads code 15 by 0.17 kHz, less than
twice the time-step change (0.32 kHz). The grid used code 16.

**Frequency over C-full** (60 points, percent of 2.0 MHz, no misses, none
unresolved):

| Term | Range | Allocation |
|---|---|---|
| trim error at calibration | -0.88 .. +0.94 | ±2 |
| temperature drift | -5.85 .. +3.20 | ±8 |
| VIN pushing | below 0.01 | ±4 |
| total | -6.43 .. +4.13 | ±15 |

**Ramp, against the loop study's 0.1 V/V.** Swing / VIN is 0.0953 to 0.1050;
the 10-90 % slope times the period, over VIN, is 0.1008 to 0.1116 (up to 12 %
above the model). Linearity error is 0.89 to 1.00 % of swing. For the PWM
comparator:

- Reset to below 5 % of peak takes 3.2 to 4.5 ns, but the ramp stays below that
  level until 50 to 64 ns after the `CLK` edge, about 10 to 13 % of the period.
  Duty cycles that end inside that interval see no usable ramp.
- The ramp goes slightly negative, down to -4.8 mV.
- `CLK` pulses are 6.1 to 10.5 ns wide and reach -0.10 V at the lowest sample.

**Startup.** Every grid point settles by 2.22 to 2.76 µs, with supplies ramping
over the first 2 µs (8 µs limit).

**Current.** 38 to 42 µA total, almost all from `VDDC`. Meeting the 5 µA
allocation by duty alone would need at most about 12 % activity, and the block
has no enable. Not graded.

**Terminals.** No rated-polarity excursion on the 60 grid points or the
refinement runs. At `VDDC` = 1.89 V, 1.8 V logic devices exceed the 1.95 V
window by up to 93 mV (`XC2P` `VDS`) in all 15 cases; 1.89 V is the extra
sensitivity set, not part of C-full. Reverse-polarity and forward-body
excursions occur and are listed in the record; `VABS` stays open for them.

**Faults.** Both scratch-netlist faults trip their named assertions.

## Run

From `sim/`, with the pinned PDK and ngspice:

```
python3 -m harness.cli oscillator           # two fleet jobs, writes a record
python3 -m harness.cli oscillator --quick   # tt / 27 °C / 3.3 V / code 16 locally, writes nothing
python3 -m unittest discover -s tests -t tests
```

If a job is refused for fleet capacity, rerun with a longer
`--wait-for-capacity` and `--resume <scratch workspace>`; a job that already
returned results is reused when its decks are byte-identical.

## What each run covers

| Set | Cases |
|---|---|
| Trim sweep | 32 codes × 5 process sections, 27 °C, VIN 3.3 V |
| Grid | 60 C-full points, each section at its own selected code |
| `VDDC` sensitivity (extra) | 1.71 and 1.89 V × 5 sections × 3 temperatures, VIN 3.3 V |
| Step refinement | selected code and its neighbours per section at 50 ps; one at 25 ps |
| Faults | discharge switch disabled; ramp reset disabled |

Grid and `VDDC` cases use a 100 ps maximum step; the trim sweep and faults use
250 ps and grade frequency and function only. Every case starts from zero supply and zero circuit state, so each grid point
is also a cold-start test. The bench, the startup and settling rules and the
metric definitions are stated in each record.

## Limits of this evidence

- R and C are typical (C-full). C-rc, mismatch and extraction are not covered,
  and ramp gain and frequency both depend directly on R and C.
- `VDDC` and the trim bits are ideal; `VIN` reaches only the ramp resistor, so
  the VIN pushing figure says nothing about pushing through a real `VDDC`
  regulator.
- Frequency is measured on `CLK`, not on the switch node.
- Terminal extremes are taken at the simulator's time points, without the §0.4
  numerical interval.

Records are append-only under `records/`, each with a bundle under
`corners/<record-id>/`.
