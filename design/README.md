# design

Schematics (xschem) of the buck, with the SPICE netlist derived from each
one. `half_bridge/` is the power stage DR-0001 §1 chose: a PMOS high-side
switch and an NMOS low-side switch, both 5 V-rated `sky130_fd_pr` devices.
Nothing here is laid out, and nothing here claims a spec row: the
characterization of this netlist ([`sim/powerstage/`](../sim/powerstage/README.md))
is measurement, and `RON`, `VABS` and `DEV` stay proposed.

| Path | What it is |
|---|---|
| `half_bridge/half_bridge.sch` | The half bridge: `XHS` (`sky130_fd_pr__pfet_g5v0d10v5`) and `XLS` (`sky130_fd_pr__nfet_g5v0d10v5`), ports `VIN SW HG LG VGND`. |
| `half_bridge/half_bridge.spice` | The netlist derived from it, as an includable `.subckt` (the artifact every simulation runs). Generated; never edited by hand. |
| `xschemrc` | Project rc file: puts the PDK's `libs.tech/xschem` on the symbol search path through `$PDK_ROOT`/`$PDK`, which `klt netlist --pdk` exports. |

## Regenerate the netlists

```
klt netlist design/half_bridge/half_bridge.sch -o design/half_bridge/half_bridge.spice \
    --block --pdk sky130A --rcfile design/xschemrc --relative-paths --canonical-wrap
klt netlist design/error_amp/error_amp.sch -o design/error_amp/error_amp.spice \
    --block --pdk sky130A --rcfile design/xschemrc --relative-paths --canonical-wrap
```

`klt netlist` owns the headless xschem run and bounds it (a raw `xschem`
can hang; see the repository instructions). `--block` emits the `.subckt`
form without the trailing `.end`; `--relative-paths` makes the path comments
checkout-independent; `--canonical-wrap` makes the line wrapping
host-independent. The same command with `--check` regenerates into a
temporary directory and compares: exit `0` is `match`, exit `3` is
`drifted`. That is the staleness gate, and `sim/tests/test_powerstage.py`
runs it both ways: the committed netlist matches its schematic from any
directory, and a copy of the schematic with one multiplier changed reports
`drifted` with the changed card in the diff.
`sim/tests/test_erroramp.py` runs the same gate on `error_amp`. Re-run the
command without `--check` after any schematic change, and commit both.

## Sizing

| Switch | Instance | Finger width | Fingers (`nf`) | Multiplier (`m`) | Total width | `L` |
|---|---|---|---|---|---|---|
| HS | `XHS` | 10 µm (`W` = 100 µm / `nf` = 10) | 10 | 300 | 10 µm × 10 × 300 = **30 mm** | 0.5 µm |
| LS | `XLS` | 10 µm (`W` = 100 µm / `nf` = 10) | 10 | 100 | 10 µm × 10 × 100 = **10 mm** | 0.5 µm |

Total width is finger width × finger count × multiplier. The finger width is
the appendix screen's 10 µm, the middle of the model's binned range at this
`L` (0.42–20 µm); a 20 µm finger reads 1.8 % higher on-resistance in the same
bin family. Source and bulk are tied on each switch (HS on `VIN`, LS on
`VGND`), as the screen assumes.

## Instance parameters

Each transistor carries its own `format` so the netlist card is
`L`, `W`, `nf` and `m` only. The PDK symbol's default format also writes
`ad`/`as`/`pd`/`ps`/`nrd`/`nrs`/`sa`/`sb`/`sd`; the last set and the first
four are left to the pinned combined library's defaults here, which is the
geometry DR-0001's appendix screened and scaled (`nrd`/`nrs` add a series
resistance that otherwise dominates the channel: 11.06 against 2.17 kΩ·µm for
the NMOS). Extracted source and drain areas and perimeters belong in the
post-layout netlist, with the extraction flow that produces them, not in
the schematic. `sim/tests/test_powerstage.py` refuses a card that carries any
of them.

The ground port is `VGND`, not `GND`: ngspice folds a node named `gnd` onto
the global ground inside a subcircuit, which would bypass the bench's
current-sense source in the LS source path. `error_amp` uses `VSS` for the
same reason.

## Error amplifier sizing

| Device | Role | Model | Finger × nf × m | L | Area |
|---|---|---|---|---|---|
| `XM1`, `XM2` | input pair (PMOS) | `sky130_fd_pr__pfet_01v8` | 2 µm × 240 × 1 = 480 µm | 1.5 µm | 720 µm² each |
| `XM3`, `XM4` | mirror load (NMOS) | `sky130_fd_pr__nfet_01v8` | 7 µm × 1 × 1 | 10 µm | 70 µm² each |
| `XM5` | tail (PMOS, ×4) | `sky130_fd_pr__pfet_01v8` | 5 µm × 2 × 4 | 2 µm | 80 µm² |
| `XPB1` | bias diode (PMOS, ×1) | `sky130_fd_pr__pfet_01v8` | 5 µm × 2 × 1 | 2 µm | 20 µm² |
| `XM6` | second stage (NMOS common source) | `sky130_fd_pr__nfet_01v8` | 5 µm × 2 × 1 = 10 µm | 1 µm | 10 µm² |
| `XP7` | second-stage source (PMOS, ×4) | `sky130_fd_pr__pfet_01v8` | 5 µm × 2 × 4 | 2 µm | 80 µm² |
| `XRz` | Miller resistor | `sky130_fd_pr__res_high_po_1p41` | L = 20 µm (≈ 4.86 kΩ) | | |
| `XCc` | Miller capacitor | `sky130_fd_pr__cap_mim_m3_1` | 50 × 50 µm (≈ 5.0 pF) | | |

The pair's area is the DR-0001 §5.1 offset allocation bought with silicon:
the library's Vth mismatch is `A/√(WL)` per device. Its characterization,
the ranges it reaches, the costs of this size and the alternatives not committed are in
[`sim/error_amp/README.md`](../sim/error_amp/README.md).
