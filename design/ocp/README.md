# design/ocp: high-side current-limit sense and comparator

`ocp.sch` and the generated `ocp.spice` (`.subckt ocp`). Schematic only,
characterized in [`sim/ocp/`](../../sim/ocp/README.md); the `OCP` row stays
proposed.

| Port | Meaning |
|---|---|
| `VIN`, `VGND` | supply and ground |
| `SW` | switch node (main PMOS drain) |
| `HG` | main PMOS gate (low = on). Also the blanking clock and the sample control |
| `SGON` | rail at the HS on-level, VIN − min(VIN, 5.0 V); gate of the sense finger |
| `IREF` | trip reference current into the die (26 µA), mirrored 1:10 |
| `IBIAS` | comparator bias current into the die (10 µA), mirrored 1:4 |
| `OC` | turn-off command, VIN/VGND logic, **high = turn the PMOS off** |

**Reference and bias assumptions.** `IREF`, `IBIAS` and `SGON` are ideal
sources in the bench. `IREF` is assumed accurate to ±10 %; nothing here
designs or verifies the source of it.

**How it works.**

- `XSENSE` is one 10 µm / 0.5 µm finger of the main device (30 000 µm), a
  nominal ratio of 3000. It conducts the reference current all the time, so
  `VIN − SD` is a standing copy of the main PMOS drop at the trip current, and
  the two VSDs are matched at the trip point.
- `M_SMP` connects `SW` to `SWS` while `HG` is low; `M_PU` holds `SWS` at VIN
  otherwise. `M_BAL` is the same switch in the sense leg, so the bias current's
  drop across the two cancels.
- `M_CGREF` / `M_CGIN` form a common-gate comparator between `SNS` and `SWS`.
  The unblanked sense differential is `V(SWS) − V(SNS)`; over-current drives it
  negative, `CMP` low and `RAW` high.
- Blanking: `M_BKN` (W = 0.42, L = 8) slowly discharges a 10 µm MIM capacitor after
  `HG` falls. `OC = RAW AND BLANKOK`.
- There is no level shifter: every device is a 5 V `g5v0d10v5` part in the
  VIN/VGND domain.

**Known limits.** The sense branch and comparator draw a standing current of a
few hundred µA, including while the HS is off. That is far above the `IQ`
allocation, so a converter would have to gate or duty-cycle it. The latch,
driver and retry interlock are not designed.

```
klt netlist design/ocp/ocp.sch -o design/ocp/ocp.spice \
    --block --pdk sky130A --rcfile design/xschemrc --relative-paths --canonical-wrap
```
