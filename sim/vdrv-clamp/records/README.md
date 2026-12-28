# VDRV clamp records (issue #25)

Append-only records of `design/vdrv_clamp.sch` over the block's C-full grid,
written by `python3 -m harness.cli vdrv <experiment>` (`sim/harness/vdrv.py`).
Every record is graded against the spec §0.6 device windows for every clamp
MOSFET and against the rail rows of `vdrv.rail_checks()`; a `fail` status is
a finding, not a harness fault. The design note is `design/README.md`.

Common to all: `VREF` is an ideal 1.20 V source; the gate-charge load uses
the DR-0001 §4.1 capacitances (HS 60 pF, LS 20 pF), not issue #24's
measurement; the frozen fragment of each record is the committed DUT
netlist verbatim plus the stimulus.

| Experiment | Record | Grid | Headline |
|---|---|---|---|
| `rail-dc` | `records/20261228-162413-72678ab.md` | 60 | No-load rail 3.00 V at `VIN` 3.0 V to 4.95 V at 5.5 V (set by `VREF·(1+R_FA/R_FB)`, about −1 % from the OTA offset); quiescent current 3 to 11 µA, over the 2 µA unallocated remainder of DR-0001 §5.2 at every point (finding 1). |
| `vin-step` | `records/20261228-162627-72678ab.md` | 15 (`VIN` 5.5 V) | 3.0 → 5.5 V at 1 V/µs: peak rail 5.4999 V (= `VIN`) at every point, above 5.0 V for 2.5 to 3.0 µs, never above 5.5 V (finding 2). |
| `rail-pulse` | `records/20261228-162705-72678ab.md` | 60 | Both gate charges at 2 MHz: at `tt`/27 °C the rail spans 2.74 to 3.00 V at `VIN` 3.0 V and 4.24 to 5.02 V at 5.5 V (finding 3). |
| `rail-pulse-ls` | `records/20261228-162944-72678ab.md` | 30 | The LS charge alone: the ripple the rail physically sees. |
| `vin-startup` | `records/<id>.md` | 60 | 0 → `VIN` at 1 V/µs; the overshoot of finding 2 at the power-on slew. |

The per-measurement min / max / mean over the grid are in each record's
Summary; per-point values are in the record's Points table, with the raw
ngspice logs and composed decks under `corners/<record-id>/`.

## Known gap in `20261228-162413-72678ab` (`rail-dc`)

That first `rail-dc` record carries every device terminal as a single
operating-point value (`xm_pass_vgs`, ...), while its check rows are named
`..._min` / `..._max`, so the grader skipped the device-terminal rows and
only the rail and quiescent-current rows were graded. The values are in the
record; a re-run with the corrected `vdrv.terminal_lines` (which binds the
operating point to both row names) supersedes it when issued.
