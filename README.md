# sky130-buck

A Synchronous buck DC-DC converter on the [sky130](https://github.com/google/skywater-pdk) open PDK,
designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the open-source
flow — xschem + ngspice, with layout, DRC, and LVS through klayout-tools.

The proposed design steps a 3.0 V–5.5 V input rail down to a regulated
low-voltage core supply (1.8 V nominal) using integrated high-side/low-side
power FETs, dead-time gate drive, and feedback control with an off-chip
inductor and output capacitor.

## Status

```
Area (measured, post-layout): not yet measured
Design stage: spec
```

<!-- The two fields above are correct as they stand for a repo where nothing is
     built yet, so there is nothing to fill in here — only to keep current. They
     are a fixed-location summary a chip-level integrator reads without parsing
     the prose below, so the keys, their spelling, and their order do not change.

     Area (measured, post-layout): the as-built area of a DRC-clean,
     LVS-matched layout, as a number with units (e.g. 1.059 mm²), taken from
     this repo's own committed measurement. Never a target, a plan, or an
     estimate. The proposed area bound is in the AREA row of the
     target-specification table below. Until a layout exists, the literal
     "not yet measured".

     Design stage: exactly one token, from this ladder, in order —
     spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon
     — describing what this repo has produced and recorded evidence for, never
     what it is aiming at. One token; not a range, not a hedge, not prose. -->

**Specification phase, with the first design source.** [DR-0001](spec/decision-records/DR-0001-target-spec.md)
records the partial ratification for issue #1. The grading conventions, test
fixtures and verification matrices are ratified. The converter design targets
remain proposed pending evidence. The half bridge of DR-0001 §1 is drawn and
netlisted ([`design/`](design/README.md)), and its on-resistance, gate charge
and terminal stress are characterized over the 60 C-full points
([`sim/powerstage/`](sim/powerstage/README.md)): measurement that confirms
the §4.1 on-resistance sizing, finds the gate charge 22–25 % below its
estimate, and finds the HS gate-drain screening threshold exceeded at VIN
5.0 and 5.5 V during the dead time. No spec row is claimed.

**Not being built yet:**
- **On-die power inductor.** Uses an explicitly modeled off-chip SMD inductor and output capacitor (ESR/ESL included in every loop and efficiency testbench).
- **Multi-phase current sharing.** Single-phase converter macro only.
- **Digital PMBus/I2C telemetry wrapper** until analog closed-loop line/load transient, ripple, and efficiency sign-off close across PVT.

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a specification and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using sky130, not just this repo.

## Target specification

This table follows the row order in [the target spec](spec/target-spec.md),
which defines the grading conditions, corners and external parts. Status
applies to both tiers. For each proposed row, the linked numbers identify
the evidence to collect in the DR-0001 residual register. The ratified
`PVT` and `MC` rows define verification matrices whose execution is pending.

| Parameter | Target | Stretch | Status |
|---|---|---|---|
| `VIN` Input voltage | 3.0 V – 5.5 V (5 V-rated `sky130_fd_pr` devices in the power stage and level shifters) | same | Proposed ([15](spec/decision-records/DR-0001-target-spec.md#residual-15), [16](spec/decision-records/DR-0001-target-spec.md#residual-16)) |
| `VABS` Device terminal maximum | SW −1.0 to +6.5 V from die-side SW pad to die-side power GND pad. Signed VDS, VGS and VBS limits for all four device models in spec §0.6. Reverse channel and diode operation require qualification | same | Proposed ([7](spec/decision-records/DR-0001-target-spec.md#residual-7), [12](spec/decision-records/DR-0001-target-spec.md#residual-12)) |
| `DEV` Power-stage devices | HS `pfet_g5v0d10v5`, LS `nfet_g5v0d10v5`; 1.8 V controller on an internal rail; gate-drive rail ≤ 5.0 V | same devices, re-sized | Proposed ([2](spec/decision-records/DR-0001-target-spec.md#residual-2), [7](spec/decision-records/DR-0001-target-spec.md#residual-7), [10](spec/decision-records/DR-0001-target-spec.md#residual-10)) |
| `VOUT` Regulated output | 1.8 V nominal (divider-set 1.0 V – 2.5 V) | same | Proposed ([15](spec/decision-records/DR-0001-target-spec.md#residual-15), [16](spec/decision-records/DR-0001-target-spec.md#residual-16)) |
| `VACC` Output voltage accuracy | ±3 % design target over line, 0–250 mA and temperature in both modes (untrimmed). Grade at 0, 1, 10, 50, 100 and 250 mA. A pass is a pass on the tested VIN/temperature/load grid; continuous-range coverage stays open pending bounds between tested points | ±2 % design target over 0–500 mA (trimmed reference). Grade at 0, 10, 50, 250 and 500 mA with the same tested-grid rule | Proposed ([1](spec/decision-records/DR-0001-target-spec.md#residual-1), [16](spec/decision-records/DR-0001-target-spec.md#residual-16), [20](spec/decision-records/DR-0001-target-spec.md#residual-20)) |
| `IOUT` Continuous load current | 0 – 250 mA | 500 mA | Proposed ([16](spec/decision-records/DR-0001-target-spec.md#residual-16)) |
| `MODE` Light-load behaviour | PFM pulse-skipping with zero-current detection; PWM above | same | Proposed ([17](spec/decision-records/DR-0001-target-spec.md#residual-17)) |
| `FSW` Switching frequency | 2.0 MHz ± 15 % with fixed trim over PVT at the upper CCM bracket endpoint, rated load and eligible tabulated `VACC` loads. Coverage between tested loads stays open | 4.0 MHz ± 15 % under the corresponding stretch conditions | Proposed ([5](spec/decision-records/DR-0001-target-spec.md#residual-5), [15](spec/decision-records/DR-0001-target-spec.md#residual-15), [20](spec/decision-records/DR-0001-target-spec.md#residual-20)) |
| `TRIM-F` Frequency trim | one-time at 27 °C and VIN 3.3 V, ≥ ±30 % of nominal, ≥ 32 distinct frequencies (31 steps), largest gap ≤ 2 % of tier nominal | same | Proposed ([5](spec/decision-records/DR-0001-target-spec.md#residual-5), [20](spec/decision-records/DR-0001-target-spec.md#residual-20)) |
| `ILRIP` Inductor ripple (derived) | 0.07 – 0.46 A p-p | 0.075 – 0.50 A p-p | Proposed ([17](spec/decision-records/DR-0001-target-spec.md#residual-17)) |
| `RON` Power-stage on-resistance | reported, post-layout with extracted metal (expected ≈ 0.23 Ω HS / 0.22 Ω LS at 3.3 V) | reported | Proposed ([3](spec/decision-records/DR-0001-target-spec.md#residual-3), [7](spec/decision-records/DR-0001-target-spec.md#residual-7)) |
| `EFF` Peak conversion efficiency | ≥ 86 % at 3.3 V → 1.8 V, 100 mA, including wires and extracted metal, excluding inductor core and AC loss | ≥ 90 % at the same point, integrated over whole bursts in PFM | Proposed ([3](spec/decision-records/DR-0001-target-spec.md#residual-3)) |
| `EFF-LOAD` Efficiency at full load, all corners | reported (no floor ratified) | reported | Proposed ([4](spec/decision-records/DR-0001-target-spec.md#residual-4)) |
| `VRIP` Output voltage ripple (CCM) | ≤ 20 mVpp at 1.8 V, 20 MHz bandwidth, on the 17 target fixtures in spec §0.1 | ≤ 20 mVpp on the 17 stretch fixtures | Proposed ([12](spec/decision-records/DR-0001-target-spec.md#residual-12), [17](spec/decision-records/DR-0001-target-spec.md#residual-17)) |
| `VRIP-PFM` Output voltage ripple (PFM) | ≤ 54 mVpp at 1.8 V over confirmed bursts on the 17 target fixtures, including at 90 % of each fixture’s measured boundary load | ≤ 27 mVpp on the 17 stretch fixtures with the same method | Proposed ([12](spec/decision-records/DR-0001-target-spec.md#residual-12), [17](spec/decision-records/DR-0001-target-spec.md#residual-17)) |
| `IQ` Quiescent current (no-load / PFM) | ≤ 60 µA at 27 and 125 °C across all four VIN values | ≤ 25 µA at the same points | Proposed ([9](spec/decision-records/DR-0001-target-spec.md#residual-9), [18](spec/decision-records/DR-0001-target-spec.md#residual-18)) |
| `IQ-SD` Shutdown current | ≤ 1 µA at 27 °C and ≤ 10 µA at 125 °C, both at VIN 3.0 and 5.5 V | ≤ 0.5 µA and ≤ 5 µA at the same points | Proposed ([18](spec/decision-records/DR-0001-target-spec.md#residual-18)) |
| `TRAN` Load-step transient | 10 % → 90 % step: ≤ 10 % deviation, back within ±2 % of the settled output in 50 µs. Arbitrary step phase awaits a bound | ≤ 5 % deviation, back within ±1 % of the settled output in 25 µs at the specified trigger phases | Proposed ([17](spec/decision-records/DR-0001-target-spec.md#residual-17)) |
| `TRAN-LINE` Line-step transient | ≤ 5 % deviation, back within ±2 % of the settled output in 100 µs. Arbitrary step phase awaits a bound | same | Proposed ([17](spec/decision-records/DR-0001-target-spec.md#residual-17)) |
| `LOOP` Control and stability | Voltage-mode PWM, type-III, PM ≥ 45°, GM ≥ 10 dB, every unity crossing within 100–200 kHz, stable closed-loop poles. CCM cross-check at 237.5 ↔ 250 mA | 200–400 kHz, 475 ↔ 500 mA | Proposed ([17](spec/decision-records/DR-0001-target-spec.md#residual-17), [20](spec/decision-records/DR-0001-target-spec.md#residual-20)) |
| `DT` Dead time and shoot-through | 3–20 ns at corner thresholds, zero overlap, ≤ 0.25 nC direct shoot-through per edge. Positive low-side on-time at high duty | 2–10 ns, same charge, overlap and high-duty tests | Proposed ([8](spec/decision-records/DR-0001-target-spec.md#residual-8), [15](spec/decision-records/DR-0001-target-spec.md#residual-15), [20](spec/decision-records/DR-0001-target-spec.md#residual-20)) |
| `SS` Soft start | 100 µs – 1 ms to 90 % of setpoint, ≤ 54 mV drop from running peak on filtered VOUT, ≤ 3 % unfiltered overshoot | 50 µs – 500 µs, ≤ 27 mV drop, same overshoot limit | Proposed ([18](spec/decision-records/DR-0001-target-spec.md#residual-18)) |
| `OCP` Cycle-by-cycle current limit | 0.55–1.4 A high-side trip, ≤ 2.0 A inductor peak on every pulse of the named short-onset and startup tests (§0.4). Arbitrary onset awaits a bound | 0.9–2.2 A trip, ≤ 3.0 A actual peak | Proposed ([14](spec/decision-records/DR-0001-target-spec.md#residual-14), [20](spec/decision-records/DR-0001-target-spec.md#residual-20)) |
| `UVLO` Undervoltage lockout | First powered release ≥ 2.4 V, sustained release ≤ 2.8 V, hysteresis ≥ 100 mV (spec §0.4) | same | Proposed ([18](spec/decision-records/DR-0001-target-spec.md#residual-18)) |
| `TSD` Thermal shutdown | system thermal protection required, sized from fault dissipation (2.0 A inductor peak limit) | 150 °C trip, 10 – 25 °C hysteresis | Proposed ([14](spec/decision-records/DR-0001-target-spec.md#residual-14)) |
| `AREA` Area (macro incl. power switches) | ≤ 0.65 mm² | ≤ 0.40 mm² | Proposed ([3](spec/decision-records/DR-0001-target-spec.md#residual-3), [19](spec/decision-records/DR-0001-target-spec.md#residual-19)) |
| `AREA-EFF` Layout efficiency | utilization ≥ 0.40; dead margins ≤ 20 µm; largest empty region ≤ 15 %; tight bbox | ≥ 0.50; ≤ 10 µm; ≤ 8 % | Proposed ([19](spec/decision-records/DR-0001-target-spec.md#residual-19)) |
| `EM` Electromigration budget | LEF DC limits × 0.8, VIN-to-HS sized from 250 mA and graded at worst extracted currents. Pending 125 °C qualification and li1/licon limits (DR-0001 §5.4) | same method with 500 mA initial VIN-to-HS sizing | Proposed ([6](spec/decision-records/DR-0001-target-spec.md#residual-6), [19](spec/decision-records/DR-0001-target-spec.md#residual-19)) |
| `PKG` Package model | 2 uncoupled bond wires per power net (0.10 Ω, 2 nH each, typ) | 4 uncoupled wires per net | Proposed ([11](spec/decision-records/DR-0001-target-spec.md#residual-11)) |
| `PVT` PVT corner set | 5 MOS corners × −40/27/125 °C × 4 VIN points = 60 device points (plus 72 device R/C points and 12 separate trim calibrations where required, and 21 C-skew high-duty `DT` points with 7 trim calibrations). Cross post-layout electrical grades with five interconnect extractions. The ripple grades cover the 17 tuples in spec §0.1. Deterministic `LOOP`, `TRAN` and `TRAN-LINE` cover only the 145 fixtures in spec §0.2. | same | Ratified |
| `MC` Statistical matrix | Mismatch Monte Carlo N ≥ 300 in 9 cells at 3.3 V, with the same dies in 9 high-duty `DT` cells at 3.0 V plus 6 `sf_mm`/`fs_mm` skew cells (same die count and seed list) and 18 frequency cells across 3.0 and 5.5 V; process Monte Carlo N ≥ 300. Qualified joint process/mismatch runs use N ≥ 300 per cell, with the same dies at −40/27/125 °C and 3.3 V and in 6 frequency replays across 3.0 and 5.5 V. Sample mean ± 3s grades cover only the sampled cohort, using reciprocal linear gain margin for `LOOP`. The statistical `VACC` grade covers the all-typical fixture at VIN 3.3 V only. C-full covers the VIN endpoints deterministically (spec §0.5). At high duty, `sf_mm`/`fs_mm` use nominal R/C. The timing grade for skewed R/C with local mismatch stays open pending a demonstrated bound. | same | Ratified |
| `SIGNOFF` Signoff | DRC, LVS, EM-checked, post-layout re-verified | same | Proposed ([6](spec/decision-records/DR-0001-target-spec.md#residual-6), [19](spec/decision-records/DR-0001-target-spec.md#residual-19)) |

The EE and market reviewers independently record their reviews against the
PR's current head using centrally pinned instructions. Neither reviewer may
have authored the PR or the design. The operator ratifies the reviewed head
through `2am/ratification`. A new push restarts review. Changing a row later
requires a new decision record under `spec/decision-records/`.

## Reproducing the results

No result here backs a spec row: the converter targets are proposed and the
committed simulations are a characterization of the power stage. These are
the results the repository does produce. Run the commands from the
repository root.

**Unit tests and repo-hygiene checks** (Python 3, Git and npm; this is what CI
runs):

```
npm run check:ci
```

**Signoff grade** against the design-evidence checklist
([signoff/README.md](signoff/README.md)), with the klayout-tools release CI
pins. The first command exits 3 while any T1 item is `unmet`, which is
expected. The second exits 0 if the committed report still reproduces:

```
uvx --from klayout-tools==0.10.10 klt signoff --manifest signoff/block-manifest.json
uvx --from klayout-tools==0.10.10 klt signoff --manifest signoff/block-manifest.json --check signoff/signoff-report.json
```

**Smoke bench**, an ideal-switch check of the toolchain and measurement
pipeline that writes no evidence. It needs the pinned PDK and ngspice
([sim/README.md](sim/README.md)) and prints `SKIP` without them:

```
cd sim && python3 -m harness.cli smoke
```

**Half-bridge netlist**: the committed netlist must match its schematic. The
first command regenerates it after a schematic change; the second is the
staleness gate (`klt`, `xschem` and the pinned PDK; exit 0 `match`, exit 3
`drifted`). The unit tests run the gate both ways when those tools are
installed and skip, with the reason printed, when they are not:

```
klt netlist design/half_bridge/half_bridge.sch -o design/half_bridge/half_bridge.spice --block --pdk sky130A --rcfile design/xschemrc --relative-paths --canonical-wrap
klt netlist design/half_bridge/half_bridge.sch -o design/half_bridge/half_bridge.spice --block --pdk sky130A --rcfile design/xschemrc --relative-paths --canonical-wrap --check
```

**Power-stage characterization**, the committed record under
`sim/powerstage/records/` ([sim/powerstage/README.md](sim/powerstage/README.md)).
It needs the pinned PDK, ngspice and `klt` with the batch fleet, and writes a
new append-only record each run; `--quick` runs its three comparison points
and writes nothing. The command exits 1 because the record is `fail`: the HS
gate-drain screening threshold is exceeded at VIN 5.0 and 5.5 V during the
dead time, which the record explains:

```
cd sim && python3 -m harness.cli powerstage
cd sim && python3 -m harness.cli powerstage --quick
```

**Layout device-recognition smoke.** To regenerate the DRC, extraction and
LVS reports for the 5 V transistor pair, run the following with the pinned
sky130A PDK installed. The runner writes a new record under
`layout/smoke/reports/`. See the [layout setup instructions](layout/README.md#running-it).

```
python3 layout/smoke/run_smoke.py --klt "uvx --from klayout-tools==0.10.10 klt"
```

**Layout PDK-deck DRC.** To regenerate the thick-oxide DRC evidence (the
PDK's own `sky130A.lydrc` with `FEOL` enabled, on that same layout and on a
planted violation), run the following; it needs the standalone `klayout`
application on `PATH` and writes a new record under
`layout/smoke/reports/pdk-drc/`. See [which deck power-stage layout must
pass](layout/README.md#the-deck-power-stage-layout-must-pass).

```
python3 layout/smoke/run_pdk_drc.py --klt "uvx --from klayout-tools==0.10.10 klt"
```

## Repo layout

```
design/        schematics (xschem) and their derived netlists
layout/        physical verification (DRC/LVS) + its tooling; artifact locations set by the adopted flow
measurements/  silicon characterization (empty until tape-out)
signoff/       signoff manifest, item attestations, graded report, hygiene checks
sim/           analog testbenches + PVT corner results
spec/          target specification + decision records
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
