# powerstage

Characterization of the committed half bridge
([`design/half_bridge/`](../../design/README.md)) on the pinned combined
library: both switches' on-resistance, the gate charge of every commutation,
and the terminal stress of every simulated device, over the buck's C-full
grid (`tt`, `ss`, `ff`, `sf`, `fs` × −40, 27, 125 °C × 3.0, 3.3, 5.0, 5.5 V,
60 points). It is a characterization, not a claim against a spec row: `RON`,
`VABS` and `DEV` remain proposed, and extracted metal routing resistance is
not included.

| Path | What it is |
|---|---|
| `testbench/tb.json` | The manifest ([`harness/README.md`](../harness/README.md)): the bench parameters, the control-block commands, `evidence.record_kind: characterization`. |
| `testbench/powerstage.spice` | The bench fragment: three instances of the design netlist and their sources. |
| `records/<record-id>.md` | The append-only characterization record; `records/LATEST` names the newest. |
| `corners/<record-id>/` | The record's evidence bundle: per-point composed deck and log, the windowed waveform excerpts (`wave-*.txt.gz`), the `klt sim` report, the frozen manifest, fragment and design netlist. |

## Run it

From `sim/`, with the pinned PDK and ngspice installed ([`sim/README.md`](../README.md)):

```
python3 -m harness.cli powerstage                 # all 60 points, on the fleet; writes a record
python3 -m harness.cli powerstage --quick         # the three DR-0001 comparison points; writes nothing
python3 -m harness.cli powerstage --backend local --quick --corners tt   # one corner on this host's ngspice
python3 -m harness.cli powerstage --quick --plant-overvoltage 0.8        # negative control; writes nothing
```

