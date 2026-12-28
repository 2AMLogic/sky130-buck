# VDRV clamp records (issue #25)

Append-only records of `design/vdrv_clamp.sch` over the block's C-full grid,
written by `python3 -m harness.cli vdrv <experiment>` (`sim/harness/vdrv.py`;
the grid runs on the batch fleet unless `--backend local`).
Every record is graded against the spec §0.6 device windows for every clamp
MOSFET and against the rail rows of `vdrv.rail_checks()`; a `fail` status is
a finding, not a harness fault. The design note is `design/README.md`.

All benches use an ideal 1.20 V `VREF`. Each frozen fragment contains the
committed DUT netlist verbatim and the stimulus. The replacement pulse and
ramp runs used local ngspice 47 with the pinned sky130A PDK and `sim/spiceinit`.
The startup record marks the checkout dirty because the concurrent line-step
run had already reserved its evidence bundle. Both runs used commit `13265b2`.

| Experiment | Record (current) | Grid | Headline |
|---|---|---|---|
| `rail-dc` | `records/20261228-204827-9a9fc9a.md` | 60 | No-load rail equals `VIN` at 3.0 and 3.3 V. **Misses the 5.0 V target at all 15 points at `VIN` 5.5 V**: 5.0025 to 5.0275 V (max `fs`/125 °C). Quiescent current 3.0 to 12.7 µA, over the 2 µA remainder at every point. |
| `rail-pulse` | [20261228-205044-576b50f](20261228-205044-576b50f.md) | 60 | Both charges at 2 MHz. At `VIN` 3.0 V the rail spans 2.702 to 3.000 V. At 5.5 V it spans 2.767 to 5.499991 V, with 2.536 to 2.732 V peak to peak. |
| `rail-pulse-ls` | [20261228-205306-7216e2b](20261228-205306-7216e2b.md) | 30 | LS alone gives 0.058 to 0.095 V peak to peak at `VIN` 3.0 V and 0.893 to 1.358 V at 5.5 V. |
| `vin-startup` | [20261228-200805-13265b2](20261228-200805-13265b2.md) | 60 | 0 to `VIN` at 1 V/µs. All 15 points at 5.5 V exceed the ceiling by 0.453 to 51.120 µV for 0.929 to 1.426 µs. The other 45 points spend zero time above 5.5 V. |
| `vin-step` | [20261228-200804-13265b2](20261228-200804-13265b2.md) | 15 (`VIN` 5.5 V) | 3.0 to 5.5 V at 1 V/µs. All 15 points exceed the ceiling by 1.082 to 51.123 µV for 1.630 to 2.039 µs. |

Each Summary gives the min, max and mean over the grid. The pulse records
also include a Points table. The raw ngspice logs and composed decks for
all records are under `corners/<record-id>/`.

## Ramp crossings are not yet resolved

The `vin-startup` and `vin-step` rows above are 2 ns records of the earlier
DUT without the die-ground pin. **Do not read their durations or µV excesses
as resolved**: at startup, `tt`/-40 °C, `VIN` 5.0 V, the 2 ns run shows
1.55 ns above 5.0 V, while 1 ns and 0.5 ns replays show none (review of PR
#33). The bench now runs the ramps at 0.5 ns, with 1 ns companions
([startup](20261228-205512-33cc3e3.md), [step](20261228-205746-f70a373.md),
both of the current DUT) and `vdrv.crossings()` to mark a comparison `open`
when the two steps span its limit. The 0.5 ns runs were refused by the
batch fleet (`batch_no_capacity`), so there is no 0.5 ns record yet and
every ramp threshold comparison is **open**.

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
- `vdrv_excess_v` is the maximum of `VDRV − 5.5 V` over the waveform. The
  ceiling check fails on any positive value. At [startup, `fs`/125 °C/5.5 V](../corners/20261228-200805-13265b2/fs_125c_5.50v.log)
  ngspice prints `vdrv_peak_v` as 5.5000000000 V. The signed peak is
  +0.4528053 µV and `t_above_5v5_s` measures 0.9285 µs above the ceiling.
  The pass transistor's `xm_pass_vds_max` also reads +0.4528053 µV.
- The remaining rows of `vin-startup` exceed a 0 V window bound by 2 µV or
  less, at the start of the ramp where every node is at 0 V.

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

`corners/20261228-163055-72678ab/` is an unfinished `vin-startup` run of the
swapped bench, marked `INCOMPLETE`; it has no record.
