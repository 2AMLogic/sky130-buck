# VDRV clamp records

Append-only records of `design/vdrv_clamp.sch` over the block's C-full grid,
written by `python3 -m harness.cli vdrv <experiment>` (`sim/harness/vdrv.py`;
the grid runs on the batch fleet unless `--backend local`).
Each DC, pulse and ramp run checks every clamp MOSFET against the spec §0.6 device
windows and checks the rail against `vdrv.rail_checks()`. A completed run
can report `fail` when the simulated circuit exceeds a limit. The design
note gives the circuit and loading assumptions. [Design note](../../../design/README.md)

All benches use an ideal 1.20 V `VREF`. The DC, pulse and ramp fragments contain the
corresponding DUT netlist verbatim and the stimulus. The issue #25 records use
the four-pin clamp with `VGND` tied to bench ground. The 1 ns companions
ran on the fleet. The 0.5 ns and 0.25 ns ramps used local ngspice 47,
the same pinned sky130A PDK and `sim/spiceinit`.

| Experiment | Record (issue #25 baseline) | Grid | Headline |
|---|---|---|---|
| `rail-dc` | [20261228-204827-9a9fc9a](20261228-204827-9a9fc9a.md) | 60 | No-load rail equals `VIN` at 3.0 and 3.3 V. **Misses the 5.0 V target at all 15 points at `VIN` 5.5 V**: 5.0025 to 5.0275 V (max `fs`/125 °C). Quiescent current 3.0 to 12.7 µA, over the 2 µA remainder at every point. |
| `rail-pulse` | [20261228-205044-576b50f](20261228-205044-576b50f.md) | 60 | Both charges at 2 MHz. At `VIN` 3.0 V the rail spans 2.702 to 3.000 V. At 5.5 V it spans 2.767 to 5.499991 V, with 2.536 to 2.732 V peak to peak. |
| `rail-pulse-ls` | [20261228-205306-7216e2b](20261228-205306-7216e2b.md) | 30 | LS alone gives 0.058 to 0.095 V peak to peak at `VIN` 3.0 V and 0.893 to 1.358 V at 5.5 V. |
| `vin-startup` | [20261228-214546-b38b069](20261228-214546-b38b069.md) | 60 | 0 to VIN at 1 V/µs. The 45 points ending at or below 5.0 V never cross either threshold in the three sampled runs. All 15 ending at 5.5 V cross both. |
| `vin-step` | [20261228-214721-211fd0c](20261228-214721-211fd0c.md) | 15 | 3.0 to 5.5 V at 1 V/µs. Every point crosses 5.0 V once and 5.5 V twice at each resolution. |

Each Summary gives the min, max and mean over the grid. The pulse records
also include a Points table. The raw ngspice logs and composed decks for
all records are under `corners/<record-id>/`.

To compare a revised DC or pulse bundle with its matched issue #25 baseline,
run `python3 -m harness.vdrv_compare vdrv-clamp/corners/<id>` from `sim/`.
The CSV includes per-point before, after and signed change. It reports DC
draw relative to the 2 µA remainder, or pulse minimum, loaded peak, ripple
and both voltage threshold flags. It checks the stimulus, corner set,
charges and observation windows before comparing measurements.

## Issue #45 revised clamp: matched results

All records below ran on the batch fleet at commit `f20d00b`, DUT SHA-256
`b573c020…e6`, over the same grids, stimuli and windows as the issue #25
baseline. These observations claim no spec row.

| Experiment | Revised record | Grid |
|---|---|---|
| `rail-dc` | [20261231-024402-f20d00b](20261231-024402-f20d00b.md) | 60 |
| `rail-pulse` | [20261231-024614-f20d00b](20261231-024614-f20d00b.md) | 60 |
| `rail-pulse-ls` | [20261231-024616-f20d00b](20261231-024616-f20d00b.md) | 30 |
| `vin-startup` 1 / 0.5 / 0.25 ns | [coarse](20261231-024632-f20d00b.md), [middle](20261231-024619-f20d00b.md), [fine](20261231-024635-f20d00b.md) | 60 each |
| `vin-step` 1 / 0.5 / 0.25 ns | [coarse](20261231-024625-f20d00b.md), [middle](20261231-024622-f20d00b.md), [fine](20261231-024629-f20d00b.md) | 15 each |
| `loop-ac-baseline` (issue #25 DUT) | [20261231-024641-f20d00b](20261231-024641-f20d00b.md) | 60 |
| `loop-ac` (revised DUT) | [20261231-024638-f20d00b](20261231-024638-f20d00b.md) | 60 |

Per-point tables, each reproduced by a test in `sim/tests/test_vdrv.py`:
[DC](rail-dc-compare-20261231.csv), [both charges](rail-pulse-compare-20261231.csv),
[LS charge](rail-pulse-ls-compare-20261231.csv),
[ramps](ramps-20261231.csv) (`python3 -m harness.vdrv_ramps` on the three
start-up then three line-step bundles, coarse to fine),
[baseline margins](loop-margins-baseline-20261231.csv) and
[revised margins](loop-margins-revised-20261231.csv).

### DC rail and quiescent current

Ranges over the 15 process and temperature points at each `VIN`.

| `VIN` | Rail before (V) | Rail after (V) | IQ before (µA) | IQ after (µA) |
|---|---|---|---|---|
| 3.0 V | 3.000 | 3.000 | 3.00 to 3.55 | 0.50 to 0.56 |
| 3.3 V | 3.300 | 3.300 | 3.45 to 4.02 | 0.56 to 0.64 |
| 5.0 V | 4.997 to 5.000 | 4.883 to 4.901 | 9.09 to 10.51 | 1.16 to 1.45 |
| 5.5 V | 5.002 to 5.028 | 4.883 to 4.900 | 10.74 to 12.72 | 1.37 to 1.74 |

All 60 points are at or below 5.0 V and inside the 2 µA remainder (at least
0.26 µA spare). The cost is up to 0.12 V of gate drive at `VIN` 5.0 V.

### Rail under the pulsed load

| Case, `VIN` 5.5 V | Before (V p-p) | After (V p-p) | Minimum rail after (V) | Loaded peak after (V) |
|---|---|---|---|---|
| Both charges | 2.536 to 2.732 | 0.665 to 0.702 | 4.045 to 4.236 | 4.884 to 4.901 |
| LS charge | 0.893 to 1.358 | 0.216 to 0.318 | 4.396 to 4.653 | 4.883 to 4.900 |

No loaded peak exceeds 5.0 V or 5.5 V at any point. At low `VIN` no minimum
gets worse (both charges: up 20 to 86 mV at 3.0 V). The LS minimum is 45 to
72 mV **worse** at the five 125 °C/5.5 V points.

### Loop response

Loads of 0, 0.16 and 0.70 mA stand for no load, the mean LS-only current and
the mean combined current (see "Issue #45 loop measurement" below). Neither
DUT has a non-positive margin at any sampled crossing. The table gives the
smallest margin over the 15 points. "none" means `|T|` stays below 1 across
the sweep, so phase margin is undefined. That is every point at `VIN` 3.0 and
3.3 V (dropout, where the loop is not regulating), and 9 baseline no-load
points at 5.0 V. Gain margins in dropout are all above 120 dB.

| Load | `VIN` | PM before | GM before | PM after | GM after |
|---|---|---|---|---|---|
| none | 5.0 V | 95° (9 of 15 none) | 32 dB | 52° | 42 dB |
| none | 5.5 V | 8.8° | 9.9 dB | 49° | 42 dB |
| 0.16 mA | 5.0 V | 108° | 50 dB | 89° | 9.4 dB |
| 0.16 mA | 5.5 V | 0.5° | 0.2 dB | 49° | 7.7 dB |
| 0.70 mA | 5.0 V | 122° | 60 dB | 127° | 9.0 dB |
| 0.70 mA | 5.5 V | 9.5° | 2.2 dB | 32° | **4.0 dB** |

The revised clamp is below the bench's 45° / 6 dB screen at some 0.70 mA
points at 5.5 V, so its loop records read `fail`.

**Correction to the per-point screen.** The loop records above graded the
sampled scalars. In [the revised record](20261231-024638-f20d00b.md), that
passed `fs`/27 °C/5.5 V at 0.70 mA on gain margin: the first sample past
−180° reads 6.12 dB, while the margin at the crossing, from the same trace,
is **5.78 dB**, below the 6 dB screen. That point fails too, making 10 gain-
margin failures rather than the 9 the record lists. No phase-margin result,
and no result in the baseline record, changes. The margins in the table above
and in the CSVs were already taken at the crossings. Later runs grade them
(`harness.vdrv_margins.grade_at_crossings`).

### Ramps

**Start-up is much slower.** At 59 of 60 points the rail is still more than
50 mV below its DC value when the observation window ends (`fs`/125 °C/5.5 V
is 8 mV below). The issue #25 clamp reached `VIN` within 6 µV at 3.0 and 3.3 V.

| Startup to | Rail at the end of the window, 0.25 ns (V) |
|---|---|
| 3.0 V | 1.97 to 2.56 |
| 3.3 V | 2.27 to 2.85 |
| 5.0 V | 3.82 to 4.44 |
| 5.5 V | 4.27 to 4.89 |

No start-up point spends any time above 5.0 V or 5.5 V at any resolution
(all 60 inside on both). One unrecorded local probe of `sf`/−40 °C/5.5 V,
extended at a 20 ns step, reached 4.8 V at 139 µs. That is longer than the
100 µs minimum of the proposed target-tier `SS` row, so power-stage
sequencing needs to account for it. The readiness pair below now records
that point: 139.227 µs at 20 ns and 139.230 µs at 10 ns.

| Line step 3.0 to 5.5 V, 15 points | 1 ns | 0.5 ns | 0.25 ns | State |
|---|---|---|---|---|
| Time above 5.0 V (µs) | 2.995 to 2.997 | 2.996 to 2.997 | 2.995 to 2.997 | 15 outside |
| Time above 5.5 V (µs) | 0 to 2.054 | 0 to 2.054 | 0 to 2.054 | 7 outside, 8 inside |

The sampled peak is 5.5 V within 1 µV (largest excess 0.62 µV; baseline
51 µV). At no load the rail has no fast discharge path, so it follows the
step up and is still at 5.500 V when the window ends. The baseline ended at
5.493 to 5.500 V. These are sampled times. This revision did not replay the
decks to bracket each crossing as was done for issue #25.

### Device windows

- **DC and both pulse benches:** every terminal of every clamp MOSFET is
  inside its §0.6 window. The smallest `EA_OUT` is 0.20 V above die ground.
- **Line step, amplifier output:** inside (`EA_OUT` at least 0.29 V).
- **Start-up, amplifier output:** the strict screen reports `EA_OUT`, the
  sink drains (`XM_MIR2`, `XM_EAPD`), `XM_MIRP2` and the `XM_PASS` gate as
  outside or open. Every such excursion is at most 7.6e-14 V in magnitude, far
  below ngspice's default 1 µV voltage tolerance. We classify these as solver
  noise about a 0 V bound, not a resolved excursion. The other femtovolt rows
  in the CSV are the same.
- **`XM_IN1` `VGS` (new with this revision):** this PFET's gate rises above
  its source during ramps, up to +1.09 V on start-up (`VIN` 5.0 and 5.5 V,
  and smaller elsewhere) and +0.19 V on the line step (7 points). The window
  is −5.5 to 0 V. The issue #25 clamp had no resolved excursion here.
  This is a **known deviation**, open rather than passed. The excursion is
  across the gate insulator, not a junction, and 1.09 V is well below the
  window's 5.5 V magnitude; the polarity turns the PFET further off. §0.6
  gives a documented SPICE operating range, so that magnitude argument does
  not qualify the reverse polarity. `VABS` stays open for this terminal until
  device data covers it or a design revision removes it. Its `VBS` goes below
  the window by at most 3.1e-13 V (solver noise), so these records show no
  resolved forward bias of its source junction.
- **`XM_IN2` `VGS` = +1.2 V** on start-up at all 60 points: unchanged, the ideal
  `VREF` present at `VIN` = 0.
- **`XM_PASS` `VDS`** on the line step: up to +0.62 µV at 7 points.

Point-by-point classification is in the [ramp table](ramps-20261231.csv).
`iq_a` rows that fail in the ramp records (up to 5.1 µA on start-up, and
2.005 µA at `ss`/−40 °C on the step) average the last 0.5 µs, while the rail is
still charging or just after the step. The `rail-dc` record is the quiescent
measurement.

## Issue #56 rail readiness: paired 500 µs power-on runs

Collected for issue #56 by issue #59. Both records ran on the batch fleet
from a clean checkout of commit `3f5742b`, DUT SHA-256 `b573c020…e6` (the
issue #45 clamp), over the 60 C-full points. The two bundles hold the same
frozen fragment, and each pair of decks differs only in the `tran` line.
These observations claim no spec row.

| Experiment | Maximum timestep | Record | Fleet job | Grid | Status |
|---|---|---|---|---|---|
| `vin-ready` | 20 ns | [20270101-183242-3f5742b](20270101-183242-3f5742b.md) | `klt-sim-63719074fc5e` (c7i.4xlarge) | 60 of 60 completed | `fail` |
| `vin-ready-10ns` | 10 ns | [20270101-184848-3f5742b](20270101-184848-3f5742b.md) | `klt-sim-2cd83e06a40b` (m6i.4xlarge) | 60 of 60 completed | `fail` |

The bench is the issue #45 start-up stimulus (`VIN` held at 0 for 0.5 µs,
then 1 V/µs to its final value) observed to 500 µs, unloaded, with an ideal
1.20 V `VREF` from t = 0. The threshold is `min(final VIN − 0.10 V, 4.80 V)`
and times are from transient zero. Each record's Points table gives the
threshold, the first upward crossing, the crossing that holds through the
end, and the end rail at every point.

Every point crosses its threshold in both runs and stays above it to
500 µs. Neither record contains a −1, and the first crossing is the held
crossing at all 60 points.

| `VIN` | Threshold (V) | Ready, 20 ns (µs) | Ready, 10 ns (µs) | Largest change (ns) | End rail (V) |
|---|---|---|---|---|---|
| 3.0 V | 2.90 | 52.516 to 67.686 | 52.516 to 67.685 | 0.42 | 3.000 |
| 3.3 V | 3.20 | 55.077 to 64.971 | 55.076 to 64.971 | 0.60 | 3.300 |
| 5.0 V | 4.80 | 138.568 to 160.623 | 138.570 to 160.625 | 2.60 | 4.883 to 4.901 |
| 5.5 V | 4.80 | 6.243 to 139.227 | 6.243 to 139.230 | 5.80 | 4.883 to 4.900 |

The slowest point is `sf`/27 °C/5.0 V: 160.623 µs at 20 ns and 160.625 µs
at 10 ns. The largest change between the two runs at any point is 5.8 ns
(`ss`/125 °C/5.5 V). At `VIN` 5.5 V, `fs` and `ff` at 125 °C are ready at
6.2 and 6.6 µs, and the other 13 points take 104.7 to 139.2 µs.
`ReadyRecordTests` in `sim/tests/test_vdrv.py` reproduces this table from
the two bundles.

Both records read `fail`. Their failing rows (1,765 at 20 ns, 1,787 at
10 ns) are kept as reported:

- `xm_in2_vgs_max` is +1.2 V at all 60 points: the ideal `VREF` is present
  while `VIN` is 0.
- `xm_in1_vgs_max` exceeds 1 µV at the same 32 points in both runs, from
  0.016 to 1.087 V.
- Every other failing row, including `ea_out_min_v` at all 60 points, is an
  excursion about a 0 V bound of at most 4.3e-14 V (20 ns) or 5.1e-14 V
  (10 ns).

The rail peaks at 4.901 V or less, and no point spends time above 5.0 V or
5.5 V. The comparison with the `SS` rows and the sequencing decision are in
the conclusion below.

`corners/20270101-175629-3f5742b/` and `corners/20270101-181237-3f5742b/`
are two earlier `vin-ready` submissions that the fleet refused for capacity
(`batch_no_capacity`) before any deck ran. They are marked `INCOMPLETE`,
hold only the frozen inputs and the refusal, and have no record.

## Issue #56 conclusion: the rail against the `SS` rows

**Decision: (a), power-stage sequencing accommodates the rail.** The clamp is
not revised for start-up time. The power stage waits for the rail, and the
[design note](../../../design/README.md#start-up-sequencing-issue-56) states
the numbers it is tested against. No spec row is claimed and no bound in
`spec/` changes.

The figures below come from the [per-point table](ready-20270101.csv). From
`sim/`, with the 20 ns bundle first:

```sh
python3 -m harness.vdrv_ready \
  vdrv-clamp/corners/20270101-183242-3f5742b \
  vdrv-clamp/corners/20270101-184848-3f5742b
```

At each point the table takes the later of the two runs and counts from the
start of the `VIN` ramp, 0.5 µs after transient zero. `ReadyConclusionTests`
in `sim/tests/test_vdrv.py` reproduces the table and the figures here, reads
the `SS` bounds from `spec/target-spec.md`, and checks that both bundles
hold the clamp netlist now in `design/`.

### Comparison

`SS` times filtered **VOUT** reaching 90 % of the setpoint (spec §0.4). Its
minimum and maximum are both bounds, and its typical value is not. The
rail's time is not a VOUT time. It is the earliest the power stage can start
switching from a settled rail.

| | Target `SS` (P-T) | Stretch `SS` (P-S) |
|---|---|---|
| Row: min / typ / max | 100 µs / 500 µs / 1 ms | 50 µs / 250 µs / 500 µs |
| Points where the rail is ready after the min | 28 of 60 | 58 of 60 |
| Points where the rail is ready after the typ | 0 of 60 | 0 of 60 |
| Points where the rail is ready after the max | 0 of 60 | 0 of 60 |
| Slowest rail, `sf`/27 °C/5.0 V | 160.125 µs | 160.125 µs |
| Slowest rail as a share of the max | 16.0 % | 32.0 % |
| Left before the max at the slowest point | 839.875 µs | 339.875 µs |
| Left before the typ at the slowest point | 339.875 µs | 89.875 µs |

| `VIN` | Rail ready, from the start of the ramp (µs) | Ready after 100 µs | Ready after 50 µs |
|---|---|---|---|
| 3.0 V | 52.016 to 67.186 | 0 of 15 | 15 of 15 |
| 3.3 V | 54.577 to 64.471 | 0 of 15 | 15 of 15 |
| 5.0 V | 138.070 to 160.125 | 15 of 15 | 15 of 15 |
| 5.5 V | 5.743 to 138.730 | 13 of 15 | 13 of 15 |

- **A late rail does not breach the minimum.** The minimum forbids VOUT
  rising too fast, and waiting for the rail only delays VOUT. The rail does
  not enforce the minimum either: at `fs`/125 °C/5.5 V it is ready 5.743 µs
  after the ramp starts. The soft-start ramp has to meet the minimum on its
  own.
- **The maximum is the bound the rail uses up.** The stretch tier is the
  tighter case: 339.875 µs of its 500 µs remain at the slowest point,
  against 839.875 µs of the target tier's 1 ms.
- **Timestep.** Halving the step moves the ready time by at most 5.8 ns at
  any point and 1.5 ns at the slowest point. The smallest remaining window
  is 339.875 µs. This is a two-resolution comparison, not the three-step
  screen of spec §0.4.

### Why the clamp is kept

The rail reaches no `SS` bound at any recorded point. Start-up time alone
therefore gives no reason to reopen the issue #45 results (DC rail, ripple,
quiescent current and loop margins), which a faster clamp would have to
earn again. Option (b) stays available if a full start-up run shows the
remaining window is too short. If the clamp netlist changes for any reason,
this pair has to be re-run: `ReadyConclusionTests` fails once
`design/vdrv_clamp.spice` differs from the netlist in the bundles.

### What was assumed

| Subject | In these records | Consequence |
|---|---|---|
| UVLO release | None is modelled. Times count from the start of the `VIN` ramp, before any UVLO can release. | The `SS` clock starts at UVLO release, so the rail takes no more of the window than the figures above. A release in the proposed 2.4 to 2.8 V band comes at least 2.4 µs into this ramp. That is not credited. |
| `VREF` availability | An ideal 1.20 V source, present from t = 0 while `VIN` is still 0 V. | No reference can be present earlier than that. How a real reference's start-up changes these times is unmeasured, because the block's reference is not designed (DR-0001 residual 1). |
| Rail before an enable start | Not assumed to be up. | The gate applies to the enable start as well. The time from EN to the gate is unmeasured (see below). |
| Load on the rail | None: no gate charge and no gate-driver standby current. | The gate keeps the gate charge off the rail during the wait. The drivers' standby draw on the rail stays, and it is not in these times. |
| Corners | C-full, 60 points. | `SS` is also graded on C-rc. On-chip resistors and MIM capacitors set the clamp's bias and compensation, C-rc moves both, and no C-rc readiness run exists. |

**Enable start.** Spec §0.4 holds `VIN`, ramps EN and starts the clock at EN
50 %. The clamp has no enable and runs whenever `VIN` and `VREF` are
present, so whether the rail is up at EN depends on what shutdown does to
the clamp. The records do not support assuming it stays up. Left running
with EN low, the clamp alone would draw its recorded no-load current at the
graded `IQ-SD` cells ([no-load DC record](20261231-024402-f20d00b.md), five
process corners per cell):

| `IQ-SD` cell | Clamp draw (µA) | Proposed target bound | Proposed stretch bound |
|---|---|---|---|
| 27 °C, `VIN` 3.0 V | 0.510 to 0.550 | 1 µA | 0.5 µA |
| 27 °C, `VIN` 5.5 V | 1.450 to 1.647 | 1 µA | 0.5 µA |
| 125 °C, `VIN` 3.0 V | 0.502 to 0.535 | 10 µA | 5 µA |
| 125 °C, `VIN` 5.5 V | 1.374 to 1.539 | 10 µA | 5 µA |

That is above the target bound at all five 27 °C/5.5 V points and above the
stretch bound at all ten 27 °C points, before any other block is counted.
The rail is therefore treated as down before an enable start. No bench here
holds `VIN` and then starts the clamp, and a power-on time does not stand
for that condition. The enable-start delay has to be measured once the
clamp has a shutdown path.

### What stays open

- **Block-level `SS` is ungraded in both tiers** and stays Proposed. Grading
  it needs a full start-up run of the integrated converter that gives, on
  one trace, the UVLO release or EN midpoint, the first SW pulse with the
  rail voltage at that pulse, and the filtered VOUT crossing, with the
  row's drop, overshoot and inductor-peak checks. Nothing here measures
  VOUT.
- **The enable start, the real reference, C-rc and the loaded rail**, as
  listed above.
- **Both readiness records still read `fail`.** This conclusion does not
  change that.
  - `xm_in2_vgs_max` = +1.2 V at all 60 points is the `VREF` assumption
    above: the bench applies the reference to an input pair that has no
    supply yet. A reference that rises with `VIN` is not simulated here, so
    the row stays failed and is not waived.
  - `xm_in1_vgs_max` (0.016 to 1.087 V at 32 points) is the known deviation
    recorded for issue #45, with the same 1.09 V maximum over the 500 µs
    window. Keeping the clamp keeps this excursion. It stays open under
    `VABS` until device data covers it or a revision removes it.
  - Every other failing row is at most 5.1e-14 V about a 0 V bound, the
    solver-noise class described under "Device windows".

## Issue #45 loop measurement

The large-signal records above are the issue #25 baseline. At each C-full
point, `loop-ac-baseline` takes the original DUT from the frozen no-load DC
record and verifies its digest. `loop-ac` uses the current design netlist.
Each bench uses 0, 0.16, and 0.70 mA of constant load. The two
nonzero values correspond to 80 and 350 pC per 500 ns, respectively,
representing the LS-only and combined pulse cases. The pulse benches use
the measured charge at each point.

The bench splits the OTA feedback gate from the divider tap and reconnects
them with a series source of zero DC voltage. A parallel test current also
has zero DC value. The gate, divider and their parasitics retain their
original DC connection and loading. The log includes the rail and gate
operating voltages at each load. All supplies and the reference are AC ground.

1. Drive the series source with 1 V AC, positive at the gate, and measure
   both gate and tap voltage.
2. Short the series source for AC and inject 1 A AC from ground into the
   tap. Measure the current through the short, positive from gate to tap.
3. With these unit-normalized responses the return difference is
   `1 + T = 1 / (gate_voltage − short_current)`. Since
   `gate_voltage − tap_voltage = 1` in the first test,
   `T = (short_current − tap_voltage) / (gate_voltage − short_current)`.
   The current test accounts for loading and reverse transmission at the cut.

From `sim/`, run `python3 -m harness.vdrv_margins vdrv-clamp/corners/<id>`
on each completed loop bundle to emit one CSV row per observed unity or
negative-real crossing, with frequency bracket, signed margin and a flag
for non-positive values. The sweep uses 100 intervals per decade from
1 Hz through 1 GHz. A blank margin means no crossing was observed in the
band. At a dropout operating point the low-frequency gain can be below
unity throughout the sweep. The sampled data cannot establish an infinite
gain margin or exclude a contact between samples. The scalar bench screens
over frequency ranges are separate from the margins at the crossings.

## Ramp crossings

The three runs at each point use the same frozen DUT, stimulus, model
section and observation window. The maximum timestep halves at each run.
The table reports observations from the sampled rails.

| Ramp | 1 ns | 0.5 ns | 0.25 ns | Peak excess above 5.5 V at VIN 5.5 V | Time above 5.0 V | Time above 5.5 V |
|---|---|---|---|---|---|---|
| Startup to 3.0, 3.3 or 5.0 V | [coarse](20261228-205512-33cc3e3.md) | [middle](20261228-214546-b38b069.md) | [fine](20261228-214903-397ab37.md) | — | 0 | 0 |
| Startup to 5.5 V | [coarse](20261228-205512-33cc3e3.md) | [middle](20261228-214546-b38b069.md) | [fine](20261228-214903-397ab37.md) | +0.45 to +51 µV | ≈3.00 µs | ≈0.92 to 1.42 µs |
| 3.0 to 5.5 V step | [coarse](20261228-205746-f70a373.md) | [middle](20261228-214721-211fd0c.md) | [fine](20261228-215042-feee098.md) | +0.66 to +51 µV | ≈3.00 µs | ≈1.63 to 2.04 µs |

At `tt`/−40 °C on startup to 5.0 V, the sampled peak stays 5.35 µV below
target and all three runs spend zero time above it. The former 2 ns run
reported a 1.55 ns excursion there. At `fs`/125 °C on the line step,
the fine peak is 0.66 µV above 5.5 V. The largest excess on both ramps
occurs at `ss`/−40 °C.

**Timing evidence.** Each deck was replayed with the pinned tools,
reproducing all 123 logged measurements before exporting the accepted
rail samples. At a final VIN of 5.5 V, the samples cross 5.0 V once and
stay above it to the end of the window. They cross 5.5 V once in each
direction. The sequence agrees at all three resolutions. For each
threshold the CSV gives the sampled peak minus the limit, each transition's
two adjacent solver times, and lower and upper durations in seconds.
The lower duration sums time between two above-limit samples. The upper
duration also includes the transition brackets. At 0.25 ns the duration
brackets are at most 0.25 ns wide for 5.0 V and 0.50 ns for 5.5 V.
These bounds apply to the sampled trace. Widening each finest duration
bracket at both ends by the largest possible change between adjacent
resolutions gives 0.920 to 1.426 µs at startup and 1.625 to 2.042 µs on
the line step above 5.5 V (outward rounded). Above 5.0 V the corresponding
range for both 5.5 V ramps is 2.997 to 3.001 µs. [Per-point event brackets](ramp-events-20261228.csv)

**Device and rail comparisons.** For consecutive measured extrema
`x0, x1, x2`, the timestep screen uses `x2 ± max(|x2 − x1|, |x1 − x0|)`.
An interval wholly within an inclusive bound is inside. An interval wholly
beyond it is outside. An interval admitting either outcome is open.
The per-point CSV names every outside and open comparison. All other
checked quantities at that point are inside this screen. [Per-point comparisons](ramp-screen-20261228.csv)

| Signed-terminal comparisons | Inside | Outside | Open |
|---|---:|---:|---:|
| Startup (112 per point × 60) | 4,972 | 1,299 | 449 |
| Line step (112 per point × 15) | 1,665 | 15 | 0 |

For example, the startup minimum `XM_BIASN1` VDS at `ff`/−40 °C/3.0 V
is negative at all three steps (−2.33, −11.1 and −1.25 fV), but the
interval includes zero. This comparison is open. On the line step the 15
outside terminal comparisons all belong to the pass PFET's positive VDS.
A separate replay applied `vecmin` and `vecmax` directly to the signed
terminal vectors with `numdgt=17`. All 8,400 interval classifications
agreed with the screen computed from the retained measurement scalars.
The per-run `fail` rows describe individual simulator outputs. This
three-step screen supplies the minimum refinement term in §0.4. The
remaining solver error has no independent bound here, so specification
signoff on these observations remains open.

To reproduce the event CSV from `sim/` in Bash:

```sh
python3 -m harness.vdrv_events --jobs 4 \
  vdrv-clamp/corners/{20261228-205512-33cc3e3,20261228-214546-b38b069,20261228-214903-397ab37} \
  vdrv-clamp/corners/{20261228-205746-f70a373,20261228-214721-211fd0c,20261228-215042-feee098} \
  > /tmp/vdrv-ramp-events.csv
diff vdrv-clamp/records/ramp-events-20261228.csv /tmp/vdrv-ramp-events.csv
```

`harness.vdrv.crossings(coarse_dir, middle_dir, fine_dir)` reproduces the
comparison groups directly from the three bundles. The record regression
checks those groups against the per-point CSV.

## Pulse load and charge checks

For each process, temperature and `VIN`, the bench integrates the saved
gate-current traces from [issue #24](../../powerstage/records/20261228-162445-d77d2e9.md#grid)
over the two turn-on windows for each switch and uses the larger magnitude.
The original drive was `min(VIN, 5 V)`. At 5.0 and 5.5 V the bench uses the
respective `VIN` rows even though both use a 5.0 V drive. The fixed charges
model the nominal gate swings throughout the run, including when the rail
droops. At `tt`/27 °C and 5.5 V, the [log](../corners/20261228-205044-576b50f/tt_27c_5.50v.log)
shows 251.854 pC HS and 78.329 pC LS, including the HS pulse at 3 µs.

The load starts at 1 µs for HS and 1.25 µs for LS, with six cycles at
2 MHz. Each pulse has a 5 ns plateau and 1 ps linear edges. Its current
is `Q / (5 ns + 1 ps)`, accounting for both edges. The LS-only bench
omits the HS source. The rail spans and averages use 2 to 4 µs, with
the loaded peak checked over 1 to 4 µs. The logs give the starting rail
(`vdrv_<switch>_<cycle>_start_v`) and the integral of each sense-source
current over its 250 ns half-cycle (`q_<switch>_<cycle>_pc`). All 900
integrals agreed with their targets within 0.00005 pC. The bench allows
0.1 pC of numerical error per pulse.

## Reading the `fail` rows

- `iq_a`: finding 1 of the design note.
- `vdrv_dc_v`: the DC target miss at `VIN` 5.5 V (finding 2).
- `vdrv_loaded_peak_v`: both pulse records miss the 5.0 V target at all
  15 points at `VIN` 5.5 V. The largest peaks are 5.499991 V with both
  charges and 5.493167 V with LS alone. Both meet the separate 5.5 V
  limit (finding 4). A local replay of the 90 pulse points reproduced every
  recorded measurement. The largest signed excess was −8.913 µV with both
  charges and −6.833 mV with LS alone.
- `xm_mir2_vds_min`, `xm_eapd_vds_min` in the pulsed records: `EA_OUT` is
  pulled below ground, to −0.042560 V (LS alone) and −0.132446 V (both charges),
  outside the NFET VDS window (finding 5).
- `xm_in2_vgs_max` = 1.2 V in `vin-startup`: the ideal `VREF` is present
  while `VIN` is still 0 V. This assumes a supply sequence the block does not
  yet define.
- At [startup, `fs`/125 °C/5.5 V](../corners/20261228-214903-397ab37/fs_125c_5.50v.log),
  ngspice prints the absolute peak as 5.5000000000 V. Taking the maximum
  after subtracting the ceiling preserves the +0.45 µV excess. The pass
  PFET sees the same positive VDS at that peak.
- Most startup terminal extrema close to a 0 V bound occur with VIN at
  zero. Consult the three-step comparisons above for their disposition.

## Superseded records

Records are kept; these are not to be read as results for the clamp.

| Record | Superseded by | Why |
|---|---|---|
| `20261228-162413-72678ab` (`rail-dc`) | `171551-dc67723` | The bench bound the DUT's pins in the wrong order (`VDRV` to the supply, `VIN` to the rail), so it measured a different circuit. It also graded no device terminal. |
| `20261228-162627-72678ab` (`vin-step`) | `171910-b28b43e` | Swapped pins. |
| `20261228-162705-72678ab` (`rail-pulse`) | `172323-b28b43e` | Swapped pins. |
| `20261228-162944-72678ab` (`rail-pulse-ls`) | `171909-b28b43e` | Swapped pins. |
| `20261228-171551-dc67723` (`rail-dc`) | `171911-b28b43e` | At `fs`/-40 °C/5.5 V `.op` converged to a non-physical solution (FB 2716 V). The bench now gives a `.nodeset` starting guess. |
| `20261228-172322-b28b43e` (`vin-startup`) | `172705-bc64bd2` | Applied the 2.5 V rail floor to a window that starts at `VIN` = 0. |
| `20261228-172323-b28b43e` (`rail-pulse`) | `175253-30f8a38` | The old current fell with instantaneous `VDRV`, reducing the charge during the pulse. The replacement uses measured turn-on charge and grades each integral and the loaded 5.0 V peak. |
| `20261228-171909-b28b43e` (`rail-pulse-ls`) | `175324-30f8a38` | Same correction for the LS-only load. |
| `20261228-172705-bc64bd2` (`vin-startup`) | `200805-13265b2` | Rounding the absolute peak hid a positive excursion at `fs`/125 °C/5.5 V. The new check subtracts 5.5 V before measuring the maximum. |
| `20261228-171910-b28b43e` (`vin-step`) | `200804-13265b2` | Same signed peak check over the full line step. |
| `20261228-171911-b28b43e` (`rail-dc`) | `204827-9a9fc9a` | DUT without a die-ground pin (returns on node 0). Every measurement is unchanged with `VGND` tied to 0. |
| `20261228-175253-30f8a38` (`rail-pulse`) | `205044-576b50f` | Same DUT change; every measurement unchanged. |
| `20261228-175324-30f8a38` (`rail-pulse-ls`) | `205306-7216e2b` | Same DUT change; every measurement unchanged. |
| `20261228-200805-13265b2` (`vin-startup`) | [214546-b38b069](20261228-214546-b38b069.md) | The 2 ns, three-pin run reported a spurious cold 5.0 V crossing. The replacement uses the die-ground DUT and a 0.5 ns step with 1 and 0.25 ns companions. |
| `20261228-200804-13265b2` (`vin-step`) | [214721-211fd0c](20261228-214721-211fd0c.md) | Same DUT and timestep refinement. The old peak excess at `fs`/125 °C was sensitive to the 2 ns step. |

`corners/20261228-163055-72678ab/` is an unfinished `vin-startup` run of the
swapped bench, marked `INCOMPLETE`; it has no record.
