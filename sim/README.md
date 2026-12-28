# sim

Analog testbenches and their PVT results (ngspice). `harness/` is the
simulation harness; `common/` holds the shared passive-fixture and smoke
decks; `powerstage/` characterizes the committed half bridge,
`error_amp/` the committed error amplifier and `error_amp_offset/` its
offset mismatch cell; `tests/` the hermetic unit tests. Spec-claiming testbenches and results
land here once the target spec is ratified (issue #1).

## Layout

| Path | What it is |
|---|---|
| `harness/` | The generic sim-harness core (PDK resolution, five-corner sweep, deck composition, append-only evidence records) plus this block's extensions: `buckmeas.py`, `stressmeas.py`, `buck.py`, `powerstage.py`, `erroramp.py`. See `harness/README.md`. |
| `common/` | `lc_parasitics.spice` (external inductor L + DCR, output capacitor C + ESR + ESL, bond wires) and `smoke_ideal_buck.spice` (the ideal-switch smoke bench). See `common/README.md`. |
| `error_amp/` | Characterization of the committed error amplifier at the 0.6 V tap over the `DEV` grid (5 corners × 3 temperatures × VDDC 1.71/1.80/1.89 V): offset, gain, bandwidth, phase margin, swing, input range, supply current. See `error_amp/README.md`. |
| `error_amp_offset/` | The error amplifier's local-mismatch offset cell of spec §0.5 (`tt_mm`, 27 °C, 1.80 V, 0.6 V common mode, N = 300) with its same-seed mismatch-off control. See `error_amp_offset/README.md`. |
| `powerstage/` | The half-bridge characterization bench and its append-only records: on-resistance, gate charge and terminal stress of `design/half_bridge` over the 60 C-full points. See `powerstage/README.md`. |
| `tests/` | Unit tests over synthetic waveforms: no PDK and no ngspice needed. The smoke test itself runs when both are installed and skips, with its reason printed, when they are not. |
| `pdk.json` | Which sky130 install and model library the harness resolves (name, variant, `libs.tech/combined/sky130.lib.spice`). |
| `toolchain.json` | The pin every simulated point is checked against before it runs: open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`, ngspice >= 47. |
| `spiceinit` | ngspice settings the sky130 library needs (`ngbehavior=hsa`, KLU); copied into each run directory. |
| `limits.json` | Provisional thresholds the grader reads at run time, so the ratified limits (issue #1) replace them without a code change. Nothing in it is a spec limit. |

## Running it

From `sim/`:

```
python3 -m harness.cli list
python3 -m harness.cli run <experiment-slug> --corners mos
python3 -m harness.cli selftest <experiment-slug>
python3 -m harness.cli smoke            # quick PVT subset (4 points, ~15 s)
python3 -m harness.cli smoke --full     # 5 corners x 3 temperatures x 4 VIN points
python3 -m harness.cli powerstage       # half-bridge characterization, 60 points on the fleet; writes a record
python3 -m harness.cli powerstage --quick   # its three DR-0001 comparison points; writes nothing
python3 -m harness.cli erroramp         # error-amplifier characterization, 45 DEV points on the fleet; writes a record
python3 -m harness.cli erroramp --quick --backend local --corners tt   # one point on this host's ngspice; writes nothing
python3 -m harness.cli erroramp-offset --n 300 --seed 1  # the offset mismatch cell: 300 tt_mm draws and 300 controls on the fleet; writes a record
```

From the repository root:

```
python3 -m unittest discover -s sim/tests -t sim/tests
```

The unit tests need only Python 3. The smoke needs the pinned PDK
(`~/.ciel/sky130A`, the same [ciel](https://github.com/efabless/ciel) install
the sibling sky130 canaries pin; see `pdk.json`) and `ngspice` on `PATH`.
Without either it prints `SKIP: simulation stage -- ...` and exits 0, so the
same command belongs in PDK-free CI; `--require-pdk` turns that skip into
exit 1 where the tools are expected.

## Loop study

`loop-study/` holds the averaged type-III compensation study (issue #26). See
[`loop-study/README.md`](loop-study/README.md) for how to rerun it.

## Corner wiring

The process corners are the five `.lib` sections `tt`, `ff`, `ss`, `fs`, `sf`
of `sky130.lib.spice`, swept at -40, 27 and 125 °C and at VIN 3.0, 3.3, 5.0
and 5.5 V (60 points). VIN is the harness's `vdd_val`; the 1.8 V core rail is
the `vdd_1v8` bench parameter. Before anything is simulated the harness
checks that the resolved library declares every section a run asks for, and
the smoke's 5 V half-bridge probe shows that switching sections changes the
result (a corner-blind library fails the run). Toolchain drift (a different
PDK revision, an older ngspice) refuses the run with exit 3;
`--allow-toolchain-drift` overrides it for the deliberate case.

## Evidence

Only `run`, `powerstage`, `erroramp` and `erroramp-offset` write evidence
(`sim/<slug>/records/`, append-only; see `harness/README.md`). The smoke
writes none: it is a toolchain and measurement-pipeline check, not a claim
against any spec row. `powerstage`'s record is a characterization of the
committed schematic (`powerstage/records/`): measured values with
provenance, not a claim against any spec row. `error_amp`'s and
`error_amp_offset`'s records are design-stage evidence for the error
amplifier at the DR-0001 §5.1 tap: measured values with provenance,
compared with two internal allocations of DR-0001 (§5.1 offset, §5.2
current) and the input-range requirement, and nothing more: they do not
grade `VACC`, `IQ` or `LOOP`, which remain proposed.
