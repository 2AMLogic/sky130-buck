# Oscillator and PWM ramp characterization (issue #42)

Standalone simulation of [`design/oscillator`](../../design/README.md#oscillator-and-pwm-ramp-issue-42-design-note)
for the 2.0 MHz target tier. It is design-stage evidence: `FSW` and `TRIM-F`
stay Proposed and no spec row is graded.

**Status: no record yet.** The fleet refused the trim-sweep job for capacity
on 2026-12-29 (`batch_concurrency_cap`, then `batch_no_capacity` on the shared
vCPU budget), so the sweeps of issue #42 have not been run.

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
