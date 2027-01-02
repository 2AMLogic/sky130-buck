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
| `gate_driver/gate_driver.sch` | Both gate drivers with their level shifters, the dead-time interlock and the high-side low rail (issues #43 and #72). Ports `PWM VIN VDRV VDD18 VREF HG LG VSSH VGND`; `gate_driver/gate_driver.spice` is derived from it. |
| `vdrv_clamp.sch` | The VDRV clamp (issue #25): the VIN-derived gate-drive rail targeting `VDRV ≤ 5.0 V` over `VIN` 3.0 to 5.5 V. |
| `vdrv_clamp.sym` | Its hierarchical symbol with supply `VIN`, reference `VREF`, output `VDRV` and die return `VGND`, for the testbenches and later the top level. |
| `vdrv_clamp.spice` | The netlist `klt netlist` derives from the schematic, committed so a record can pin it. |
| `ocp/` | High-side current-limit sense finger, trip-reference mirror and blanked comparator (issue #44): [`ocp/README.md`](ocp/README.md). |
| `oscillator/oscillator.sch` | The 2 MHz oscillator and PWM ramp with a 5-bit frequency trim (issue #42), ports `VDDC VIN VGND CLK RAMP B0..B4`. |
| `oscillator/oscillator.spice` | Its derived netlist, as an includable `.subckt`. Generated; never edited by hand. |
| `xschemrc` | Project rc file: puts the PDK's `libs.tech/xschem` on the symbol search path through `$PDK_ROOT`/`$PDK`, which `klt netlist --pdk` exports. |

## Regenerate the netlists

```
klt netlist design/half_bridge/half_bridge.sch -o design/half_bridge/half_bridge.spice \
    --block --pdk sky130A --rcfile design/xschemrc --relative-paths --canonical-wrap
klt netlist design/gate_driver/gate_driver.sch -o design/gate_driver/gate_driver.spice \
    --block --pdk sky130A --rcfile design/xschemrc --relative-paths --canonical-wrap
klt netlist design/error_amp/error_amp.sch -o design/error_amp/error_amp.spice \
    --block --pdk sky130A --rcfile design/xschemrc --relative-paths --canonical-wrap
klt netlist design/oscillator/oscillator.sch -o design/oscillator/oscillator.spice \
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

## Gate drivers (issue #43): design note

Revision #72 drives the [same half bridge](half_bridge/half_bridge.spice)
as [the original driver](../sim/gatedrive/records/20261229-165932-11dc50a.md).
The [standalone bench](../sim/gatedrive/README.md) supplies ideal
`VDRV = min(VIN, 5 V)`, `VDD18 = 1.8 V` and `VREF = 1.2 V`.
`DT`, `DEV` and `VABS` remain proposed. The VDRV clamp and its startup
are outside this measurement.

### Signal path and dead time

```
 PWM (1.8 V) -> complementary inputs -> cross-coupled shifter (0..VDRV)
     IN_H AND LG_OK -> down-shifter (VSSH..VIN) -> 4-stage buffer -> HG
     INB  AND HG_OK ----------------------------> 3-stage buffer -> LG
     LG   -> low-trip inverter -----------------> delay -> LG_OK
     HG   -> divider -> two VDRV inverters -----> delay -> HG_OK
```

Only the input inverter uses 1.8 V devices. PWM and its complement drive
the gates of 5 V NFETs. Halving the input shifter NFET widths and adding
`C_A` and `C_B` reduces the kick on the cross-coupled nodes. The PMOS
pair writing the high-side latch still operates from VIN. `R_DN` across
the complementary commands gives the gates some headroom at VIN 5.5 V.
Small MIM capacitors limit feedthrough on the command, latch and stacked
NAND nodes. On the return path `R_SHT` and `R_SHB` scale HG to about
0.81 × HG, so the detector can run from VDRV without the second level
shifter.

Each NAND turns its switch off directly on command. It permits turn-on
only after sensing the opposite gate off. Both delays use a long-channel
inverter with resistive feedback, a MIM load and a restoring inverter.
The LS-off and HS-off delay plates are 7 × 6 and 7 × 7 µm respectively.

[Replaying the worst baseline overlap](../sim/gatedrive/replays/20261229-165932-11dc50a/sf_125C_5p5V_250mA-p1.txt.gz)
shows why increasing delay alone would miss the cause. In period 1 at
sf, 125 °C, 5.5 V, +250 mA, LG was already near zero at 110.2 ns.
As SW rose from −0.51 to 4.74 V over the next 0.3 ns, LG bounced to
0.666 V with the pull-down commanded on. This exceeds the 0.564 V
corner threshold. Coupling through the off switch's gate-drain
capacitance can turn it back on during commutation.

The new output stages hold the off gates more firmly. `LD3_N` grows from
200 to 700 µm total width, `HD4_P` from 1,100 to 3,000 µm. `HD4_N` drops
from 400 to 200 µm to slow the opposing transition. `R_LGT` in the LS
pull-up and `R_LGB` from LG to VSSH leave margin below 5 V for the small
positive kick at the start of turn-off. The latter also feeds VSSH when
LG is high. These measures increase predriver loading, LS rise time and
static current.

### High-side turn-on and the VSSH rail

At VIN of 5 V and above the old shunt could take tens of ns to recover
after the HS gate discharged into VSSH. Once HG reached the rising VSSH
rail, further gate movement depended on the shunt discharging the rail.
The measured 90% level depends on the gate voltage 100 ns after the
command. A long plateau can keep HG above that level even after SW has
reached VIN.

In the [original slowest transition](../sim/gatedrive/replays/20261229-165932-11dc50a/fs_m40C_5p5V_50mA-p3.txt.gz)
(fs, −40 °C, 5.5 V, +50 mA, period 3), the rising command was at
1,100 ns. The following interpolated samples show the plateau and the
shunt gate VG charging. The command-to-threshold delay was 6.55 ns and
the 10–90% time was 73.66 ns.

| Event | Time (ns) | HG (V) | VSSH (V) | VG (V) | SW (V) |
|---|---:|---:|---:|---:|---:|
| 10% | 1106.479 | 4.989 | 0.559 | 0.196 | −0.579 |
| HS threshold | 1106.546 | 4.486 | 0.595 | 0.205 | −0.556 |
| Gate at rail | 1110.000 | 1.091 | 1.091 | 0.333 | 5.493 |
| Plateau | 1160.000 | 1.089 | 1.089 | 0.962 | 5.493 |
| 90% | 1180.137 | 0.900 | 0.896 | 1.181 | 5.493 |
| End of window | 1200.000 | 0.389 | 0.385 | 1.202 | 5.493 |

The revised divider lengths set the unloaded difference near
`1.2 × 145 / 38 = 4.58 V`. The OTA compares scaled VIN and VSSH
against VREF. A shorter bias resistor and a 200 µm shunt (formerly
1,000 µm) improve the available current per unit gate capacitance.
`C_DAMP` couples a rise of VSSH directly to VG and `R_FB` supplies a
DC feedback path. This trades regulation accuracy for damping. At low
VIN the residual positive VSSH can reduce HS overdrive. The testbench
retains the divider and rail nodesets and rejects nonphysical operating
points using VSSH and the reference current.

The 80 parallel 50 × 50 µm plates from VIN to VSSH still occupy
0.20 mm² before routing, about 400 pF at 2 fF/µm². The new 40 × 40 µm
feedback plate adds 0.0016 mm². These are plate estimates only.

### Revision #72 measurements and remaining limits

The [matched record](../sim/gatedrive/records/20270101-145114-fcb899a.md)
retains startup and six complete periods in all 300 main decks. Overlap
fell from 113 to zero edges out of 3,600. All dead times are between
4.32 and 16.73 ns. On the former worst overlap edge the dead time is
now 8.83 ns. The separate charge upper bound fell from 8.18 to 0.939 pC
per edge at its maximum. All 15 interlock-free controls still overlap.

At the [original slowest point](../sim/gatedrive/corners/20270101-145114-fcb899a/wave-matched-hs.txt.gz)
the 10–90% time fell to 8.77 ns, while command-to-threshold delay rose
to 9.91 ns. The [new slowest edge](../sim/gatedrive/corners/20270101-145114-fcb899a/wave-worst-hs.txt.gz)
is 9.77 ns at ff, 27 °C, 5.5 V, +50 mA, period 4. Its HG crossings
are 5.030 V at 1610.598 ns and 1.270 V at 1620.366 ns.
All decks pass the repeatability screen over periods 4–6. At VIN 3.3 V
mean drive power in those periods rises from 1.57–1.91 to 2.60–2.92 mW,
above the 2 mW allocation in DR-0001 §4.3.

Peak drives are 4.8535 V HS and 4.9884 V LS. The minimum VGS of
`XM_LS_P2` changed from −5.710 to −5.101 V and the maximum VGS of
`XM_HGDET_N` from 5.823 to 4.580 V. No nonzero §0.6 terminal bound
was exceeded. **Signed zero-volt limits still fail in all 300 decks.**
The HS and LS gates swing past their respective off rails by up to
308 and 258 mV. NAND stack VBS reaches +38.4 mV. Excluding reverse
power-switch VDS, the number of violating extrema falls from 36,733 to
25,333, including 315 below 1 mV in the revision. Reverse VDS occurs
in 256 HS and 236 LS decks, up from 240 and 200. The stand-in diodes
cannot qualify this operation. The six finer-step runs still show
zero overlap, but individual terminal extrema move by up to 23.5 mV.
Numerical uncertainty remains open under §0.4.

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

## Oscillator and PWM ramp (issue #42): design note

Characterization bench: [`sim/oscillator/`](../sim/oscillator/README.md).
Record [`20261229-194825-5cefab0`](../sim/oscillator/records/20261229-194825-5cefab0.md)
(C-full, typical R and C) covers trim range, PVT drift, ramp, startup, current
and terminals; the bench README summarizes it, misses included. `FSW` and
`TRIM-F` stay Proposed.

### Interface

| Pin | Direction | What it carries |
|---|---|---|
| `VDDC` | in | 1.8 V control rail: oscillator, comparator, logic and trim switches. |
| `VIN` | in | The die-side input supply. It feeds only the ramp resistor `XRR`. |
| `VGND` | in/out | Die ground. Every return, the ramp capacitor included, goes here. |
| `CLK` | out | 0 to `VDDC`, one short high pulse (about 8 ns) per period. |
| `RAMP` | out | Sawtooth referred to `VGND`, about 0.1 × `VIN` high; held near 0 V just after `CLK`. |
| `B0`..`B4` | in | Trim code, `VDDC` logic, `B0` the least significant. A higher code is a higher frequency. |

There is no enable: the block runs whenever `VDDC` is up, and `RAMP` follows
`VIN` through the resistor if the oscillator stops.

### Circuit

```
 VDDC --[PMOS switches]--[binary resistor DAC]--+-- CT --> comparator(+)
 VDDC --[2:3 divider]-------------------------------- VTH --> comparator(-) = 0.6 VDDC
                                                 CT --[XMDIS]-- VGND
 comparator --> SR latch --> delayed self-reset; Q --> XMDIS gate and CLK
 VIN --[XRR]--+-- RAMP                (XCR to VGND; XMRR discharges it after CLK)
```

- **Timing.** `CT` (4 pF MIM) charges from `VDDC` through the DAC to 0.6 ×
  `VDDC`, so the RC part of the period is ratiometric to `VDDC`. The DAC sums
  conductances: a base resistor that is always connected plus five
  switched branches, `B4` one unit resistor, `B3` two in series, down to `B0`
  sixteen in series. Frequency is therefore close to linear in the code. The
  unit length differs by up to 7 % between bits, fitted on `tt`/27 °C
  simulations to flatten the steps (delays and resistor parasitics otherwise
  make the low-bit steps larger than the high-bit ones).
- **Ramp and feedforward.** `XRR` (about 2 MΩ) and `XCR` (2 pF MIM) are a
  plain RC from `VIN`. Over one period the ramp covers about a tenth of
  `VIN`, so its height is proportional to `VIN` with no active current, and
  the exponential's curvature is small. The same `R` and `C` set the gain:
  it scales with 1/(f·R·C).
- **Voltage domains.** `VIN` reaches only the poly resistor `XRR`. `RAMP` can
  rise to `VIN` when the oscillator is stopped, so its discharge device
  `XMRR` is `nfet_g5v0d10v5`, gated from 1.8 V logic. Every other MOSFET is
  `*_01v8` on `VDDC`.
- **Poly resistors.** All resistors are `res_high_po_0p35`. `res_xhigh_po`
  would be smaller, but in the pinned library under ngspice 47 its body
  resistance did not move between −40 and 125 °C although its model card
  states −1470 ppm/°C: the body is a behavioural resistor and its `.model`
  temperature coefficients have no effect. A temperature claim built on it
  would be false.
- **Process sensitivity.** The library ties the narrow poly resistor's width
  to the MOS corner's poly CD. Design probes of an earlier revision moved by
  about ±3 % between `ss` and `ff` with the R/C sections typical, enough to
  miss a trim endpoint on those sections. The sweep confirms it: `ss` misses
  the 1.40 MHz end and `ff` the 2.60 MHz end.

### Assumptions and bench loading

| Assumption | Value | Status |
|---|---|---|
| `VDDC` | ideal 1.8 V source | The control-rail regulator is not designed. |
| `VIN` | ideal source, no bond wire | Standalone characterization. |
| Trim bits | ideal sources following `VDDC` | The trim register is not designed. |
| Load on `CLK` / `RAMP` | 20 fF / 50 fF | Stand-ins for the undesigned gate logic and PWM comparator. |

The threshold divider and the comparator bias (a resistor into a diode-connected
NMOS) are on die; no external reference is used. The PWM comparator must
accept an input near `VGND`: the ramp starts there.

## VDRV clamp (issue #25): design note

Regenerate the netlist and check the committed one against the schematic:

```
klt netlist --block --relative-paths --pdk sky130A --rcfile design/xschemrc \
    -o design/vdrv_clamp.spice design/vdrv_clamp.sch
klt netlist --block --relative-paths --pdk sky130A --rcfile design/xschemrc \
    --check -o design/vdrv_clamp.spice design/vdrv_clamp.sch   # exit 0 = match
```

Set `PDK_ROOT` to the parent of the pinned install (`~/.ciel` for
`~/.ciel/sky130A`, see `sim/pdk.json`). The
`--block` form emits an includable `.subckt` (no trailing `.end`), which
`sim/harness/vdrv.py` copies verbatim into every VDRV testbench fragment, so
the fragment a record freezes and snapshots *is* the DUT plus its stimulus.

### Candidate revision for issue #45

The divider targets 4.90 V at the 1.20 V reference. Its two 0.35 µm-wide
`res_high_po` legs have lengths of 14,680 and 4,760 µm. The linear
resistor model also avoids a spurious DC solution seen in the long xhigh
divider during the die-ground translation test. The reference resistor
is now 4,000 µm long and the bias mirror is unity ratio.

In dropout, `R_PULL` conducts from VIN to the pass gate and `R_SINK`
conducts from the gate to the OTA sink drains. Their nominal length ratio
of 10 to 1 puts the gate near VIN/11 when the sink is fully on. The finite
DC headroom and series impedance limit how much gate-drain feedthrough
reaches the sink transistors. Both their VDS and the minimum gate voltage
relative to die ground are measured. The pass width and four-pin interface
are unchanged from issue #25.

The rail uses 80 parallel 50 × 50 µm MIM plates. At the DR-0001 estimate
of 2 fF/µm², this gives 400 pF. A series RC from rail to pass gate adds
8 pF of Miller compensation. A 2.8 pF capacitor across the upper divider
leg supplies phase lead. Together the three capacitors occupy 0.2054 mm²
of plate area, 31.6% of the proposed 0.65 mm² total macro budget, before
spacing, contacts or routing. The fixture supplies no external rail capacitor.

**Results.** Matched grids and per-point tables are in the
[record index](../sim/vdrv-clamp/records/README.md). No spec row is claimed.

- No-load rail at most 4.901 V and IQ at most 1.74 µA over 60 points.
- Ripple at `VIN` 5.5 V falls from 2.54–2.73 to 0.67–0.70 V p-p (both
  charges) and from 0.89–1.36 to 0.22–0.32 V p-p (LS).
- No non-positive loop margin was observed. The smallest are 32° and 4.0 dB
  (0.70 mA, 5.5 V), below the bench's 45° / 6 dB screen.

Open trade-offs: start-up is much slower (up to 160.1 µs to come within
0.10 V of the final rail, next section), `XM_IN1` `VGS` goes positive by up
to 1.09 V during ramps, and at no load the rail stays at 5.5 V after a fast
line step.

### Start-up sequencing (issue #56)

On a 1 V/µs power-on the rail comes within 0.10 V of its final value 5.7 to
160.1 µs after `VIN` leaves 0 V (60 C-full points, ideal `VREF`, no load on
the rail). That delay reaches neither proposed `SS` row, so the clamp is
kept and the power stage waits for the rail.
[Records, comparison and assumptions](../sim/vdrv-clamp/records/README.md#issue-56-conclusion-the-rail-against-the-ss-rows)

The power stage waits because of where the evidence starts. Every
pulsed-load record begins from the settled no-load rail. None applies gate
charge to a partly charged rail, and the gate-driver records use an ideal
`min(VIN, 5 V)` rail.

This is a requirement between blocks. It adds no spec row and changes no
bound in `spec/`. The gate applies to both starts of spec §0.4. The two
times are for the power-on start.

| Requirement on the power stage | Number | Read from the start-up trace |
|---|---|---|
| **Rail-ready gate** (pass or fail). No commanded SW pulse until the rail is ready. Both power gates stay at their off levels until then. | `VDRV ≥ min(VIN − 0.10 V, 4.80 V)`: 2.90, 3.20, 4.80 and 4.80 V at `VIN` 3.0, 3.3, 5.0 and 5.5 V | `VDRV` and `VIN` against die ground at the first commanded SW pulse, located as §0.4 locates it on the UVLO sweep (SW rising through half the local supply) |
| **Rail allowance** (recorded). The wait the soft start has to leave room for. | 160.2 µs (160.125 µs at the slowest of 60 points) | Time from the start of the `VIN` ramp to the first commanded SW pulse |
| **Ramp after the gate** (pass or fail). First pulse to filtered VOUT at 90 %. | At most the `SS` maximum less the wait: 839.8 µs (target) or 339.8 µs (stretch) at the 160.2 µs allowance | Time from the first commanded SW pulse to the §0.4 90 % crossing |

- The `SS` minimum (100 µs target, 50 µs stretch) still applies in full from
  the `SS` clock. The gate opens as early as 5.7 µs after `VIN` leaves 0 V,
  so the rail does not guarantee it.
- The allowance is measured with an ideal reference on C-full. A real
  reference, the UVLO, the gate's own logic and C-rc are not in it. A
  longer wait on the full start-up run shortens the ramp limit by the same
  amount, so that run has to read all three numbers from one trace.
- The soft-start reference ramp does not exist yet. If it starts at UVLO
  release instead of at the gate, it has run for up to 160 µs before the
  first pulse. The `SS` limits on VOUT drop, overshoot and inductor peak
  then apply to a reference that has already risen. This note records the
  dependency and measures none of it.
- On an enable start the rail is treated as down. Left running in
  shutdown, the clamp alone draws 1.45 to 1.65 µA at 27 °C/5.5 V, above the
  proposed `IQ-SD` bound in both tiers. The gate applies. Its delay is
  unmeasured until the clamp has a shutdown path.
- A lower gate would open sooner. No record times one, and none shows the
  gate drivers or the clamp starting from a lower rail.
- `harness.vdrv_ready.ready_threshold_v` returns the gate voltage for a
  bench, and `sim/tests/test_vdrv.py` holds it to the recorded thresholds.

Block-level `SS` stays ungraded in both tiers until that full start-up run
exists.

### Issue #25 design and measurements

#### Design requirement

Spec rows `DEV` / `VABS` (both still *Proposed*) and DR-0001 §3.1: the
power-gate swing must never exceed 5.5 V and the design target is
`VDRV <= 5.0 V` at **every** `VIN`, while `VIN` runs 3.0 to 5.5 V; the
low-side gate swings ground to `VDRV` and the high-side PMOS gate swings
`VIN` to `VIN − VDRV` (DR-0001 §3.2, no bootstrap). Any drop at `VIN` 3.0 V
raises the switches' on-resistance, the binding point for `EFF-LOAD`.
`sky130_fd_pr` ships no Zener device, so the clamp has to be built from
transistors, resistors and a reference.

#### Options considered

| Option | Why not |
|---|---|
| **Buffered resistive divider** `VDRV = k·VIN` | `k <= 0.909` to stay under 5.0 V at 5.5 V costs 0.27 V at `VIN` 3.0 V (2.73 V drive, about +11 % PMOS `R_on·W` from the DR-0001 appendix table), exactly where the drive binds. Rejected. |
| **Shunt "Zener" with a series resistor** | The series element carries the 2 MHz gate-charge pulses: low enough not to droop at 3.0 V (ohms), it burns `(5.5 − 5.0)/R` at 5.5 V (hundreds of mA); high enough not to, it drops volts on every 13 to 40 mA gate edge. A diode-connected MOS string has no accuracy (+/-1 V over PVT). Rejected. |
| **Series-pass regulator** (chosen) | A `pfet_g5v0d10v5` pass from `VIN`, an error amplifier comparing a feedback divider against the 1.20 V reference, and an on-die capacitor. Below about 5 V of `VIN` the amplifier rails low and the pass is an ohm-class switch (`VDRV` follows `VIN`, the 3.0 V drive is kept); above it the loop holds `VDRV = VREF·(1 + R_FA/R_FB) = 5.0 V`. Its price is speed: the amplifier must slew the pass gate out of saturation when `VIN` ramps through 5 V, and the loop needs a rail capacitor to be stiff and stable. Both are measured, not assumed: see the records and "Findings". |

#### Circuit

```
 VIN --> XM_PASS --> VDRV ----> XR_FA --> FB --> XR_FB --> VGND
         ^                |                   |
         |             XC_VDRV             (to OTA '+')
      EA_OUT                |
         ^                 vhs_lo = VIN - VDRV   (the HS driver's low rail, made by the driver)
    OTA: M_IN1 (FB) / M_IN2 (VREF) PFET pair, M_TAIL, M_MIR1..4, M_MIRP1..2
    Bias: R_BIAS, M_BIASN1 (diode), M_BIASN2 (x2), M_BIASP1 (diode)
```

- **Die ground.** The clamp has four pins: `VDRV VREF VIN VGND`. The
  divider foot, the capacitor, the NFET sources and bodies and the resistor
  substrate terminals all go to `VGND`, never to SPICE node 0, so a caller
  connects them to the die ground behind its bond wires and `VREF` is
  referred to the same node. The isolated benches tie `VGND` to 0. With
  the earlier three-pin netlist, a +50 mV die return moved `VDRV` minus that
  return from 5.009997 to 5.167984 V (`tt`/27 °C, `VIN` 5.5 V, review of
  PR #33). `sim/tests/test_vdrv.py` repeats the two operating points on this
  netlist and requires agreement within 0.1 mV.
- **Which rail drives each switch.** The **low-side** gate driver is an
  inverter between ground and `VDRV`. Its gate swings 0 to `VDRV` and
  draws the LS turn-on charge from the clamp each cycle. The **high-side**
  PMOS gate swings from `VIN` (off) to `VIN − VDRV` (on): its driver's low
  rail is `VIN − VDRV`, a level-shifted copy of `VDRV` that the driver, not
  the clamp, produces (the clamp output is ground-referenced; the records
  report the HS drive as `VIN − vhs_lo` for the ideal copy). The HS gate
  charge comes from `VIN` through the pull-up and leaves to ground through
  the pull-down, so it does not flow through `VDRV`; the conservative
  `rail-pulse` record draws both charges from the rail anyway and
  `rail-pulse-ls` draws the LS charge alone.
- **Devices.** Every device is `sky130_fd_pr__*_g5v0d10v5`: the pass, the
  OTA's PMOS devices (sources at `VIN`), the OTA's NMOS mirrors (the pass
  gate node reaches `VIN`), and the pull-down. No `*_01v8` device is in the
  block. The records check every device's signed VGS, VGD, VDS and VBS
  against the spec §0.6 windows over every run.
- **Reused from `2AMLogic/sky130-ldo` at `e63c86f`** (`design/ldo_3v3in_1v8out.sch`):
  the bias cell `R_BIAS` / `M_BIASN1` / `M_BIASN2` / `M_BIASP1` and the OTA
  `M_TAIL` / `M_IN1` / `M_IN2` / `M_MIR1..4` / `M_MIRP1..2`, topology and
  device sizes unchanged (`R_BIAS` lengthened 370 to 740 for a lower
  quiescent current). **Not carried over**: the LDO's enable, soft-start,
  current-limit and thermal cells (the clamp has no enable), and its Miller
  compensation (`C_COMP` + `R_CZ` across the pass): the Miller capacitance
  at the pass gate is the amplifier's slew load, and a slow turn-off is
  exactly what lets `VDRV` follow a 1 V/µs ramp through 5 V. The xschem
  netlist carries `ad/as/pd/ps/nrd/nrs`; the `nrd`/`nrs` squares these wide
  devices get (0.003 to 0.7) were checked to move the operating point by
  less than 0.01 % against the library defaults (DR-0001 appendix warns
  about `nrd=nrs=1`, which these are not).
- **What the circuit assumes** (all stated, none designed here):

| Assumption | Value | Where it comes from |
|---|---|---|
| Reference `VREF` | 1.20 V, ideal | the sibling bandgap's nominal output; DR-0001 residual 1 says the block's 1.8 V reference has no ratified home, so the clamp takes the 1.20 V rail at its pin. Divider ratio `R_FA/R_FB = 519/164` gives `VDRV = 1.20 × 4.165 = 5.00 V`. |
| Bias current | `I_BIAS = (VIN − V_NB)/R_BIAS`, 1.2 µA at 3.0 V to 2.5 µA at 5.5 V; OTA tail 4 × `I_BIAS` | `R_BIAS` = `res_xhigh_po` W 0.35 L 740, about 1.9 MΩ |
| On-die rail capacitor | 100 pF MIM (`cap_mim_m3_1` 50 × 50 µm, MF 20 = 50 000 µm²), about 0.05 mm² at 2 fF/µm² (DR-0001 §4.1) | spec §0.2 lists no external `VDRV` capacitor; this is 8 % of the `AREA` budget |
| Pass device | `XM_PASS` W 100 × mult 10 = 1.0 mm, L 0.5 µm; `R_on·W` 2.3 kΩ·µm (`tt`/27 °C) to 9.9 kΩ·µm (`ss`/125 °C) at 3.0 V, so 2.3 to 9.9 Ω fully on; about 2 pF of gate | DR-0001 §4.1 sizing and appendix screening |
| Gate-charge load | One fixed turn-on charge per switch per 500 ns, with a 5 ns current plateau and 1 ps edges | [Power-stage record #24](../sim/powerstage/records/20261228-162445-d77d2e9.md#grid), matched by process, temperature and `VIN` |

#### Records (`sim/vdrv-clamp/records/`)

All are append-only, run with `python3 -m harness.cli vdrv <experiment>`
over the block's C-full grid (`tt,ff,ss,fs,sf` × −40/27/125 °C × `VIN`
3.0/3.3/5.0/5.5 V) unless the record says fewer:

| Record | Grid | What it gives |
|---|---|---|
| `vdrv-clamp-rail-dc` | 60 | No-load rail, quiescent current (bias + OTA + divider), every device terminal at the operating point. |
| `vdrv-clamp-rail-pulse` | 60 | Rail min/max under both gate charges at 2 MHz (the conservative bound), the HS drive `VIN − vhs_lo`, the no-load window before it, every device terminal over the run. |
| `vdrv-clamp-rail-pulse-ls` | 30 (`VIN` 3.0, 5.5 V) | The same with the LS charge alone, the charge the rail physically supplies. |
| `vdrv-clamp-vin-startup` | 60 | 0 V to `VIN` at 1 V/µs: peak rail, time above 5.0 V and 5.5 V. |
| `vdrv-clamp-vin-step` | 15 (`VIN` 5.5 V) | The 3.0 to 5.5 V step at 1 V/µs: the same, plus every device terminal. |

The [record index](../sim/vdrv-clamp/records/README.md) gives the per-point
charges, the timing and the integral checks. The power-stage bench used
ideal drives of 3.0, 3.3, 5.0 and 5.0 V at `VIN` 3.0, 3.3, 5.0 and 5.5 V.
The clamp bench holds each corresponding charge fixed throughout the run,
including during rail droop. The two 5.0 V drive cases use separate
measurements because the switch-node excursion depends on `VIN`.

#### Added on-resistance at VIN 3.0 V

At `VIN` 3.0 V the [both-charge sweep](../sim/vdrv-clamp/records/20261228-205044-576b50f.md#points)
reaches its minimum of **2.702275 V** at `ss`/125 °C. Both switches see
the same drive magnitude. The 0.297725 V drop spans 0.59545 of the interval
from 3.0 to 2.5 V in the DR-0001 appendix. For each switch, interpolate
the width-normalized resistance `R_on·W` at that corner and divide by
width in µm. The increment is `(R_on·W at 2.5 V − R_on·W at 3.0 V) × 0.59545 / W`.

| Switch | `R_on·W` at 2.5 V (Ω·µm) | At 3.0 V (Ω·µm) | Slope (Ω·µm/V) | `R_on` at 3.0 V | Added at 2.702275 V | Total at minimum |
|---|---:|---:|---:|---:|---:|---:|
| HS PMOS, 30 000 µm | 11 934 | 9 899 | −4 070 | 330.0 mΩ | **40.4 mΩ** | 370.4 mΩ |
| LS NMOS, 10 000 µm | 3 839 | 3 256 | −1 166 | 325.6 mΩ | **34.7 mΩ** | 360.3 mΩ |

These are device estimates before extracted routing resistance. The appendix
covers `tt`, `ss` and `ff`. The `sf` and `fs` points have rail measurements
only. With LS alone the minimum is 2.904857 V at `sf`/125 °C, outside that
table's process coverage.

#### Findings for a later decision record

1. **Quiescent current is unallocated.** The clamp draws 3.0 to 12.7 µA from
   `VIN` at no load (record `rail-dc`), against a DR-0001 §5.2 table that has
   no line for it and already allocates 58 µA of the 60 µA `IQ` bound. With
   the clamp the total is 61.0 to 70.7 µA, over the bound by 1.0 to 10.7 µA.
2. **The 5.0 V target is missed in DC at `VIN` 5.5 V.** All 15 points at
   5.5 V sit above it, from 5.0025 V (cold points of all five corners
   are within 5 mV) to 5.0275 V (`fs`/125 °C). Every point at `VIN` 5.0 V and
   below is at or under 5.0 V. The 5.5 V window is not exceeded in DC.
3. **Both simulated ramps cross 5.5 V at all 15 points ending at 5.5 V.**
   The peak excess at startup is about 0.45 to 51 µV, and on the line step
   about 0.66 to 51 µV. At 1, 0.5 and 0.25 ns the same crossings appear.
   The rail spends about 3.00 µs above 5.0 V. Above 5.5 V it spends about
   0.92 to 1.42 µs at startup and 1.63 to 2.04 µs on the step. The
   remaining 45 startup points stay below both thresholds. At no load the
   divider discharges the rail. At the end of the measurement window the
   5.5 V cases still read 5.488 to 5.494 V at startup and 5.493 to
   5.500 V on the step. The record index gives the crossing-time brackets,
   the open terminal comparisons and the scope of the numerical evidence.
   [Ramp crossings](../sim/vdrv-clamp/records/README.md#ramp-crossings)
4. **The 100 pF rail misses the loaded 5.0 V target at every 5.5 V point.**
   With both gate charges the rail spans 2.702 to 3.000 V at `VIN` 3.0 V.
   At 5.5 V it spans 2.767 to 5.499991 V, with 2.536 to 2.732 V peak to
   peak across corners. LS alone gives 0.893 to 1.358 V peak to peak at
   5.5 V. Both sweeps stay within the 5.5 V window.

   For a 50 mV droop budget, the largest LS charge (81.21 pC at `ff`/125 °C)
   gives `C = Q / ΔV` ≈ 1.62 nF, or 0.81 mm² at 2 fF/µm². This exceeds
   the entire 0.65 mm² `AREA` budget. With both charges and zero recharge
   between edges, the largest sum (340.40 pC at `ff`/125 °C, `VIN` 5.5 V)
   gives 6.81 nF or 3.40 mm². These estimates assume the capacitor supplies
   the entire pulse. Spec §0.2 provides no external `VDRV` capacitor.
5. **The amplifier output is pulled below ground under the pulsed load**, to
   −0.132446 V with both charges at `ss`/125 °C, `VIN` 3.3 V, and −0.042560 V
   with LS alone at `sf`/125 °C, `VIN` 3.0 V. Both violate the §0.6 NFET VDS
   window of `M_MIR2` and `M_EAPD`.
