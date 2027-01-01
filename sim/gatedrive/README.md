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
| `corners/<record-id>/` | Netlists, bench, one example deck, the `klt sim` request and report, per-period and signed-extremum data in `results.json.gz`, and waveform excerpts. |
| `replays/20261229-165932-11dc50a/` | Two local replays of the original circuit for the [design note](../../design/README.md#gate-drivers-issue-43-design-note). |

## Run it

From `sim/`:

```
python3 -m harness.cli gatedrive                  # all decks on the fleet; writes a record
python3 -m harness.cli gatedrive --backend local-parallel --jobs 8  # same grid on this host; writes a record
python3 -m harness.cli gatedrive --quick --backend local          # a few points here; writes nothing
python3 -m harness.cli gatedrive --plant-no-deadtime --backend local  # negative controls; writes nothing
```

`harness/gatedrive.py` stages the driver, bridge and bench once per run.
It derives the interlock-free driver from this copy. Deck generation and
analysis use the same device order for each driver. The record hashes
the netlists in the bundle, so later source edits cannot relabel probes.

A full run includes the grid, interlock-free negative controls and six
0.05 ns step reruns. The bench measures six complete PWM periods,
keeps startup and full-transient extrema, and flags decks whose rail extrema
or mean supply power keep varying over the final three periods.

To resume an interrupted `local-parallel` run, repeat the command with
`--resume <previous-workspace>` using the printed directory on the same
host with the same pinned PDK. Before launch, the harness saves the PDK
variant, revision and SHA-256 of the top-level model library in
`gatedrive.pdk.json` as an input to every unit. Keep the installed PDK
unchanged as its nested model files are outside the checkpoint.

Resume requires a matching request and PDK file before copying units
into fresh scratch space. Start a fresh run for older workspaces that lack
this provenance. `klt sim --resume` checks each deck, its includes and
inputs, and all three measurement files (`vth.txt`, `wave.txt` and
`extrema.txt`). It reruns units with changed outputs and lists reused
units in its report. The example deck includes its terminal extrema and
times. Its diagnostic log is saved only when that deck ran afresh.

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

## Reading the comparison

The #72 record compares with [20261229-165932-11dc50a](records/20261229-165932-11dc50a.md).
Publication checks the bridge and bench bytes, deck identities, parameters,
step sizes and period numbers against that record. The main statistics use
only results with an empty `tag`. Each deck contains all six `periods`.
`rise` turns on the HS and `fall` turns on the LS. Command delays are
relative to the start of the PWM edge. The 10% and 90% timestamps are
absolute, in seconds.

In the new bundle, `wave-worst-hs.txt.gz` covers the longest HS turn-on
anywhere in the main grid. `wave-matched-hs.txt.gz` covers the revised
driver at the original worst deck and period. Both retain the raw samples
bracketing the endpoints at −5 and +100 ns relative to the command.
The six spot traces still cover both commands in periods 1 and 6.
The first row names the columns. Units are seconds, volts and amperes.

`device_extrema` covers all three signed terminal pairs from time zero
to the end of the transient. `excursions` retains the extremum for each
violated bound, including reverse VDS. `drive_excursions` checks the
separate 5.0 V gate limit. `reverse_intervals` gives interpolated
zero-crossing durations, clipped at the trace ends, with gate state,
channel current magnitude and stand-in diode current at peak reverse VDS.
These idealized diodes do not establish reverse-operation qualification.

## Replaying the original driver

The original bundle sampled only the ends of the run at six points. Two
additional ngspice 47 replays reproduce the original worst 10–90% time
and overlap. To repeat them, copy the [original bundle](corners/20261229-165932-11dc50a/)
into a scratch directory. Use its example deck with its own driver and
bridge, the pinned library path, and the following substitutions.

| Process | °C | vin | vdrv | i_load (A) | Rising command (ns) |
|---|---:|---:|---:|---:|---:|
| fs | −40 | 5.5 | 5.0 | 0.05 | 1100 |
| sf | 125 | 5.5 | 5.0 | 0.25 | 100 |

Set the process on the `.lib` line and the temperature on `.temp`.
Immediately after `wrdata wave.txt`, add the following probe command.

```spice
wrdata more.txt v(xdrv.vg) v(xdrv.hd_3) v(xdrv.lg_off) v(xdrv.dl_l) v(xdrv.lg_ok) v(xdrv.hs_on_n) v(xdrv.ld_2)
```

Copy [sim/spiceinit](../spiceinit) to `.spiceinit`, append
`set num_threads=1` and run `ngspice -b` on the scratch deck. The two
replay excerpts combine columns from the two files on their shared time
axis. They use the same −5 to +100 ns window as the revised traces.