The default backend composes each point's deck exactly as the harness
always does and transports it to the fleet through `klt sim` (a `decks`
request with `--wait-for-capacity 600`, `options.require_pdk_match`, and the
lines of `sim/spiceinit` as the worker's `ngspice_init`); the report's
worker PDK stamp and engine version are checked against `sim/toolchain.json`
before a record is written. `--backend local` runs the same deck with the
harness's own `ngspice -b`. Both backends gave identical numbers on the
three quick points (ngspice 47 on both).

Exit status is the record's verdict: `0` when the record is `characterized`,
`1` when a graded quantity fails or a point did not complete, `3` on
toolchain drift. The committed record is `fail`, by design of the check: see
below.

## What the bench does

**On-resistance** (`ron_*_ohm`): a statically biased instance of the half
bridge with the switch on at the full drive, the other switch off, and SW
forced to |VDS| = 50 mV; R_on = |VDS| / |I_D| with I_D the source-side rail
current, read at the operating point. Bulk is source-tied in the netlist.
This is the appendix screen's method, on the real geometry.

**Gate drive**: VDRV = min(VIN, 5.0 V), from ideal sources: the HS gate
swings VIN ↔ VIN − VDRV, the LS gate 0 ↔ VDRV. The applied VDRV is 3.0, 3.3,
5.0 and 5.0 V at VIN 3.0, 3.3, 5.0 and 5.5 V. The stimulus is the bench's
own and does not depend on the VDRV clamp design (issue #25): it applies the
`DEV` cap directly.

**Gate charge** (`q_*_pc`): the switching instance drives an ideal 250 mA
current sink at SW, the inductor's constant current through a commutation.
Gate edges are 5 ns trapezoids; an edge ends 15 ns before the next begins;
two 500 ns periods are simulated at a 0.05 ns maximum step. The charge is
the integral of the gate-driver current over each edge's window
`[t_edge − 5 ns, t_edge + 5 ns + 5 ns]`, in the switch's on-polarity:
`i_g = sign × i(Vg)`, `sign = +1` for the HS driver (`Vgh gh vin`: drawing
charge out of the gate turns it on) and `−1` for the LS driver (`Vgl gl 0`:
delivering charge into the gate turns it on). `q_<sw>_on_pc` and
`q_<sw>_off_pc` are the magnitudes over the switch's own turn-on and
turn-off windows; `q_<sw>_coupled_pc` is the charge through the same gate
while the *other* switch commutates (Miller-coupled: 13 pC on the LS gate
during the HS edges, 4 pC on the HS gate during the LS edges at 3.3 V);
`q_<sw>_cycle_pc` is the on-polarity charge the driver moves per period.
Each summary value is the larger magnitude of the two periods, which agree
to the printed precision. The bundle keeps every window's waveform at full
resolution (`wave-<point>.txt.gz`, the `wrdata` columns) so each integral can
be re-done from the gate-current trace; `period_gate_residual_pc` (graded,
≤ 1 pC) is the net charge through each gate per period and is zero to
within 0.3 pC.

**Stress**: `harness/stressmeas.py` terminal peaks of all six simulated
devices (the switching pair and the two static instances), each graded
against `sim/limits.json` as `harness/buck.py` wires it
(`terminal_model_validity_v`: |VGS|, |VGD| ≤ 5.5 V, |VDS| ≤ 11 V), and every
power gate's |VGS| against the 5.0 V drive cap as a separate row
(`*_gate_swing_v`). Two more rows guard the measurement itself: the
waveform Python read must agree with the simulator's own mean of V(SW)
(`waveform_vsw_mean_err_v` ≤ 1 µV) and the per-period residual above.

## Reading the record

- The on-resistance estimates of DR-0001 §4.1 are confirmed on the real
  geometry: −0.3 % / −2.0 % (HS / LS) at `tt` / 27 °C / 3.3 V against
  0.23 / 0.22 Ω, −0.1 % / −1.4 % at `ss` / 125 °C / 3.0 V against
  0.33 / 0.33 Ω, and the appendix's R_on·W within 0.7 %.
- The gate charges are lower than the estimate: 156 pC HS and 49 pC LS per
  transition at `tt` / 27 °C / 3.3 V against ≈ 200 / 66 pC (−22 % / −25 %).
  The estimate is C_ox·W·L × 1.3 × V, a voltage-independent capacitance; the
  measured charge is the integral of a voltage-dependent one. Retained as
  the worse (larger) of turn-on and turn-off, which differ by 0.2 %.
- The HS gate-drain screening threshold is exceeded at VIN 5.0 V and 5.5 V
  (30 of 60 points, `hs_vgd_max_v` 5.51–6.18 V against 5.5 V), and nothing
  else fails anywhere. During the dead time SW sits a diode drop below
  ground, so the HS gate-drain voltage is VIN plus that drop whenever the
  HS is off. Every signed range of spec §0.6 is met (|VDS| ≤ 6.2 V against
  11 V, |VGS| ≤ 5.0 V, VBS = 0) and every power gate stays within the
  5.0 V drive cap; the VGD bound is the screening threshold the smoke
  bench capped its probe rail for, and this bench answers the question it
  deferred. It is a property of a PMOS high side at those inputs, and an
  input to `VABS` (DR-0001 residual 7).

## Differences in bias and assumptions

- The §4.1 arithmetic assumes gate drive = VIN; at VIN 5.5 V the bench
  applies the `DEV` cap (5.0 V), so its 5.5 V column is a 5.0 V drive.
- The screen behind the estimate is one 10 µm finger; the real device is
  10 µm × 10 fingers × `m`, which the measured R_on·W shows to be
  equivalent within 0.7 %.
- The screening geometry leaves the model junctions at zero area: there is
  no body diode to freewheel and no junction capacitance. The bench places
  an ideal diode (0.67 V at 250 mA) across the LS for the dead time; a
  10 mm device's body diode at this current sits at a comparable drop.
- The gate drive is an ideal trapezoid, not a driver: the gate charge does
  not depend on the driver, the gate-current peaks do (about 100 mA HS and
  11 mA LS at the 5 ns edge).
- Extracted metal routing resistance is not included; the `RON` row needs
  it post-layout.

## Simulator setting

The bench sets `.options method=gear`. With the default trapezoidal rule,
the LS gate current rings step to step (about 0.3 A on alternate samples,
growing over 100 ns) whenever the multi-finger 5 V NMOS conducts in reverse,
which is its normal freewheel state (VDS ≈ −I·R_on). Found while bringing
the bench up, with single-device decks on the same library and engine: a
single-finger device (`nf` = 1), a forward-biased drain, or `method=gear`
shows none of it, and it is independent of `klu` and of the `ngbehavior`
flags. Those probes are not a committed record. The ringing averages out of
a charge integral but not out of a current trace, so every transient that
freewheels the real LS needs the same setting.
