# gatedrive

Characterization of the committed gate driver
([`design/gate_driver/`](../../design/README.md#gate-drivers-issue-43-design-note))
switching the committed half bridge, over the C-full grid (60 points) at load
currents of -250, -50, 0, +50 and +250 mA. Not a spec claim: `DT`, `DEV` and
`VABS` stay proposed, and no limit is changed.

| Path | What it is |
|---|---|
| `testbench/gatedrive.spice` | The bench fragment: ideal sources, load, diode stand-ins, threshold probes. |
| `records/<record-id>.md` | The append-only record; `records/LATEST` names the newest. |
| `corners/<record-id>/` | Netlists, bench, one deck and log, the `klt sim` report, `results.json.gz` (every number per deck) and waveform excerpts. |

## Run it

From `sim/`:

```
python3 -m harness.cli gatedrive                  # all decks on the fleet; writes a record
python3 -m harness.cli gatedrive --quick --backend local          # a few points here; writes nothing
python3 -m harness.cli gatedrive --plant-no-deadtime              # negative control; writes nothing
```

`harness/gatedrive.py` composes the decks and does the analysis. A full run
holds the grid, the negative control (the interlock removed on a scratch copy
of the netlist, which must fail the overlap check) and a 0.05 ns step spot
check. Exit status is non-zero if a deck does not complete, fails the
integrity check (the channel current matches the load, SW sits on the correct
side of its rail, every commutation crossing exists, the VSSH rail is
physical), or a control deck shows no overlap. It does **not** encode the `DT`
comparison: read that in the record.

The record states which parts of the DR-0001 §3.1 / spec §0.4 dead-time method
were applied. In short: corner thresholds and zero overlap, yes; shoot-through
charge as an upper bound only; no §0.4 numerical interval.
