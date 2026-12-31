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
published bundle (`--from-record`), always under a fresh ID. Across jobs, a
unit's result is replaced only by one at least as useful, and `results.json`
`log_sources` records which job supplied each unit.
When a static-only retry replaces an interrupted point unit that holds dynamic
values, the unit's log keeps both (the retry wins on shared values) and
`also_from` names the earlier job. A future full run should
put the static and dynamic parts in separate units, set `num_threads=1`, and
split the request with `batch.max_units_per_job`.
