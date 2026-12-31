# sim/ocp: current-limit sense and comparator characterization (issue #44)

```
python3 sim/ocp/run_ocp.py --workdir /path/to/ocp-jobs   # fleet run and append-only record
python3 sim/ocp/run_ocp.py --debug tt,27,3.3   # one point, local ngspice, no evidence
```

Every graded simulation is a `klt sim` `decks` request on the batch fleet.
The 60 C-full decks each measure the static 10 mA/µs trip ramp, three fast
ramps, rated-load edges and two above-trip pulses. A further nine decks
measure mismatch and three exercise the planted sense-ratio error.
Records are append-only. `records/LATEST` names the newest.

The runner submits three decks per job, for 24 jobs. The 900 s per-deck
timeout and 120 s fleet startup allowance give a serial upper bound of
2820 s per job against the 3600 s ceiling. Each ngspice process runs one
solver thread. The first job measures the three nominal counterparts of
the planted cases. Their job ID, measured currents and numerical predictions
are written to `planted-prediction.json` before the planted job starts.
The mismatch cells and the other 57 nominal corners do not depend on those
two jobs and run alongside them, `--max-in-flight` jobs at a time (default 8).
A failed job does not stop the others; rerunning retries only what is missing.
Ctrl-C stops new submissions and keeps the workspace locked until active
workers finish. Receipts from jobs that already launched allow resumption.
For a definite launch refusal (`batch_no_capacity` or `batch_concurrency_cap`),
the runner marks the refusal and cancels the job. It moves the receipt to
`<job>-out.refused-N` after cancellation succeeds. If cancellation fails, the
next run retries cancellation before submitting a replacement. A launch of
unknown outcome (`batch_launch_unknown`) stays attachable by its receipt.

Run the command on a worker with the batch provisioner and
`batch-runner-submit` profile. Use the same workspace and arguments after
an interruption. The runner checks the saved request and input bytes,
reattaches to each launched job by its klt receipt, and reads completed
reports from disk. It verifies each measured deck, include, stream and
worker toolchain before publishing one record with all contributing job IDs.

The bench is standalone, not the spec §0.4 `OCP` method: it has no settled
converter, series inductor, inductor peak, latch or driver. A record is a
characterization and **not an `OCP` grade**.

## Current measurements

The static calibration, transfer, ramp and pulse timing in new point decks
use the XHS model's channel current, signed positive from VIN to SW. The
timer starts when that current crosses the same run's static calibration
and stops when `OC` crosses VIN/2. A point deck solves the static fixture
first, retains the measured current and differential, then switches to the
dynamic fixtures and starts a fresh operating point. The fine transient
uses a 0.2 ns maximum step.

[Record 20261231-102507-c0880c2](records/20261231-102507-c0880c2.md) replays the
fleet output of [20261231-093148-8a3cb70](records/20261231-093148-8a3cb70.md)
with the corrected processing, without new simulation. It has all
60 points, the nine mismatch cells and the three planted checks, all on
channel current. Its bundle tabulates every signed terminal and SW extremum
in `extrema.csv.gz`. For the above-trip pulses, `oc_minus_blank_s` is the signed
time between the rising VIN/2 crossings of `BLANKOK` and `OC`. Negative values
mean `OC` crossed first. `oc_t_s` and `blank_t_s` keep the raw times.
`oc_vs_blank` is `timestep_sensitive` when the difference is smaller than the
0.2 ns maximum step, and `unresolved` when a crossing is missing.

The 32 measured points in [the reprocessed first fleet job](records/20261231-045122-0246e3d.md)
used the PMOS **source-terminal current** for both calibration and timing.
Their 13.4–63.3 ns pulse delays and 7.3–16.5 ns ramp delays start at the
source-current crossing. Source current includes gate-edge charging. Those
logs contain no XHS channel-current crossing. Replays label the timing probe
in the table and in each run's `current_probe` field.

For mismatch draws, SW drives both the comparator input and the main drain.
The mean and sample deviation use each die's DC channel current (the draw's
`itrip` in amperes) sampled at its own `RAW` crossing of VIN/2. The 0.2 V
VSD current sample is used for the on-resistance ratio. The sampled XSENSE
current (`isns`) supplies the reference mirror and comparator reference-bias
leg. `sense_finger_sigma_frac` measures their combined current spread. The
archived draws do not isolate mirror-only spread or vary the external IREF.

## Replaying the original single-job run

The combined point deck (ramp, dynamic cases and about 1700 stress
measurements in one ngspice run) took 12 to 13 minutes per unit on a loaded
16-vCPU worker, so the first run's job was killed at the 3600 s ceiling.
Only 32 of the 60 points completed. `supplement.py` (static-only units for the
rest, the planted error and the mismatch cells) did not get fleet capacity in
time, so it has produced no evidence yet. `merge.py` writes a record from a
first run's workspace plus any supplement workspaces, or reprocesses a
published bundle (`--from-record`), always under a fresh ID.

```
python3 sim/ocp/merge.py FIRST STATIC -
python3 sim/ocp/merge.py FIRST - MC
python3 sim/ocp/merge.py --from-record RECORD_ID
```

The second command extends the newest record for the same first fleet job,
including the earlier static supplement. Each source in `results.json` resolves
to a job report and unit. Publication verifies the submitted deck and circuit
includes against the worker's SHA-256 digests and checks its PDK and simulator.
For any measured unit, including a supplement, decompress
`decks/<deck_sha256>.spice.gz` from the bundle beside its `frozen/` netlists
to recover its input fixture. The scripts under `processing/` identify the
code that interpreted the measurements. For older records of the first job,
replay regenerates the decks with the first record's generator and checks each
one against the fleet report before archiving it.

The primary point run supplies the static table. Each retained dynamic result
carries the trip current and sense differential from its own run. Stress
extrema and durations stay with their source job. An interrupted screen can
establish a limit crossing with a single extremum. Missing values appear as
`null` in JSON and `--` in the table. Each point's `stress_screens` counts
measured extrema per run and load case. A complete case covers both extrema
of every MOS terminal pair and SW. The blanking capacitor shares the two
terminals of M_BKN VDS, so its measured extrema are available even when they
fall inside that device's window.

The [first job's corrected voltage summary](records/20261231-045122-0246e3d.md#signed-device-windows-spec-06-and-sw)
supersedes the earlier VIN bound for the blanking capacitor. Its measured
range was −0.030832 to 5.550330 V. The maximum occurred at SS, 125 °C,
VIN 5.5 V on the 2 A pulse. All seven load cases have complete extrema at
32 of the 60 points.

In `log_sources`, the primary source uses the original unit log filename.
Additional runs in `also_from` have their own `.1.log.gz`, `.2.log.gz`,
… files in list order. New workspace records store the original stdout
followed by stderr and record the stdout byte count and the digest of the
whole log. Only newline-terminated stdout measurements enter the tables.
Passing units require measurements and the closing ngspice control-section
banner on stdout. A completed run can have an unexcited trip crossing.
Interrupted units may have empty output.

Reopening a known job checks its supplied streams against the archive. If a
legacy record captured only diagnostics for a passing unit, supplying the
original workspace can restore its missing stdout in a superseding record.
For records with stream boundaries, a truncated passing stdout can also be
recovered when it is an exact prefix of the completed stdout and stderr matches.
Legacy logs that combined several runs or padded an interrupted stream
require the original workspaces to verify the boundaries.
