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
