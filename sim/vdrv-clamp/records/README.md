# VDRV clamp records (issue #25)

Append-only records of `design/vdrv_clamp.sch` over the block's C-full grid,
written by `python3 -m harness.cli vdrv <experiment>` (`sim/harness/vdrv.py`;
the grid runs on the batch fleet unless `--backend local`).
Every record is graded against the spec §0.6 device windows for every clamp
MOSFET and against the rail rows of `vdrv.rail_checks()`; a `fail` status is
a finding, not a harness fault. The design note is `design/README.md`.

Common to all: `VREF` is an ideal 1.20 V source; the gate-charge load uses
the DR-0001 §4.1 capacitances (HS 60 pF, LS 20 pF), not issue #24's
measurement; the frozen fragment of each record is the committed DUT
netlist verbatim plus the stimulus.

| Experiment | Record (current) | Grid | Headline |
|---|---|---|---|
| `rail-dc` | `records/20261228-171911-b28b43e.md` | 60 | No-load rail equals `VIN` at 3.0 and 3.3 V. **Misses the 5.0 V target at all 15 points at `VIN` 5.5 V**: 5.0025 to 5.0275 V (max `fs`/125 °C). Quiescent current 3.0 to 12.7 µA, over the 2 µA remainder at every point. |
| `rail-pulse` | `records/20261228-172323-b28b43e.md` | 60 | Both gate charges at 2 MHz: rail 2.65 to 3.00 V at `VIN` 3.0 V; 3.01 to 5.50 V at 5.5 V (2.3 to 2.5 V peak to peak at each point). |
| `rail-pulse-ls` | `records/20261228-171909-b28b43e.md` | 30 | LS charge alone: 0.08 to 0.12 V peak to peak at `VIN` 3.0 V, 1.0 to 1.06 V at 5.5 V. |
| `vin-startup` | `records/20261228-172705-bc64bd2.md` | 60 | 0 to `VIN` at 1 V/µs: the rail peaks at `VIN` and at 5.5 V is still 5.49 V when the window ends. |
| `vin-step` | `records/20261228-171910-b28b43e.md` | 15 (`VIN` 5.5 V) | 3.0 to 5.5 V at 1 V/µs: peak 5.50 V, still 5.49 V or more 2.5 µs after the ramp. |

The per-measurement min / max / mean over the grid are in each record's
Summary; per-point values are in the record's Points table, with the raw
ngspice logs and composed decks under `corners/<record-id>/`.

## Reading the `fail` rows

- `iq_a`: finding 1 of the design note.
- `vdrv_dc_v`: the DC target miss at `VIN` 5.5 V (finding 2).
- `xm_mir2_vds_min`, `xm_eapd_vds_min` in the pulsed records: `EA_OUT` is
  pulled below ground, to -0.05 V (LS alone) and -0.15 V (both charges),
  outside the NFET VDS window (finding 5).
- `xm_in2_vgs_max` = 1.2 V in `vin-startup`: the ideal `VREF` is present
  while `VIN` is still 0 V. This assumes a supply sequence the block does not
  yet define.
- `vdrv_peak_v` up to 5.50005 V: the rail sits at `VIN` = 5.5 V, above it by
  at most 51 µV (the `xm_pass_vds_max` rows). `t_above_5v5_s` in the ramp
  records counts that same excess and is not a separate excursion.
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

`corners/20261228-163055-72678ab/` is an unfinished `vin-startup` run of the
swapped bench, marked `INCOMPLETE`; it has no record.
