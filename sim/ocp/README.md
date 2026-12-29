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
