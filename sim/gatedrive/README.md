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
| `corners/<record-id>/` | Netlists, bench, one deck and log, the `klt sim` request and report, per-period and signed-extremum data in `results.json.gz`, and waveform excerpts. |

## Run it

From `sim/`:

```
python3 -m harness.cli gatedrive                  # all decks on the fleet; writes a record
python3 -m harness.cli gatedrive --backend local-parallel --jobs 8  # same grid on this host; writes a record
python3 -m harness.cli gatedrive --quick --backend local          # a few points here; writes nothing
python3 -m harness.cli gatedrive --plant-no-deadtime --backend local  # negative controls; writes nothing
```

`harness/gatedrive.py` composes the decks and does the analysis. A full run
includes the grid, negative controls with the interlock removed on a scratch
copy, and six 0.05 ns step reruns. The bench measures six complete PWM periods,
keeps startup and full-transient extrema, and flags decks whose rail extrema
or mean supply power keep varying over the final three periods.

The integrity check verifies both commutations, load current, SW polarity and
the VSSH rail. An interlock-free run must pass the same checks and show overlap.
Missing tools, incomplete decks and failed integrity or control checks return
a nonzero exit. The intermediate files and errors remain in the printed
workspace. A complete result publishes an append-only record and updates
`records/LATEST`. Use the record to compare with the proposed `DT` limits.

The record documents the DR-0001 §3.1 threshold and overlap measurement and
reports an upper bound on shoot-through charge. The signed-window check
retains every measured excursion, including sub-millivolt values. The
step-size comparison measures sensitivity at the six spot points. Numerical
uncertainty remains unbounded under spec §0.4.
