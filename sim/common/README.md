# common

Decks every switching testbench of this block shares. Neither file is a
standalone netlist: both are composed by `sim/harness/` (`harness/buck.py`),
which supplies the pinned sky130 models, the corner section, the
temperature, the `.param` lines and the control block.

| File | What it is |
|---|---|
| `lc_parasitics.spice` | Include deck: `ext_ind` (external inductor, L + DCR), `ext_cap` (external output capacitor, C + ESR + ESL) and `bond_wire` (one package bond wire, series L + R), parameterised subcircuits instantiated by a testbench so the external passives and the package are modelled once and identically everywhere. Injected ahead of a testbench fragment through the harness's `extra_subckts` hook. |
| `smoke_ideal_buck.spice` | Circuit fragment: the ideal-switch smoke bench, run by `python3 -m harness.cli smoke`. |

## lc_parasitics.spice

```
Xlind sw_p out ext_ind l=3.3u dcr=100m        p n:  L and DCR in series
Xcout out 0   ext_cap c=6u esr=5m esl=0.5n    p n:  C, then ESR, then ESL
Xwv vsrc vin_d bond_wire l=2n r=100m          pad die:  L, then R
```

Defaults are the bench assumptions of `2AMLogic/gf180-buck`'s P-T tier,
ported when this file was written; they are not spec rows (issue #1 ratifies
the target spec), so a testbench states the values it relies on. Two parallel
`bond_wire` instances per power net model a two-wire net.

Not modelled, deliberately: the inductor's winding capacitance and pad
capacitance. Against the 1 nH wires and the 0.5 nH ESL each is an
under-damped ring in the GHz range that only adds edge spikes to Vout and
forces tiny time steps for no benefit at this block's switching frequency.
Die-side input decoupling is a bench assumption of the including testbench
(an `ext_cap` instance), not part of the package.

## smoke_ideal_buck.spice

A toolchain and measurement-pipeline check: NOT a claim against any spec
row and NOT a power-stage device choice. Ported from `gf180-buck`'s
`sim/buck-ideal/buck.spice` (open loop, fixed duty).

- **Power stage**: a behavioural half bridge (voltage-controlled conductances
  with ideal body diodes, break-before-make with `t_dead` on each edge), the
  package, the external inductor and capacitor from `lc_parasitics.spice`,
  and an ideal current-sink load. VIN and the load ramp together on a raised
  cosine so the run settles within `t_stop`. The answer is known: Vout =
  `duty * VIN` less the resistive drops, efficiency near one, dead time =
  `t_dead`, ripple a couple of millivolts.
- **5 V device probe**: `sky130_fd_pr__pfet_g5v0d10v5` /
  `sky130_fd_pr__nfet_g5v0d10v5` on a rail of at most `v_probe_max`, with
  ideal gate drives and a resistive divider load (both legs always present,
  so the conducting device is shunted by one leg and the harness de-embeds
  its on-resistance from the node level), sized arbitrarily. The pins follow
  the models' `d g s b` order: the PMOS has its source on the probe rail
  `pv` and its drain on the switch node `sw2`, which is what the terminal
  measurements assume (`tests/test_buck.py` checks the deck's pins). It
  loads the pinned models at every corner, so corner switching has a visible
  effect on its on-resistance, and its terminal voltages are what the
  terminal overvoltage assertion is measured on (CLAUDE.md's
  voltage-domain discipline). The rail is capped because the 5.5 V
  model-validity bound on the high-side gate-drain voltage leaves no margin
  for any switch-node undershoot at VIN = 5.5 V; that question belongs to the
  design's own stress bench.

Voltage domains: `vdd_val` (the harness's per-point supply) is VIN; the
1.8 V core rail is the `vdd_1v8` bench parameter that sets the logic level
of the ideal gate drive.

Every bench parameter lives in `harness/buck.py` (`smoke_params()`), the
single source of truth: the harness emits it as `.param` lines ahead of the
fragment, and the grader reads the same numbers for the ideal answer and
the measurement windows. The control block (`tran` with a T/200 maximum
step, the last 50 µs saved, and the `wrdata` of every column the grader
reads) comes from `smoke_analyses()`; the fragment supplies only the circuit.
