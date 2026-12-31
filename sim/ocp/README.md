# sim/ocp: current-limit sense and comparator characterization (issue #44)

```
python3 sim/ocp/run_ocp.py                  # fleet run, writes records/ and corners/
python3 sim/ocp/run_ocp.py --debug tt,27,3.3   # one point, local ngspice, no evidence
```

Every graded simulation is a `klt sim` `decks` request on the batch fleet.
The run is one request: a deck per C-full point (a static 10 mA/µs ramp, then
fast ramps, rated-load edges and pulses above trip using that trip current),
mismatch dies in nine cells, and the planted sense-ratio error. Records are append-only; `records/LATEST` names the newest.

The bench is standalone, not the spec §0.4 `OCP` method: it has no settled
converter, series inductor, inductor peak, latch or driver. A record is a
characterization and **not an `OCP` grade**.

## When a job hits the fleet's ceiling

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
to a job report and unit. Publication checks the reported circuit include
hashes, worker PDK and simulator for every source that contributes measurements.

The primary point run supplies the static table. Each retained dynamic result
carries the trip current and sense differential from its own run. Stress
extrema and durations stay with their source job. An interrupted screen can
establish a limit crossing with a single extremum. Missing values appear as
`null` in JSON and `--` in the table.

In `log_sources`, the primary source uses the original unit log filename.
Additional point runs in `also_from` have their own `.1.log.gz`, `.2.log.gz`,
… files in list order. Each source records the digest of its log.
Reprocessing an older combined log requires the original contributing
workspaces so the writer can verify the individual streams against the
archived bytes.

A future full run should
put the static and dynamic parts in separate units, set `num_threads=1`, and
split the request with `batch.max_units_per_job`.
