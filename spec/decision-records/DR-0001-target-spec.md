# DR-0001 — Partially ratify the target specification

**Status: RATIFIED** for the verification plan on merge of the pull request
that carries this record (issue #1). The scope covers the grading conventions
and fixtures in spec §0.1–§0.7, including the disposition of required
points and dies, and the `PVT` and `MC` matrices in both tiers.
The converter targets remain proposed until the evidence in §9 is recorded
and the rows are ratified in a subsequent decision record.

- **Date**: 2026-12-15
- **Revision 2026-12-16** (EE review of `8449438`): spec §0.1 adds the
  C-skew `sf_<rc>`/`fs_<rc>` sections to the high-duty `DT` check and §0.5 adds
  the 6 `sf_mm`/`fs_mm` high-duty cells (F1, F4); §0.2 fixes the control-rail
  capacitor's effective C, ESR, connection and use (F2); §0.4 requires
  converged `SS` peaks (F3). No row bound changed. The market review's
  findings concern proposed rows outside this record's ratified scope and are
  not addressed here.
- **Revision 2026-12-16b** (Judge review of `76f75ae`): §0.1 now lists the 7
  runnable C-skew sections explicitly (21 points per tier; `sf_lh` is not
  defined in the combined deck and its `DT` disposition stays open under
  §0.7) and `klt pdk corners` is only a cross-check; §0.4 bounds the `SS`
  convergence refinement to windows around SW edges and peaks; §0.5 adds the
  C-skew calibration, the `sf_mm`/`fs_mm` stimulus and variation-witness
  coverage; the `PVT`, `DT` and `MC` rows and README account for C-skew. No
  row bound changed.
- **Revision 2026-12-16c** (EE review of `88e557f`): spec §§0.4–0.5
  retain shared shoot-through charge constraints when grading points
  and dies.
- **Revision 2026-12-16d** (EE review of `ed581b7`) carries each die's
  joint charge interval for a transfer direction into the sampled-cohort
  mean + 3s calculation in spec §0.5.
- **Revision 2026-12-16e** (EE review of `725f9ad`) checks the lowest
  directional cohort mean + 3s allowed by those intervals before leaving
  the charge endpoint open, including when a die's upper bound is unbounded.
- **Revision 2026-12-16f** addresses the Judge and EE reviews of `8bd66a2`.
  Spec §0.5 retains proven failures for required cohort statistics, including
  two-sided windows with unresolved measurements. The `FSW` grade covers
  the tested loads in both tiers (§§0.4–0.5). Coverage between them stays
  open.
- **Revision 2026-12-16g** (Judge and EE reviews of `c5e361b`) bounds
  direct channel current by Kirchhoff's current law (KCL) on the SW
  network. Spec §§0.4–0.5 carry both bounds into the edge and cohort grades.
- **Specification**: [`../target-spec.md`](../target-spec.md)
- **Supersedes**: the README's DRAFT target table, with the stretch ripple change documented in §2.
- **Author**: Builder agent (drafted per #1).
- **Claims made**: none. This record sets targets, a method, and a set of
  adopt-or-keep decisions. It runs no schematic, simulation or layout. The
  only tool runs behind it are PDK document reads, three `klt pdk` queries and
  single-device DC screening probes (appendix), each described where it
  is used. No screening number sets a spec row.

## 1. Decision

Ratify the grading conventions, corner sets, external-part fixtures, package
assumptions and verification matrices. Use the following design choices to
guide implementation and collect the evidence in §9 for the proposed rows.

1. **Power devices**: high-side `sky130_fd_pr__pfet_g5v0d10v5`, low-side
   `sky130_fd_pr__nfet_g5v0d10v5`; the gate-drive rail is clamped to ≤ 5.0 V
   at every VIN; no bootstrap (§3).
2. **Domains**: a 1.8 V controller (`*_01v8`) on an internal rail, 5 V
   devices on every node that touches VIN, SW or a power gate (§3, §5).
3. **Control**: voltage-mode PWM with type-III compensation above a
   zero-current boundary, PFM pulse-skipping below it; stability shown by an
   averaged-model loop gain **and** a switched load step, cross-checked (§6).
4. **External parts**: two fixed sets P-T / P-S (spec §0.2), and every
   efficiency number excludes inductor core loss (§4.3).
5. **Electromigration**: budgeted from the PDK's tech-LEF DC limits with a
   0.8 design factor, **before any layout** (§5.4).
6. **Reuse**: the gf180-buck *method* is adopted wholesale; of the sky130
   siblings, the LDO, bandgap and op-amp are adopted *at the interface* with a
   named delta each, and the comparator is kept as a reference only (§8).

## 2. Departures from the README draft

Both tiers use a 20 mV CCM ripple allocation at 1.8 V. This replaces the
stretch draft’s 10 mV value (§4.4).
Two further things changed:

- **The input range.** The README prose said "3.3 V–5.0 V" and the table said
  "3.0 V – 5.5 V". The prose now follows the proposed `VIN` row. The
  harness, the corner set and the sibling decisions use that range, and
  3.0 V is the binding end for the gate drive (§3) and the control rail.
- **"±15 % across PVT"** is kept, and the `TRIM-F` row says how it is met:
  a one-time frequency trim. An untrimmed RC oscillator on this PDK cannot
  hold ±15 % over process (§5.3).

What this record adds, each as a row the draft did not have:

| Added row | Why it was needed |
|---|---|
| `VABS` terminal maximum, `DEV` device flavors and rails | The issue asks for explicit gate-oxide and drain-source limits including switch-node ringing, and for the 5 V / 1.8 V device split |
| `VACC` output accuracy | "DC line/load/temperature accuracy" |
| `MODE` light-load behaviour | "forced-CCM vs PFM pulse-skipping" is a decision, not a default (§6) |
| `TRIM-F` frequency trim | What makes `FSW` ±15 % reachable |
| `ILRIP` inductor ripple | Derived; the number the current limit and the external-part ratings need |
| `RON` on-resistance | The row that carries "efficiency claims must include extracted metal routing resistance" |
| `EFF-LOAD` efficiency at full load | The README's efficiency row is graded at one point; corner behaviour is `rep` until sizing evidence sets a floor (§9) |
| `VRIP-PFM` PFM ripple | PFM ripple is a different quantity from the CCM row the README has |
| `IQ-SD`, `UVLO`, `TSD` | Every buck has them; `TSD` is stretch only. Both public peers carry on-die thermal shutdown, so the target tier's omission is a **named gap against the market**. The integrator must use the `OCP` short-circuit dissipation record to size system protection (target `TSD` and §9); the stretch trip is observed by an up/down junction-temperature sweep to 175 °C |
| `TRAN`, `TRAN-LINE` | "load-step transient recovery" and the line-step bench `CLAUDE.md` names |
| `LOOP` stability margins, `DT` dead time, `SS` soft start, `OCP` trip window | The issue asks for them with trip points |
| `AREA-EFF` | The issue names both area rows |
| `EM`, `PKG`, `PVT`, `MC`, `SIGNOFF` | Required by the issue and `CLAUDE.md` |

The README's stretch column is taken as the stretch tier, specified row by row
rather than by reference to the target.

## 3. PDK device facts and the switch devices

### 3.1 What the PDK documents

Spec §0.6 tabulates the signed VDS, VGS and VBS operating ranges for the two
power and two core device models. Use the source diffusion on the schematic
as the reference even when the channel carries reverse current. The PMOS
power switch has its source at local VIN. The NMOS power switch has its
source at local power ground.
[SkyWater device documentation at 7198cf6](https://github.com/google/skywater-pdk/tree/7198cf647113f56041e02abf3eb623692820c5e1/docs/rules/device-details)

A synchronous buck uses the LS channel in the reverse direction throughout
normal freewheel. During dead time its body diode can take over. Ringing
above local VIN can reverse the HS drain-source voltage as well. The signed
assertions flag all three cases. Record channel and diode currents separately
and qualify each excursion under spec §0.6 before using it for stress, loss
or protection signoff. The forward-device screening in the appendix covers
only forward bias.

Two consequences are pinned in `VABS`:

- The gate-drive rail must never put more than 5.5 V on a power-device gate,
  and the design target is 5.0 V (the voltage the device is named for) at
  **every** VIN, including VIN = 5.5 V. Driving the gates from VIN directly
  would sit on the 5.5 V ceiling with no margin, so `DEV` names a clamped rail
  **VDRV ≤ 5.0 V**.
- No `*_01v8` terminal may see VIN, SW or a power gate. That is a structural
  rule the schematic can be checked against, not a number to simulate.

**Dead-time detector.** Use 0.5 V gate crossings as a diagnostic screen.
For the `DT` timing and overlap verdict use the actual corner thresholds.
For each segment (finger), use its geometry, temperature, process and
frozen model parameters, including its own mismatch draw. Save its local
VBS(t) = VB(t) − VS(t) at the drawn terminals throughout commutation.
Obtain a threshold magnitude Vth(b) at each required body bias b by DC
gate sweep with VBS = b and forward drain bias of VDS = +50 mV for LS
or −50 mV for HS. Read VGS (LS) or VSG (HS) where the drain-current
magnitude reaches 100 nA × W/L (W and L in the same units). A demonstrated
local body/source short permits a single probe at b = 0 for that segment.

At each time use the segment's local gate drive minus Vth(VBS(t)).
Positive values define its on-intervals. A tabulated sweep must bracket
the full observed body-bias range. Include threshold extraction and
interpolation uncertainty in the spec §0.4 crossing-time bounds. A
missing body trace or unqualified threshold over part of an edge leaves
the dependent timing grade open under §0.7. Record the bias range,
probe results and crossing bounds for each segment. Define a
switch's on-interval as the **union** over its segments of the intervals in
which that segment's local gate drive is above its own threshold. Its turn-on
is the start of the union and its turn-off is the end of the union. The paired
dead time, the zero-overlap test and the overlap statistics all use these
unions. A bench that probes fewer than all segments must show that its probes
bound the union (the earliest turn-on and latest turn-off over all segments),
or the grade stays open under spec §0.7.
This follows the distinction between screening and grading in
[gf180-buck DR 0007](https://github.com/2AMLogic/gf180-buck/blob/0aff28c2/spec/decision-records/0007-deadtime-detector-vs-corner-vth.md).

**Direct channel current.** At each instant let T be the part of the
current entering the SW interconnect through a forward HS channel
(VIN → SW) that leaves through a forward LS channel (SW → GND).
Use the following four nonnegative totals over the entire SW network,
whether the drains share a node or are separated by extracted resistance.

- H is the sum of the forward HS channel currents. L is the sum of the
  forward LS channel currents. Take the positive part per segment.
- D is all other current leaving the network, including load current,
  capacitor charging, diode conduction out of SW and reverse HS current.
  S is all other current entering, including capacitor discharge,
  reverse load current, diode injection and reverse LS current. Account
  for every boundary current once, separating channel, displacement, gate
  and diode currents. Count the source or sink at each SW terminal of a
  storage element, even when both terminals lie in the network. Internal
  metal links cancel from the network balance. Sum each direction
  separately so simultaneous injection and withdrawal are visible.

KCL gives `H + S = L + D`. At most D of H can leave by other paths,
and at most S of L can come from other sources. Therefore T is at least
H − D and L − S. It is at most H and L. A cut through the conducting
interconnect that separates **all** HS drains from **all** LS drains
gives a further upper bound F. Sum the positive HS-side → LS-side current
of each link crossing the cut. A reverse link contributes zero. At a
shared drain, or without a supported complete cut, use F_hi = +∞.

Use the supported lower and upper endpoints (subscripts lo and hi),
including measurement and model uncertainty, to compute the bounds in amperes.

```text
I_lo = max(0, H_lo − D_hi, L_lo − S_hi)
I_hi = min(H_hi, L_hi, F_hi)
```

An unsupported minimum of a nonnegative current contributes zero. An
unsupported maximum contributes +∞ unless an independent bound covers
it. Check that the branch bounds admit KCL at each node and that
`0 ≤ I_lo ≤ I_hi` throughout the integration interval. Inconsistent
bounds leave the affected charge ungraded under spec §0.7. Use equality
only when the supported bounds coincide.

The following exact-current cases check the calculation. All values are
in mA. A dash means the channel bounds alone supply the upper endpoint.

| Case | H | L | D | S | F | [I_lo, I_hi] |
|---|---:|---:|---:|---:|---:|---|
| HS off, HS-side capacitance supplies the LS across the cut | 0 | 100 | 0 | 100 | 100 | [0, 0] |
| HS charges its local capacitance, LS supplied by its own capacitance, no forward link current | 100 | 100 | 100 | 100 | 0 | [0, 0] |
| Shared drain, inductor draws 100 and capacitance supplies 100 | 100 | 100 | 100 | 100 | — | [0, 100] |
| Shared drain, inductor draws 30 and capacitance supplies 10 | 100 | 80 | 30 | 10 | — | [70, 80] |
| Only the two forward channels conduct | 100 | 100 | 0 | 0 | — | [100, 100] |

For the third case, the HS can supply the entire load while the capacitor
supplies the LS, or the two sources can exchange destinations. Over an
isolated 3 ns edge with zero background, leading charge and tail, the
interval is [0, 300] pC. The 250 pC grade stays open. Under the same
conditions the first case gives 0 pC and the last gives 300 pC.
Apply the background, tail and joint event-allocation rules of spec §0.4
to both endpoints before grading actual transfers or idle restarts.
Report the worst charge and gate-overlap interval by direction. For an
idle restart, apply the zero-overlap and per-edge charge limits and report
those grades separately from paired dead time (spec §0.4).

At the 20 ns target ceiling, consider three estimates of 19.975, 19.983
and 19.989 ns. Both changes fit the 10 ps refinement tolerance. If each
later change is +¾ of the preceding change, another 18 ps remains and the
limit of the sequence is 20.007 ns. Even a verified contraction bound of
¾ therefore leaves this edge open at the third resolution.

### 3.2 High-side PMOS, low-side NMOS, no bootstrap

**High-side: `pfet_g5v0d10v5`. Low-side: `nfet_g5v0d10v5`.**

The alternative, an NMOS high-side switch, was rejected for the reason
gf180-buck rejected it, which sky130 only narrows: its gate must be driven
above VIN, to VIN + VGS. Hand arithmetic (feasibility, not simulation; no
`sim/` record exists for it) follows.

**Boosted-node voltage and the level shifter (limiting state).** The bootstrap
capacitor charges from VDRV (clamped to ≤ 5.0 V, §1) while SW is low, then
rides on SW. With the high-side on, SW = VIN = 5.5 V and the boosted node is
BST = 5.5 V + VDRV ≈ 10.5 V at VDRV = 5.0 V (10.0 V at VDRV = 4.5 V). That is
a voltage relative to ground, not across the device. The device that sees it is
the BST-domain level shifter: its pull-down is a `nfet_g5v0d10v5` with source
at die GND and its drain pulled to BST through the shifter load. In the
limiting state (high-side on, shifter pull-down off) its drain-to-source
voltage is V_DS = BST − GND ≈ 10.5 V against the 11.0 V drain ceiling of §0.6:
**0.5 V of margin (1.0 V at VDRV = 4.5 V) before switch-node ringing**, which
adds directly to BST. A stacked shifter would split V_DS but adds a device
and a bias rail; this record assumes the single device, which is the stated
limit of the claim.

**Bootstrap capacitor.** The high-side NMOS sized for the PMOS's resistance,
R_on·W = 2.17 kΩ·µm at 3.3 V (§4.1) over W = 10 mm, gives 0.22 Ω with
≈ 20 pF gate capacitance and ≈ 66 pC of gate charge at 3.3 V (§4.1 LS column;
60 pF and 200 pC belong to the 30 mm PMOS and are not used here). Per switching
cycle the capacitor supplies that charge Q_g, so for an allowed droop
ΔV = 0.1 V (the gate drive is already binding at VIN = 3.0 V, where it can
only charge to VIN) C_boot ≥ Q_g / ΔV = 66 pC / 0.1 V ≈ **660 pF**. This is a
lower bound: it omits level-shifter and driver charge and the refresh limit at
100 % duty. At the ≈ 2 fF/µm² MIM density of §4.1 that is ≈ 0.33 mm², against
≈ 0.05 mm² saved by the narrower switch (0.075 mm² PMOS array less ≈ 0.025 mm²
NMOS array): the capacitor costs ≈ 6.6× the area it saves and, off-chip,
adds a pin and a part. Clamping the bootstrap lower to buy V_DS margin starves
the high-side device exactly where its on-resistance already binds, at
VIN = 3.0 V. A PMOS high-side switch is driven between VIN and VIN − VDRV,
needs no capacitor, and keeps every drain voltage in the design at ≤ VIN
plus ringing.

The price is area. The appendix screening at `tt`, 27 °C, \|VGS\| = 5.0 V gives
**1.75 Ω·mm for the NMOS and 5.12 Ω·mm for the PMOS** (a 2.9× penalty); at the
binding gate drive, VIN = 3.0 V, 2.31 and 7.51 Ω·mm (3.3×). This is the largest
single driver of the power-stage width in §4.1 and the reason `EFF-LOAD` is
the row most likely to be revisited.

The public comparison (§7) supports the choice: the one same-class part whose
power-stage topology its datasheet shows, TPS62840, is a PMOS-high-side,
NMOS-low-side design whose on-resistance is specified as a function of VIN.

### 3.3 Corner naming

`tt`, `ss`, `ff`, `sf`, `fs` bind directly to the identically named `.lib`
sections of `sky130.lib.spice` at the pin; `ll`, `hh`, `hl`, `lh` and the
combined `<mos>_<rc>` sections skew resistors and capacitors. C-rc uses the
bare R/C names for typical MOS and the `ss_` and `ff_` prefixes for slow
and fast MOS (spec §0.1). Post-layout grades independently select the
interconnect extraction style in §0.1. For example, a 1,000-square met1
strip has 105, 125 or 145 Ω at low, nominal or high routing R. All three
can occur in a bench using the same MOS section. The installed Magic deck
supplies separate sheet and contact values for each resistance corner.
Use those values at the 27 °C reference. At other temperatures retain
each style's resistance and apply the qualified normalized dependence
for the relevant wire, contact or via class (spec §0.1). An extracted
path check establishes both the reference value and the temperature
response. Missing temperature qualification leaves the affected
routing-dependent grade open under item 19.
[Pinned open_pdks SKY130 extraction rules](https://github.com/fossi-foundation/open-pdks/blob/f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7/sky130/magic/sky130.tech)

The `*_mm` sections enable per-instance mismatch.
The `mc` section enables global process Monte Carlo. The
`sky130.lib.spice` at this pin (`f6eeac7d`) is byte-identical, comments
aside, to the one `sky130-ldo` DR-004 ratified against (`c6d73a35`), so its
corner-name binding carries over unchanged. sky130-ldo DR-003's naming
caveat carries over too: **the corner letters do not predict severity** for
the 5 V devices, so no row infers its binding corner from a name; it is
measured.

## 4. Arithmetic

All of this is arithmetic on the spec's own numbers and the appendix
screening. It is an expectation, labelled `exp` in the spec, never a result.

### 4.1 Switch width, gate charge and area

Feasibility sizing only (this is not the design): HS W = 30 mm, LS W = 10 mm,
both at L = 0.5 µm, gate drive = VIN.

| Quantity | HS PMOS, 30 mm | LS NMOS, 10 mm |
|---|---|---|
| R_on at `tt` / 27 °C, VGS = 3.3 V | 6.93 kΩ·µm / 30 mm = **0.23 Ω** | 2.17 kΩ·µm / 10 mm = **0.22 Ω** |
| R_on at `ss` / 125 °C, VGS = 3.0 V (binding) | 9.90 kΩ·µm / 30 mm = **0.33 Ω** | 3.26 kΩ·µm / 10 mm = **0.33 Ω** |
| Gate capacitance (W·L·C_ox, C_ox = 2.97 fF/µm² from tox = 11.6 nm, plus ≈ 30 % overlap) | ≈ 60 pF | ≈ 20 pF |
| Gate charge at 3.3 V | ≈ 200 pC | ≈ 66 pC |
| Driver peak current for a 5 ns edge | ≈ 40 mA | ≈ 13 mA |
| Diffusion array area (≈ 2.5 µm² per µm of width with shared source/drain stripes, met1/met2 strapping and vias) | ≈ 0.075 mm² | ≈ 0.025 mm² |

The area figure is an estimate, not a layout result. The rest of the block at
the same level of estimate: controller and MIM capacitors (compensation,
soft-start, ramp; ≈ 80 pF at ≈ 500 µm²/pF) ≈ 0.15–0.25 mm², reference ≈
0.08 mm² (the sibling's drawn area), control-rail regulator ≈ 0.02 mm² (a
1 mm pass device for ≤ 10 mA). Total ≈ **0.35–0.45 mm²** against `AREA` 0.65
mm²: the target has margin, the stretch (0.40 mm²) does not.

**Metal routing resistance is a first-order term here.** Sheet resistances at
the pin (`klt pdk stackup`): met1/met2 0.125 Ω/sq, met3/met4 0.047 Ω/sq,
met5 0.0285 Ω/sq, li1 12.8 Ω/sq. A met3 strap 200 µm long at the 46 µm
electromigration minimum of §5.4 is 0.2 Ω — as much as the switch itself, and
12.5 mW at 250 mA. Staying under 0.1 Ω needs ≥ 94 µm of width, twice the
electromigration minimum, and li1 must not be in the path. That is why `RON`
is reported with the extracted power path and why `EFF` is graded
post-layout only.

### 4.2 Inductor ripple and the current limit (`ILRIP`, `OCP`)

ΔIL = VOUT(1 − VOUT/VIN)/(L·f). Target tier, P-T:

| Case | VIN | L | f | ΔIL |
|---|---|---|---|---|
| min, VOUT 2.5 V | 3.0 V | 2.64 µH | 2.3 MHz | **0.069 A** (68.6 mA) |
| min, VOUT 1.8 V | 3.0 V | 2.64 µH | 2.3 MHz | 0.119 A |
| typ | 3.3 V | 2.2 µH | 2.0 MHz | 0.186 A |
| max, VOUT 1.8 V | 5.5 V | 1.76 µH | 1.7 MHz | **0.405 A** |
| max, VOUT 2.5 V | 5.5 V | 1.76 µH | 1.7 MHz | **0.456 A** |

Peak inductor current at 250 mA and the worst ripple is 0.25 + 0.228 = **0.478 A**.
The minimum trip of 0.55 A leaves 15 % margin. At stretch the worst
rated-load peak is 0.500 + 0.251 = 0.751 A against a 0.9 A minimum.
The trip window (0.55–1.4 A target, 0.9–2.2 A stretch) is an allocation for
a VIN-referenced ratioed PMOS sense finger and comparator. Match the sense
finger's VSD to the main PMOS and characterize the static transfer from
main PMOS channel current to comparator input, including input offset.
Use the phase-locked 10 mA/µs load ramp of spec §0.4 at C-full points
and on every §0.5 die and control. Both trip windows start above the
fixture knees, so the change in current during sense delay depends on
L_inc(I) along the ramp. Use the spec §0.2 bias curve for the entire
ramp on each fixture. Sample the signed series-inductor
current at the first rising crossing of the unblanked sense differential
through its trip level. At a switching edge, winding capacitance draws
current around the inductor and the sense path has finite bandwidth.
Record both branch currents, the sense crossing and the latch reset.
The appendix's LS resistance spread cannot establish this HS threshold.

If current reaches the trip threshold during a PWM or PFM pulse, the HS
comparator resets the drive latch within that pulse. After a fault the LS
valley detector holds off retries until the inductor current is below the
minimum trip, including detector error. Thus
each new pulse starts below threshold even during a sustained short. Check
this interlock on every retry. Time the ≤ 50 ns delay from the **main HS
current** crossing its statically calibrated level, upstream of the dynamic
sense path, to the inductor peak defined in spec §0.4. The interval includes
sense delay, remaining leading-edge blanking, level shifting, latch and
gate turn-off.

For a threshold-reaching hard-short pulse, use the table as a bound on the
peak after the upstream HS-current crossing only when the refined trace
establishes all three conditions.

1. The series-inductor current at that origin is at most the tier's
   largest trip current. Measure it separately from main HS current
   because winding capacitance carries current around the inductor.
2. The voltage across the inductive element, excluding the series DCR
   drop, is at most +6.5 V from the origin through the peak. Include
   package effects and SW overshoot.
3. The delay from the origin to that peak is at most 50 ns.

With these conditions, ΔI ≤ 6.5 V × 50 ns / L_inc,min. The table rounds
each current rise upward to the next milliampere. Check the conditions
per pulse, including on sampled dies. Grade the absolute whole-pulse
inductor peak independently, including earlier peaks and pulses without
a resolved threshold crossing.

The table uses the minimum-tolerance floor, the lowest L_inc any run
reaches. Spec §0.2 scales the floor to 0.70 × each run's own L₀, so
nominal-L₀ runs (1.54 µH P-T, 0.70 µH P-S) have a higher floor and a
smaller additional rise under the same conditions.

| Tier | Largest trip | L_inc,min | Additional rise | Peak estimate | Maximum allowed per pulse / minimum Isat |
|---|---|---|---|---|---|
| Target | 1.4 A | 1.232 µH | 0.264 A | 1.664 A | 2.0 A |
| Stretch | 2.2 A | 0.560 µH | 0.581 A | 2.781 A | 3.0 A |

**Fault-fixture check.** At 5.5 V in, 2.5 V out and 1.7 MHz, the target
fixture's 1.76 µH rated-load inductance gives an ideal ΔIL/2 of 227.9 mA.
At 250 mA the predicted valley is +22.1 mA and the peak is 477.9 mA,
within the 0.50 A knee of the spec §0.2 bias curve. If 1.232 µH were held
constant at this corner, ΔIL/2 would be 325.5 mA and the predicted valley
would be −75.5 mA, enough to invoke pulse skipping. For either tier,
maximizing VOUT(1 − VOUT/VIN) gives VIN/4. At VIN(max), minimum L₀ and
minimum frequency this puts the ideal rated-load peaks below 0.480 A P-T
and 0.753 A P-S, within both knees.

At 1.7 MHz the ideal timing reference is T = 588.24 ns, so the 16 grid
onsets run from the first settled HS turn-on in steps of 36.76 ns, with
the last at 551.47 ns after turn-on. The bench takes T from the two observed
turn-ons and obtains the extra offsets from the observed gate and blanking
edges. At each shunt edge a finite inductive voltage implies zero change
in flux linkage across the instant. The same strictly increasing λ(I)
applies on both sides, so the current immediately after the edge equals
the pre-edge current. These are analytical fixture checks. The settled
PWM trace and fault peak still require the converter bench.

The bench must test the voltage and inductance assumptions, the actual
delay, and the first and every later inductor peak through the 1 ms short
and release. Use the 16 uniformly spaced onsets and the edge-relative
onsets in spec §0.4. A short just inside blanking can produce a different
peak from a short just outside it. Record the fastest rise, highest retry
valley, skipped pulses and highest mean die dissipation among the tested
onsets and startup cases. To extend the peak bound to **arbitrary onset**,
establish across the intervening phases the starting-current bound on each
pulse, the series current at the upstream timing origin, the 50 ns delay bound, the upper
inductor voltage and the lower incremental inductance used above. Include
the onset pulse and retries. Bound the peak directly on pulses that never
reach threshold. An equivalent bound over each phase interval is acceptable.
The sampled maximum alone leaves that qualification open (residual 14).
The output capacitor discharges directly into the short. Measure inductor current separately from this discharge current.

### 4.3 Efficiency (`EFF`, `EFF-LOAD`)

At the grading point (3.3 V → 1.8 V, 100 mA, `tt` / 27 °C, P-T) Pout = 180 mW;
the 86 % target allows total loss Pout/0.86 − Pout = **29.3 mW**. With the §4.1 sizing,
D = 0.545 and I_L,rms² = 0.1² + 0.186²/12 = 0.0129 A². The controller
allocation includes the protection circuit.

| Item | Arithmetic | Loss |
|---|---|---|
| HS conduction | 0.0129 A² × 0.23 Ω × 0.545 | 1.6 mW |
| LS conduction | 0.0129 A² × 0.22 Ω × 0.455 | 1.3 mW |
| Inductor DCR | 0.0129 A² × 0.100 Ω | 1.3 mW |
| Dead-time body diode, 10 ns | 0.75 V × 0.1 A × 2 × 10 ns × 2 MHz | 3.0 mW |
| HS switching, 10 ns | 0.5 × 3.3 V × 0.1 A × 10 ns × 2 MHz | 3.3 mW |
| Gate drive | (200 + 66) pC × 3.3 V × 2 MHz = 1.756 mW, + 15 % driver overhead | 2.0 mW |
| Controller, reference, regulator | 0.3 mA × 3.3 V | 1.0 mW |
| Bond wires (§0.3, 2 per net, 0.05 Ω per net typ) | SW 0.0129 A² × 0.05 Ω = 0.65; VIN × D = 0.35; GND × (1−D) = 0.29 mW | 1.3 mW |
| **Total** | | **≈ 14.8 mW** |
| **Expectation** | 180 / (180 + 14.8) | **≈ 92.4 %** |

The estimated margin to the 86 % bound is ≈ 6.4 points at the grading point.
Applying the §4.1 hot/slow, 3.0 V switch resistances (1.43× HS and 1.50× LS)
and stepping inductor DCR from 0.100 Ω typical to 0.180 Ω maximum (1.8×)
raises the weighted sum of these three loss terms by about 1.6× at the same
duty and RMS current. Holding the other terms fixed in this estimate trims
the margin by about one percentage point. At 250 mA (I_L,rms² = 0.25² + 0.186²/12 = 0.06538 A²) the nominal
budget is: HS 8.2, LS 6.5, DCR 6.5, dead time 7.5, HS switching 8.3, gate
drive 2.0, controller 1.0 = 40.0 mW before wires. Bond wires, 2 per net at
0.05 Ω: SW 3.27, VIN (× D) 1.78, GND (× (1−D)) 1.49 = 6.5 mW. Total
≈ 46.6 mW on 450 mW, η ≈ 90.6 %. Two terms are new relative to a thin-oxide design
and are the ones to watch: **dead time** (7.5 mW per 10 ns at 250 mA, 1.7 % of
Pout) and **switching loss**, set by the 200 pC gate charge of a 30 mm
thick-oxide device. The stretch efficiency (90 % at 4 MHz) halves the edge and
dead time (10 ns → 5 ns) so both switching terms hold at their 2 MHz values, and
**quadruples** the gate drive (width × 2 and f × 2 at a
fixed swing, Qg·V·f): 1.756 → **7.02 mW** (8.1 mW with the 15 % overhead) in
continuous PWM at 3.3 V. Recomputed stretch budget at 100 mA, 4 MHz, PWM:
conduction 1.5 mW, DCR 0.8, dead time 5 ns 3.0, HS switching 3.3, gate drive
8.1, controller 1.0, wires 0.7 (2 × (0.10/4) × (0.1² + 0.205²/12) = 0.675 mW; four
0.10 Ω wires per net) = **18.4 mW**, η ≈ **90.7 %** for the illustrative continuous-PWM
case. The ideal nominal boundary estimate is 102 mA. Measure the boundary
and confirm the mode at 100 mA per spec §0.4.
PFM changes both pulse rate and peak and RMS current. The PWM sum gives
no bound or typical estimate for burst efficiency. In PFM, grade the 90 % floor
from load energy divided by input energy over the same ≥ 100 complete
settled burst intervals, including idle input current, extracted switch and
wire losses, and the protection circuit. Apply both the timestep and
endpoint stored-energy tests in spec §0.4 to both efficiency rows in
either mode, and the corresponding charge and energy tests to `IQ`.
For all three measurements the board-side feed probe includes the EN
branch. An independently powered EN could understate the measured input.
With 180 mW output the allowed mean loss is 20 mW. Report the pulse
rate, peak and RMS currents and simulated energy per interval. The
external losses excluded by spec §0.2 still apply.

Whether ≈ 14 mW is achieved is **not** established: it needs the sizing, the
gate charge of the real fingers, the VDRV clamp (§9) and the extracted power
path. `EFF-LOAD` therefore has no floor, and §9 names what sets one.

### 4.4 Ripple and transient (`VRIP`, `TRAN`)

Output ripple p-p ≈ ΔIL/(8·f·Ceff) + ΔIL·ESR + ESL·VIN/L (the ESL voltage is a square wave
at fsw: +ESL·(VIN−VOUT)/L on-time, −ESL·VOUT/L off-time, so its p-p is ESL·VIN/L, taken
at L −20 % and VIN 5.5 V; spec §0.2). Target: 1 nH × 5.5 V / 1.76 µH = **3.13 mV**;
stretch: 1 nH × 5.5 V / 0.8 µH = **6.88 mV**, because the stretch inductor halves L.
For P-T at ΔIL 0.405 A, f 1.7 MHz, Ceff 5 µF and ESR 10 mΩ, the
sum of the three ideal component bounds is 5.96 + 4.05 + 3.13 = **13.14 mV**.
The sum of the three component p-p bounds is **14.60 mV** for stretch at
1.8 V (3.27 + 4.45 + 6.88 mV) and **15.57 mV** at 2.5 V. The component
extrema occur at different times. The sum bounds only the three ideal
triangular-current components. The full fixture also has a 3 pF winding
branch that drives the output ESL at SW edges, with finite attenuation
from the observation filter. Both tiers allocate 20 mV. Whether the
draft’s 10 mV would be met remains open. Grade the peak-to-peak of the
full fixture's capacitor-terminal waveform after the 20 MHz first-order
filter. Report the 2.5 V waveform separately.

At the 20 mV limit, for example, successive results of 19.70, 19.86 and
19.94 mV change by 0.16 and 0.08 mV. The spec §0.4 interval has half-width
at least 0.16 mV and spans at least 19.78–20.10 mV. The grade stays open.
If those increments continue halving, the limiting ripple is 20.02 mV.

For the typical estimates, use 3.3 V → 1.8 V, Ceff 8 µF, ESR 3 mΩ and ESL
1 nH. Form the capacitor current i_C = i_L − IOUT from the ideal triangular
CCM inductor current. Sum the capacitor voltage ∫i_C dt / Ceff, the ESR
voltage ESR × i_C and the ESL voltage ESL × di_C/dt before applying the
20 MHz filter. Take the resulting periodic waveform's peak-to-peak value.
This gives **1.85 mV** at 2 MHz and 2.2 µH (P-T), and **3.7 mV** at 4 MHz
and 1.0 µH (P-S).

The load-step first-order expectation ΔV ≈ ΔI/(2π·fc·Ceff) = 0.2/(2π × 150 kHz
× 8 µF) = **27 mV** against a 180 mV bound (5 % of VOUT would be 90 mV, still
3×); the energy-limited overshoot on unloading the target step (225 → 25 mA
average inductor current, ripple ignored) is √(1.8² + 2.2 µH × (0.225² −
0.025²)/8 µF) − 1.8 ≈ 3.82 mV. If release occurs at the ripple peak of the
nominal 186 mA p-p (225 + 93 = 318 mA) and settles to 25 mA, the same
expression gives ≈ 7.7 mV. Spec §0.4 therefore grades both high-side edges
in PWM and uses burst-relative triggers in PFM. Report the initial inductor
current for each trigger and the worst peak and recovery across triggers.
A filtered excursion strictly outside the band at one common time at or
after the deadline establishes a timing failure when its uncertainty
interval clears the band on all three refined traces. This also grades
a missed deadline when the later maximum or final entry is unresolved.
The 20 MHz filter attenuates the SW-edge C·dV/dt and ESL contributions
to the observed recovery waveform. Retain the measured unfiltered peak
and its own grade (spec §0.4).
The transient rows are deliberately loose: this is the block's first loop,
and the loop-gain cross-check in §6 is what binds.

### 4.5 Reference passives (§0.2 fixtures)

The published values below inform part selection. Spec §0.2 defines the
grading fixture. Both listed inductors have a maximum DCR below the
respective fixture typical, so the stability and transient grades also
use ideal zero-resistance endpoints for DCR and ESR to test low damping.

| Tier | Part | Sourced properties | Fixture assumption it supports |
|---|---|---|---|
| P-T inductor | Murata `DFE322520F-2R2M=P2` (3.2 × 2.5 × 2.0 mm) | 2.2 µH ±20 %; DCR 40 mΩ max; rated 3.3 A, Isat 4.4 A as listed by the distributor, −40…125 °C ([DigiKey listing](https://www.digikey.com/en/products/detail/murata-electronics/DFE322520F-2R2M-P2/16892666); Murata sheet [J(E)TE243A-0040](https://pim.murata.com/asset/pim4/inductor/J(E)TE243A-0040_PDF_INDUCTOR)) | 2.2 µH ±20 %, DCR 0 / 100 / 180 mΩ, Isat ≥ 2.0 A |
| P-S inductor | Murata `DFE322520F-1R0M=P2` | 1.0 µH ±20 %; DCR 19 mΩ max; 5.4 A rated, 6.7 A Isat as listed by [Farnell](https://it.farnell.com/en-IT/murata/dfe322520f-1r0m-p2/power-inductor-1uh-shielded-6/dp/4062081) and [DigiKey](https://www.digikey.in/en/products/detail/murata-electronics/DFE322520F-1R0M-P2/16892665); same Murata sheet | 1.0 µH ±20 %, DCR 0 / 60 / 100 mΩ, Isat ≥ 3.0 A |
| Output capacitor, both tiers | Murata `GRM21BR71A106KE51`, 10 µF ±10 %, 10 V, X7R, 0805, −55…125 °C | Rating, dielectric and tolerance only, from a distributor reproduction of Murata's sheet | 10 µF nominal, 5–12 µF effective at each setpoint, ESR 0 / 3 / 10 mΩ, ESL 1 nH |
| Input capacitor | Same family, 4.7 µF 10 V X7R 0805 | Not individually sourced here | 4.7 µF **effective**, fixed for simulation at every VIN and temperature, with the §0.2 source and ESR/ESL. Physical input capacitance under bias remains to be characterized |

**Not established by these sources, and required before the fixtures are used
to grade a result:**

- the rated-load operating bands of spec §0.2: P-T 1.76–2.64 µH and P-S
  0.80–1.20 µH at operating bias and temperature, checked separately from the
  fault floors. For example, 1.50 µH under target operating bias exceeds the
  1.232 µH fault floor but falls below the 1.76 µH rated-load minimum. Murata's
  sheet defines the 4.4 A and 6.7 A saturation ratings at a 30 % inductance
  drop (page 2); the temperature-dependent incremental curves remain
  unverified;
- the inductance-versus-DC-bias curve of each inductor through the §0.2
  incremental floors through the full allowed fault peaks (1.232 µH out to
  2.0 A for P-T, 0.560 µH out to 3.0 A for P-S, §4.2; the 1.664 A and
  2.781 A estimates are predictions, not the qualification range). The distributor pages give a saturation current but
  not how Murata defines it (percent inductance drop, temperature), and no
  incremental curve. Read it from Murata's published L-versus-current data at
  125 °C and compare with the floor. If a part does not meet the floor, the
  floor in the spec stands and the part is not a valid reference;
- the capacitor's effective capacitance at 1.0, 1.8 and 2.5 V DC bias (including
  the `VACC` output excursions), at −40 and 125 °C, against the **full
  5–12 µF envelope**: a part that clears 5 µF but exceeds 12 µF (e.g. 12.5 µF)
  fails the loop-grading maximum; Murata's DC-bias data was not
  retrieved for this record;
- the P-S inductor against its 0.560 µH floor through 3.0 A (§0.2). A
  1.0 µH part passes only if its incremental inductance stays at or above
  0.560 µH out to 3.0 A at 125 °C; a part that stays above the floor passes.
  Whether `DFE322520F-1R0M=P2` does is unverified, so qualification stays
  open until its curve supports it;
- the DCR, ESR and ESL of the fixture remain chosen envelopes (residual 12).

## 5. Internal allocations

These are budgets the design must fit, not rows the customer sees. They are
recorded here so a later record changes them with its reason.

### 5.1 Reference and accuracy (`VACC`)

The feedback tap is **0.600 V**, not the bandgap's 1.20 V: `VOUT`'s lowest
divider-set value is 1.0 V, and an output cannot be divided *up* to a 1.2 V
reference. 0.6 V is the bandgap output over a matched on-chip 2:1
`res_high_po` divider, so the nominal setpoint is 0.6 V × (1 + R1/R2)
(1.0 V → 0.667, 1.8 V → 2.0, 2.5 V → 3.17). The error amplifier must then
include 0.6 V in its input common-mode range (§8, the op-amp delta).

| Term (linear sum) | Target | Stretch |
|---|---|---|
| Reference | ±2.0 % (untrimmed, 3σ; the bandgap sibling's ratified target) | ±0.5 % (1-point trim; its stretch row) |
| FB divider (external gain ±0.20 % and loaded on-chip tap ratio ±0.199 %) | ±0.4 % | ±0.4 % |
| Error-amplifier input offset (3σ ≤ 1.8 mV referred to the 0.6 V tap, i.e. σ ≤ 0.6 mV) | ±0.3 % | ±0.3 % |
| Finite loop gain, line and load regulation | ±0.3 % | ±0.3 % |
| **Total** | **±3.0 %** | **±1.5 %** (bound ±2 %) |

A linear sum is used because the terms are not shown to be independent
(root-sum-square would give 2.1 %). Every term but the reference is an
allocation; the reference term is the one with a sibling behind it, and §8
says what that is worth. The external gain and on-chip tap act in series.
Their upper factors multiply to 1.002 × 1.00199 = 1.00399398 and their
lower factors to 0.998 × 0.99801 = 0.99601398. Both fit the ±0.4 %
allocation. Spec §0.5 defines the resistor pairs for both external
endpoints at every setpoint and grades them with the loaded tap present.
Those grades use the listed absolute resistor values. Qualify a selected
divider against both gain and absolute-resistance effects or replay the
affected grades over its part tolerances and temperature (spec §0.5).
For stretch, spec §0.5 selects the reference trim code from the loaded
1.200 V bandgap output at one operating point. Near 1.200 V, codes on
opposite sides can exchange rank under timestep refinement. Freeze a code
only after the raw-output means resolve the minimum error or an exact tie.
An ambiguous die remains in the attempted cohort with its dependent grades
ungraded.
Measuring upstream of the 2:1 tap preserves the tap-ratio error in the
divider allocation. Grade closed-loop output accuracy with that code frozen.

### 5.2 Quiescent current (`IQ`)

60 µA × 3.3 V = 198 µW is the whole no-load power. Allocations (target /
stretch) are maxima for the graded `IQ` cells at 27 and 125 °C. The −40 °C
cells are report-only (spec §1–§2).

| Consumer | Target | Stretch |
|---|---|---|
| Reference incl. 0.6 V buffer | 15 µA | 6 µA |
| Control-rail regulator (VDDC) | 8 µA | 4 µA |
| Error amplifier and compensation buffer | 12 µA | 5 µA |
| Oscillator and ramp at their PFM duty | 5 µA | 2 µA |
| PFM, PWM and protection sensing at their no-load duty | 8 µA | 3 µA |
| Bias, UVLO, leakage | 5 µA | 2 µA |
| FB divider (spec §0.2, 1 µA nominal output load at each setpoint, input-current allocation) | 3 µA | 1.5 µA |
| PFM burst energy at no load | 2 µA | 1 µA |
| **Total** | **58 µA** | **24.5 µA** |
| **Bound** | **60 µA** | **25 µA** |

Compute the average from input charge over the full settled measurement
interval and refine it under spec §0.4. The typical expectation
(≈ 60 % of the allocations) is 35 µA / 15 µA. The reference and the
regulator are the two consumers the siblings cannot supply inside
these numbers (§8).

### 5.3 Frequency (`FSW`, `TRIM-F`)

The PDK's resistor and capacitor corner files at the pin spread poly
resistance −8.7 % / +11 % around typical, the metal sheets ±11–18 %, and the
MIM capacitor's areal capacitance −11 % / +12 % (2.00 fF/µm² typical). An RC
oscillator built from them therefore
spreads ±20–30 % over process before any trim, which is why ±15 % *across
PVT* needs `TRIM-F`. The residual budget, each an allocation:

| Term | Share |
|---|---|
| Temperature, −40…125 °C | ±8 % |
| Supply pushing, 3.0–5.5 V | ±4 % |
| Trim quantisation (5 bits over ±30 %) | ±2 % |
| Residual mismatch after trim | ±1 % |
| **Total** | **±15 %** |

The five-bit allocation assumes 32 distinct settings over a span of
60 % of the tier nominal. Uniform spacing would give 60 % / 31 ≈ 1.94 %
of nominal per step. Spec §0.5 grades both span endpoints, the number
of distinct settings and the largest adjacent gap in measured frequency
order on each calibration sweep. It uses the fixed tier nominal as the
step denominator, consistent with the frequency-error budget.

Grade the SW fundamental. Establish a one-clock repeat of the settled SW
waveform for every candidate code and again at each replay point before
using its edge count to measure frequency (spec §§0.4–0.5).
Record the grade at each tested load. Keep coverage of the intervals
between tested loads open until evidence bounds the SW period and
frequency throughout each interval.
Choose each code at 27 °C and VIN 3.3 V, then hold it and the Monte Carlo
parameter draw fixed across temperature and supply. Calibrate each of the
12 C-rc sections there before running its six grading points. Spec §0.5
grades total frequency error from nominal separately from residual mismatch.
The enabled die contributes its own CCM endpoint to the total frequency
error distribution. For the ±1 % residual mismatch grade, replay each
local and joint pair at 3.0, 3.3 and 5.5 V at its specified temperature
with both codes frozen. At each VIN compare drift from each member's
27 °C / 3.3 V calibration frequency. Use the same load in both traces and
the higher of their two CCM endpoints for the paired endpoint measurement.
The control is trimmed independently with local mismatch disabled and
retains the same global process draw in the joint run. Keep the
distributions for each supply separate. Report the demonstrated-pass
fraction over all attempted members and conditional yield over applicable
members under spec §0.7.

No sky130 oscillator evidence exists in the sibling set (gf180-buck's
oscillator decision is a gf180 sibling's, `gf180-rcosc`), so the temperature
term is the one to test first (§9).

### 5.4 Electromigration budget (`EM`)

Source: `klt pdk em-limits --pdk sky130A` at the pin, which reads the PDK's
tech LEFs (DC current density). The limits are per unit width at the LEF's
reference conditions; this record budgets them at 125 °C with a **0.8 design
factor** (this record's choice, not the PDK's: it absorbs slot width, edge
crowding at via arrays, and the difference between a drawn and an effective
width). This factor is a geometry allowance. The LEF values still need a
source establishing their temperature and lifetime applicability at 125 °C.

| Layer | LEF DC limit | × 0.8 |
|---|---|---|
| met1, met2 | 2.8 mA/µm | **2.24 mA/µm** |
| met3, met4 | 6.8 mA/µm | **5.44 mA/µm** |
| met5 | 10.17 mA/µm | **8.14 mA/µm** |
| mcon | 0.36 mA/cut | **0.288 mA/cut** |
| via | 0.29 mA/cut | **0.232 mA/cut** |
| via2, via3 | 0.48 mA/cut | **0.384 mA/cut** |
| via4 | 2.49 mA/cut | **1.99 mA/cut** |
| li1 | not shipped | **open item (§9)** |
| licon | not shipped | **open item (§9)** |

**Loaded duty and sizing current.** The upper regulated output at the 2.5 V
setpoint is 2.575 V target and 2.550 V stretch. At VIN = 3.0 V and full load,
using the high-side switch resistance for the whole cycle gives the initial
duty estimates from the whole-cycle series resistance
R = R_HS,hot + DCR,max + SW wire bank + supply wire bank (§4.1 hot/slow
switch, §0.3 max R per wire, 2 or 4 wires per net, on-die routing excluded):
target 0.330 + 0.180 + 2 × 0.125/2 = 0.635 Ω; stretch 0.165 + 0.100 +
2 × 0.125/4 = 0.3275 Ω. Then (2.575 + 0.250 × 0.635)/3 = 0.9113 and
(2.550 + 0.500 × 0.3275)/3 = 0.9046 before on-die routing. The earlier
0.720 / 0.369 Ω sums carried an unitemized allowance and are replaced by
these itemized paths.
The corresponding estimates for mean HS current are 227.8 and 452.3 mA;
the full-load sizing currents below (0.250 A and 0.500 A) still cover them.

For CCM, use volt-second balance with the routed resistances. With D the
high-side duty and I the average inductor current, the first-order balance is

```text
VOUT + I × R_common = D × (VIN − I × R_HS) − (1 − D) × I × R_LS
```

`R_common` includes inductor DCR, SW routing and SW bond wires. `R_HS` and
`R_LS` include the respective switch on-resistance, routed supply or return
path and bond wires. Extract these paths and verify regulation and duty at
the high end of `VACC` as well as the other operating corners. In the
pre-layout estimate, at 2.3 MHz (target) and 4.6 MHz (stretch) the
0.9113 / 0.9046 duties leave 38.59 ns / 20.74 ns of off-time, against two 20 ns /
two 10 ns allowed dead times (40 / 20 ns). The separate maxima may not coincide
on one die; the joint duty/dead-time condition in the spec `DT` rows records achieved VOUT, fsw,
both dead times and low-side on-time on one run. Residual 15 defines the
evidence for closure and the change to pursue if the timing does not fit.
Include dead time, ripple and current distribution in the switched runs
used for the final current calculation.

Size the VIN-to-HS path initially at the tier’s full rated load, equivalent to
unity duty for the inductor contribution. Use full load for the SW path. The
LS return starts at 0.85 × rated load, based on the low-VOUT, high-VIN corner.
Widths are rounded up to whole micrometers using current divided by the
margin-adjusted limit, **net of slot width**. Cuts are rounded up using
current divided by the margin-adjusted per-cut limit at each level.

| Net | Sizing current | met1/met2 | met3/met4 | met5 | mcon | via | via2/via3 | via4 |
|---|---|---|---|---|---|---|---|---|
| **Target, 250 mA** | | | | | | | | |
| SW, VOUT and VIN → HS | 0.250 A | 112 µm | 46 µm | 31 µm | 869 | 1 078 | 652 | 126 |
| LS → GND | 0.2125 A | 95 µm | 40 µm | 27 µm | 738 | 916 | 554 | 107 |
| **Stretch, 500 mA** | | | | | | | | |
| SW, VOUT and VIN → HS | 0.500 A | 224 µm | 92 µm | 62 µm | 1 737 | 2 156 | 1 303 | 252 |
| LS → GND | 0.425 A | 190 µm | 79 µm | 53 µm | 1 476 | 1 832 | 1 107 | 214 |

Grade the RC-extracted layout at C-full and C-rc, with the tier’s package
and passive tolerances, at all three setpoints including both `VACC` edges.
For each device point use all five routing styles of spec §0.1 and the
four package R/L endpoint pairs of spec §0.3.
Include full load and check for larger branch currents at lower loads and
through the mode boundary. For each segment and via bank, average the
magnitude of its current over whole settled PWM cycles or PFM burst
intervals, including idle time. Include any shared supply and driver current.
Record the maximum of these means and its corner for each path. Where the
mean exceeds the current allocated to that path, resize it for the larger
current, re-extract, and re-grade current density and regulation before
signoff.

What this means for the layout, stated now so the layout does not rediscover
it:

1. Current must be collected as a distributed strap over the whole device
   array and taken to met3–met5, not routed as one wire (§4.1).
2. Via arrays must be drawn over the whole array, or the per-cut limit is
   violated locally though the global count passes.
3. Put the margin-adjusted current-density and per-cut limits in the file
   supplied to `klt power`. `klt pdk em-limits` is the
   source of the metal numbers, and it reports li1 and licon as *not shipped*;
   those two layers are unavoidable in a FET's source/drain path and their
   limits must be pinned from the foundry documentation before the power
   stage's layout is signed off (§9). Until then the EM leg of `SIGNOFF` is
   unmet by construction.

### 5.5 Layout efficiency (`AREA-EFF`)

The convention's typical utilisation is 0.30–0.50 for isolation-heavy analog
blocks and 0.40–0.65 for mixed-signal integration, with no named floor for
either, and it asks that a floor be set from evidence rather than by default.
A buck is power-FET arrays (dense) around a controller (isolation-heavy), so
its floor is taken between the two: **≥ 0.40**, with 0.50 as stretch. The hard
bounds on unambiguous waste are set where the convention's own calibration
case (a bandgap with ~41 µm dead margins) would fail and a compact array
would pass: dead margins ≤ 20 µm (stretch 10 µm), largest empty region ≤ 15 %
of the bbox (stretch 8 %), bbox tightness exactly 1.0. The `economy-review`
verdict is recorded beside the numbers, as the convention's judgment layer.

## 6. Control architecture and stability method

**Voltage-mode PWM, type-III compensation, above a zero-current boundary; PFM
pulse-skipping below it.**

- *Voltage-mode regulation and independent protection.* The voltage loop
  drives the PWM latch from its compensated error voltage. At 2.5 V out and
  3.0 V in the ideal duty is 0.83, where a peak-current-mode loop would need
  slope compensation. The HS PMOS source is local VIN and its drain is SW.
  A VIN-referenced high-side sense finger and fast comparator can reset the
  latch during the pulse (§4.2). The LS detector supplies zero-current
  detection and the post-trip retry interlock. Budget the added sensing,
  level shift and latch in `IQ`, `EFF` and `AREA`, and grade their devices
  in `VABS`. The averaged voltage-loop model describes normal regulation
  with the protection latch inactive.

- *Why PFM, not forced continuous conduction.* Forced PWM at no load would
  switch 266 pC of gate charge at 2 MHz: ≈ 1.8 mW of gate drive alone, nine
  times the whole `IQ` budget (198 µW), and ≈ 3 mW more of switching loss at
  the ±93 mA ripple current the inductor would then carry — twenty-four times
  the budget in all. The README's Iq row is a no-load row, so the question is
  settled by arithmetic. The cost is a second
  operating regime: PFM is graded by its own rows (`VRIP-PFM`, `MODE`, and
  `VACC` in both modes) and the mode boundary is the zero-current point, the
  same boundary the TLV62568 datasheet describes (zero-current detection), so
  no new threshold is invented.
- *Compensation.* Type III (two poles, two zeros) places the zero pair near
  the LC resonance. For P-T: f₀ = 1/(2π√(L·C)) = 37.9 kHz at nominal, 28–54
  kHz across the tolerance corners; crossover is bounded to 100–200 kHz
  (`LOOP`), i.e. f/20 – f/8.5 over the frequency tolerance.
- *No digital partition.* The PWM latch, dead-time non-overlap, gate-drive
  stages and PFM logic are analog-style cells, and soft start is an **analog
  reference ramp, not a counter**. The manifest `kind` that issue #2 sets
  therefore stays `analog`; a later record that introduces a counter or
  divider must say so and #2's manifest changes with it.

**Stability evidence.** At each specified PVT/passive corner and VOUT
setpoint, apply spec §0.4 to the averaged PWM model at 95 % and 100 % of
rated load. The LC resonance and type-III compensator can produce multiple
unity contacts. Keep the complete frequency and margin list at each load.
Every unity frequency must lie in the tier's band, and the least phase and
gain margins govern their respective limits. A pass also requires stable
internal closed-loop poles. For mismatch, spec §0.5 grades gain margin on
the reciprocal linear scale so a die with a verified infinite margin can
contribute to the same statistic as every finite-margin die.

Apply the same 1 A/µs step in both directions in the switched and averaged
models. The target endpoints are
237.5 and 250 mA. Even at 5.5 V → 2.5 V, 1.76 µH and 1.7 MHz, the predicted
boundary is 227.9 mA, leaving a 9.6 mA valley at the lower endpoint. At
stretch, 475 and 500 mA both exceed the worst predicted boundary of
250.7 mA. Confirm CCM at the endpoints and through each ramp and recovery
using the refined switched trace in spec §0.4. A resolved skipped pulse
or valley at or below +1 mA fails `MODE` for the run or sampled die and
leaves the model comparison ungraded. If the mode waveform is inconclusive,
leave both checks ungraded. Record the affected corner and its
automatic-mode waveform.

Use the switched trace's settled pre-step switching period as the common
window length T. Compute a trailing T-wide mean on each VOUT trace,
including the pre-step history, and align both traces at the onset of
the load ramp. At every §0.4 refinement, measure the maximum absolute
deviation of each cycle-mean trace from its own settled post-step mean,
from ramp onset through the end of the run. Center one common recovery
band on the averaged model's settled post-step mean, with a half-width
of 10 % of the averaged model's cycle-mean peak deviation at that resolution.

For each cycle-mean trace, measure recovery time from the start of the
load ramp to the final entry into this common band. Include the band
edges. Use the continuous trailing mean defined in spec §0.4 for peaks
and crossings on both traces. Between an original or T-shifted knot and
the next knot the mean can turn, taking it outside the band even when
both endpoint values are inside. A trace that stays in the band
throughout has a recovery time of zero. Require each trace to stay
inside through the end of the run and observe at least
20 full periods T after its final entry. Extend a short observation to
confirm this. If a confirmed steady-state cycle-mean range extends
outside the band, the comparison fails. With confirmed CCM, a resolved
switched mean strictly outside the common band at or after 1.30 times
the upper bound on averaged recovery also fails recovery at that point
or on that die. Use spec §0.4 to bound the excursion against the common
band and record the resulting one-sided
margin interval. Leave an unconfirmed switched final-entry time unknown.
Otherwise leave inconclusive measurements ungraded under spec §0.7.

For both peak deviation and recovery time, the absolute switched/averaged
difference must be at most 30 % of the averaged value. For example,
final entries at 4 µs (averaged) and 8 µs (switched) fail the comparison.
Use the spec §0.4 interval for each comparison margin. A lower endpoint
of zero meets the inclusive limit. An exact 30 % difference established
independently gives a zero margin. Carry each die's supported margin
interval into the spec §0.5 statistic for that metric. Keep dies with
one-sided intervals in the cohort failure check; a proven deadline failure's
upper end is excluded (M strictly below it). Keep peak and recovery
grades independent.
Use all 145 fixtures (129 plus the 16 VDDC endpoint-pair runs of spec §0.2) per deterministic operating point and the all-typical
fixture and per-cell distributions in spec §0.5 for local mismatch. The large
mode-crossing step remains in `TRAN`; `MODE`, `VACC` and `VRIP-PFM` cover
light-load operation. For the separate `VRIP` test, 1.2 × the boundary may
exceed rated load (273.5 mA in the worst target corner at 2.5 V). Report
the full-load point and omit only that out-of-rating second point. For
`VRIP-PFM`, measure I_ZC on the settled inductor-current waveform at each
corner, setpoint and output-part tuple in spec §0.1. Use 0.90 × that tuple's
boundary load, confirm skipped pulses there and report the
observed mode at I_ZC (spec §0.4).

**Run length, step, steady state** are fixed once in the spec §0.4 and
restated in every result record.

## 7. Public datasheet and literature comparison

The table compares two same-class commercial regulators using their public
datasheets. The no-load comparison below also includes the TPS62260. Nothing is copied from them; the comparison
shows where a 130 nm open-PDK design with 5 V thick-oxide switches can and
cannot sit.

| | TPS62840 (TI, SLVSEC6D) | TLV62568 (TI, SLVSD89B) | **This spec (target)** |
|---|---|---|---|
| VIN | 1.8–6.5 V | 2.5–5.5 V | 3.0–5.5 V |
| IOUT | 750 mA | 1 A | 250 mA (stretch 500 mA) |
| VOUT | 1.8–3.3 V, set by VSET (TPS62841 0.8–1.55 V; TPS62842 1.8–3.6 V) | 0.6–5.5 V, external divider | 1.8 V, divider-set 1.0–2.5 V |
| Switching frequency | 1.8 MHz | 1.5 MHz | 2.0 MHz ± 15 % |
| Quiescent current | 60 nA (power-save) | 35 µA (not switching) | ≤ 60 µA at 27 and 125 °C across all four VIN values (stretch ≤ 25 µA), with a typical expectation of 35 µA |
| Efficiency headline | 80 % at 1 µA load, 3.6 → 1.8 V | up to 95 % | ≥ 86 % at 3.3 → 1.8 V, 100 mA (stretch ≥ 90 %) |
| Output accuracy | ±1.5 % (PWM, VOUT ≥ 1.8 V) | not extracted here | ±3 % (stretch ±2 %) |
| Power stage | PMOS high-side 430 mΩ, NMOS low-side 170 mΩ typ at VIN 3.6 V | 150 mΩ / 100 mΩ | PMOS high-side, NMOS low-side, 5 V devices |
| Current limit | 1.0 / 1.2 / 1.4 A (high-side) | not extracted here | 0.55 / 0.9 / 1.4 A |
| Soft start | 120 µs | not extracted here | 100 µs – 1 ms |
| UVLO | 1.72–1.8 V rising, 1.45–1.75 V falling | 2.3–2.45 V falling, 100 mV hysteresis | 2.4–2.8 V rising, ≥ 100 mV hysteresis |
| Thermal shutdown | 160 °C, 5 °C hysteresis | 150 °C rising / 130 °C falling | not provided (stretch 150 °C) |
| External parts | 2.2 µH, 10 µF out, 4.7 µF in | 2.2 µH, 10 µF out, 4.7 µF in (10 V X7R 0805) | 2.2 µH, 10 µF out, 4.7 µF in, 1 µF control rail |
| Light-load mode | PFM/PWM auto-transition or forced PWM | power-save at light load | PFM with zero-current detection |

Reading of the comparison:

- **Target thermal protection.** The 250 mA target relies on a board-level
  cutoff. To size it, record the input current seen by the cutoff and the
  on-die dissipation waveform through a 5.5 V short, including startup,
  retries and clearing. Identify the fault-onset coverage of each record
  per §4.2 and bound the intervening phases for system qualification.
  Report peak die power, fault energy (integral of
  die power) and sustained retry-average power. The 2.0 A `OCP` ceiling
  applies to peak inductor current. Use the actual input-current waveform
  to establish the protective device's worst-case clearing time, including
  detection and turn-off. Apply the die power history to the selected
  board/package thermal response from the hottest allowed starting
  condition. Verify that the junction stays within its qualified limit
  through clearing and cooldown, and hold the input off while the fault
  persists. A continuously limiting supply must meet that junction limit
  in steady state as well. Report the sourced junction limit, the pre-fault
  junction temperature and the peak through clearing and cooldown. Subtract
  each temperature from the limit to report initial and remaining headroom
  in °C. At zero initial headroom, any positive rise exceeds the limit. A finite clearing
  time needs demonstrated headroom or evidence that junction temperature
  does not rise above its initial value. The cutoff time and allowed watts
  remain open until item 14 supplies the fault and thermal data.
- **VOUT coverage.** The named TPS62840 reaches 1.8 V and above, so it does
  not cover this spec's 1.0 V setpoint; only the TPS62841 variant (0.8–1.55 V)
  does. Output ranges are from TI's device comparison table, SLVSEC6D.
- **Frequency and external parts** are in line with the class: the peers
  switch at 1.8 MHz and 1.5 MHz against this spec's 2.0 MHz (11 % and 33 %
  higher), and both use a 2.2 µH inductor and a 10 µF output capacitor.
  The P-T fixture (spec §0.2) was derived from that: 2.2 µH ± 20 %, a 10 µF
  X7R 0805 ≥ 10 V part (Murata's GRM21B 10 µF X5R data sheet shows ±10 %
  tolerance and an 85 °C ceiling for X5R, which is why X7R is required for
  −40…125 °C), effective capacitance ≥ 5 µF after DC-bias and temperature
  derating. The DCR, ESR and ESL figures are the fixture's chosen envelope
  for this part class, not quoted from one data sheet; the fixture parameters
  are what is binding.
- **No-load switching current.** At 1.8 V out with zero external sink load
  and PFM switching enabled, TI specifies 18.5 µA typical for the TPS62260
  (3.6 V in, 25 °C). This design budgets 35 µA typical at 3.3 V and 27 °C.
  Target maxima at 27 °C and 125 °C are 60 µA each (25 µA each at stretch)
  across all four C-full supply voltages and the three divider settings.
  For a matched comparison with the TPS62260, also measure the 3.6 V,
  25 °C switching point with EN high and zero external load. Record shutdown
  leakage with EN low separately at room temperature and 125 °C. Identify
  the peer's supply, temperature and EN conditions alongside each comparison.
  The maximum at 3.3 V allows 198 µW of no-load power. That is about 1 %
  of the 18 mW delivered at a 10 mA load and about 11 % at 1 mA. At zero
  external load the consumption can reach 198 µW at the specified limit. A tighter room limit
  needs separate leakage and burst data for the reference and controller.
  [TPS62260 electrical characteristics, §7.5](https://www.ti.com/lit/ds/symlink/tps62260.pdf)
- **Accuracy**: ±3 % against ±1.5 %. The TPS62840 figure applies in PWM.
  This row covers PWM and PFM, and its largest allocation is the untrimmed reference
  (§5.1); the stretch row needs the trimmed reference.
- **Efficiency**: 86 % at 100 mA is modest against "up to 95 %", and §4.3
  estimates 92.4 %. The proposed bound comes from the README draft and
  leaves margin for the unmeasured thick-oxide switching terms.
- **Records for market comparison.** Publish the 1.8 V ripple and load-
  and line-step traces with VIN at the pins, load endpoints, slew, mode,
  measurement bandwidth, peak excursion, recovery band and time to
  re-enter and stay in that band. For each specified trigger phase, overlay
  the two parts' traces aligned to step onset where matched data exist.
  Report the worst excursion and longest settling time across those phases.
  Use a common in-range stimulus for both parts and match the inductor
  L/DCR and effective capacitor C/ESR.
  Identify any peer trace outside the target's 250 mA or 3.0–5.5 V
  operating range as an unmatched comparison.
- The 100 mA efficiency fixture excludes inductor
  core/winding AC loss. Full-load efficiency is report-only. For a board
  comparison, also record output energy divided by board-input energy with
  the selected physical inductor at 100 mA and rated load, with matched VIN,
  VOUT, mode and temperature. Report those values separately from the two
  fixture results. Ripple and recovery comparisons need matched VIN, VOUT,
  load, slew, mode and bandwidth. Report peak excursion and settling time separately. For SW,
  the proposed voltage window applies throughout the trace. Record the
  signed peak, duration beyond the applicable continuous voltage limit,
  and repetition interval of successive excursions on the refined §0.4
  trace. A pulsed-rating comparison requires qualified pulse widths and
  repetition conditions on both parts. Compare IQ and shutdown leakage
  separately at matched supply, EN state, load and temperature. Compare DC
  accuracy in the same mode and at the same setpoint.
  Record the inductor's biased L and switching frequency with ripple current,
  gate drive and temperature with on-resistance, load and voltage endpoint
  with startup time, and both the sense-crossing sample and upstream-to-peak
  delay with the peak inductor current.
  Label typical values and guaranteed limits separately.
  Publish the switched and averaged step responses, the loop gain and phase
  traces at 95 % and 100 % of rated load (DR §6), and pad-free macro
  width and height (item 19) when available. Comparable loop margins over
  this passive envelope and comparable public macro dimensions remain open.
- **On-resistance**: 0.23 Ω / 0.22 Ω (HS / LS) expected at 3.3 V against 430 mΩ / 170 mΩ for a
  750 mA part in a 1.5 × 2 mm package. A 130 nm 5 V device is larger per ohm;
  the die area row (0.65 mm² for 250 mA) is where that is paid.

The ripple-current and output-ripple equations, the averaged buck model and
the compensation method are those of Erickson & Maksimović (3rd ed., 2020),
chapters on the buck converter, converter transfer functions and controller
design; the device limits are the SkyWater documentation of §3.1. No other
source sets a number.

## 8. Adopt-or-keep: siblings

Each sibling was read on its `main` on 2026-12-15 (commit pinned below). What
was read is stated per row; none is modified by this issue. "Adopted" means
**taken by pinned reference**, not re-designed here; where a delta remains, it
is named and becomes the input to a later record rather than being resolved
by sizing a second copy.

**The common delta — supply domain.** The controller siblings are 1.8 V
designs (`sky130-opamp`, `sky130-comparator`); the reference and the LDO are
3.3 V designs. This block's rails are 1.8 V (VDDC), a clamped VIN-derived
gate-drive rail, and VIN itself 3.0–5.5 V. Nothing in the sibling set runs
from a 5.5 V rail, and nothing can supply a 3.3 V rail at VIN = 3.0 V. So the
LDO and the bandgap are "adopted at the interface", and the reference's
supply domain is the largest open item in this record (§9).

| Sibling (pin) | What it provides | Decision | What it covers | What it does **not** cover / delta |
|---|---|---|---|---|
| `gf180-buck` (`0aff28c2`) | `spec/target-spec.md` and DR 0001: ID'd rows with grading condition, corner set and external-parts columns; external-part sets; the C-full/C-typ/C-ex scheme; the switching-converter grading method (run length, step, settled-window test); averaged-model + switched-step + ±30 % stability evidence; the EM budget method with a 0.8 factor; the residual register; and, per `CLAUDE.md`, the testbench suite and grader | **Adopted** (methodology and grader reuse) | the structure of the spec, every method in spec §0, the stability evidence, the EM method, the harness to copy in #3 | its **numbers** (6 V devices, 30 kÅ MetalTop, a three-tier structure with a 3.3 V / 1 MHz fallback); its forced-PWM light-load choice (§6); its oscillator decision (a gf180 sibling); its P-T inductor and package figures (re-derived here) |
| `sky130-ldo` (`b57e6a8e`) | 3.3 V → 1.8 V LDO: `pfet_g5v0d10v5` pass device, core-device error amplifier, Iq < 30 µA, C_out window 0.33–4.7 µF; DR-003's 15-corner `R_on·W` characterization of the 5 V PFET; DR-004's corner-name binding; the PDK corner wiring `CLAUDE.md` names | **Adopted at the interface** for the VDDC regulator; **adopted as data** for the HS PFET | the pass-device flavor; the regulator topology and its C_out window; the PFET `R_on·W` table (cross-checked by the appendix screening within 6 %); the corner-name binding | **Not adopted as an instance**: a 50 mA / 5 mm pass device and a routed core of 0.4468 mm² (69 % of this block's whole area budget) for a ≤ 10 mA load; its Iq < 30 µA alone is half of this block's; its ratified input is 2.97–3.63 V and this block's 5.5 V is outside it (the pass device stands 3.7 V there, inside 11.0 V, but PSRR and stability are not ratified there); its stability row is an open gap at 0 mA, while this block's rail never unloads |
| `sky130-bandgap` (`061407ee`) | 1.20 V reference: ±2 % untrimmed (3σ, MC N ≥ 300 + corners), TC < 50 ppm/°C, Iq < 50 µA, 1-point trim ≥ ±5 % (stretch ±0.5 %), supply 3.3 V ±10 %, area < 0.08 mm² | **Adopted at the interface** as the reference | the accuracy and trim **targets**, taken as the reference term of `VACC` (target and stretch); the statistical convention of spec §0.5 | **Kept, not adopted as an instance**: its ratified supply is 3.3 V ±10 %, which this block cannot supply at VIN = 3.0 V — the 1.8 V Banba variant is its *unopened stretch row*; its Iq < 50 µA nearly consumes this block's 60 µA; its 1.20 V output needs the 0.6 V tap of §5.1; and at the pin its implementation does not meet its own rows (post-layout output 1.002–1.007 V against 1.176–1.224 V; TC 142–159 ppm/°C at the schematic layer and 651–797 ppm/°C extracted across 15 corners, against < 50) |
| `sky130-opamp` (`52f90413`) | Two-stage Miller op-amp on 1.8 V core devices: GBW ≈ 16 MHz and PM ≥ 60° met at every corner of its 45-point grid, slew ≈ 20 V/µs | **Adopted at the interface** as the error amplifier's starting topology | the topology and its verified gain/phase behaviour | **Not adopted as an instance**: input-referred offset 3σ ≈ 25 mV against this block's 1.8 mV (3σ) allocation (§5.1); Iq 65 µA against the whole-block 60 µA; input common-mode window 0.72–1.17 V against the 0.600 V FB tap; load 2 pF against a type-III RC network |
| `sky130-comparator` (`546f66d2`) | Clocked StrongARM latch with a static preamp: decision ≤ 1.5 ns at 50 mV overdrive, offset 3σ ≈ 7 mV post-layout, kickback rows; the `*_mm` mismatch method | **Kept as a reference — not adopted** | its mismatch-Monte-Carlo method (per-instance AGAUSS, same-seed disabled control) is adopted for spec §0.5; its offset figures show what sky130 matching gives at these sizes | a clocked 1.5 ns comparator with ≈ 50 µA static current is the wrong cell for continuous-time 2 MHz comparators that must fit ≈ 10 µA each (PWM, PFM, OCP) |

Nothing in any sibling repo is modified by this issue; adoption is **by
reference and gated on the common delta**.

## 9. Residual register (what this record leaves open, by name)

Each item identifies evidence still needed for the proposed rows. Use the
grading conditions, fixtures and corners specified for each row and tier.
Tie each result to the source revision, DUT netlist hash and fixture used.

1. <a name="residual-1"></a>**The reference has no ratified home at 1.8 V.** The sibling bandgap is a
   3.3 V design and its 1.8 V variant is an unopened stretch row; this block
   cannot make 3.3 V at VIN = 3.0 V. Closes with: a decision record that
   either builds the 1.8 V reference in this repo or opens the sibling's
   stretch row there — including its supply, its 0.6 V tap, and its share of
   `IQ` and `AREA`.
2. <a name="residual-2"></a>**The VDRV clamp** (≤ 5.0 V at every VIN, §3.1) is undemonstrated: sky130
   ships no Zener device in `sky130_fd_pr`. Closes with: a clamp or divider
   design record with its own PVT spread, and its effect on `RON` at VIN 3.0 V.
3. <a name="residual-3"></a>**`EFF` and `AREA` closure** need switch sizing with real fingers, the gate
   charge of those fingers, the VDRV clamp, and the extracted power path
   (§4.1). Report HS and LS `RON` with the extracted metal contribution.
   Close `EFF` with input and load energy measured over the same settled
   cycles or complete bursts in the mode the converter actually uses. If
   the budget of §4.3 is insufficient, propose any change to `EFF` in a new
   record with the supporting evidence.
4. <a name="residual-4"></a>**`EFF-LOAD` has no floor.** Needs the sizing above and verification of
   hot/slow switch resistance. In the pinned screening at 3.3 V gate drive,
   `R_on` rises 1.32× for the PMOS and 1.40× for the NMOS from `tt` / 27 °C
   to `ss` / 125 °C. Comparing the §4.1 sizing points (`ss` / 125 °C at
   3.0 V versus `tt` / 27 °C at 3.3 V) gives 1.43× and 1.50×, respectively.
   Record the extracted efficiency at each load and corner named in
   `EFF-LOAD`. For market comparison, also report package-pin to load
   efficiency at 100 mA and rated load using a named inductor with
   characterized core and AC winding losses. Publish those results
   alongside the fixture grades and use the worst full-load result to
   propose a minimum in a subsequent decision record.
5. <a name="residual-5"></a>**`FSW` ±15 % rests on allocations** (§5.3); no sky130 oscillator evidence
   exists in the sibling set. Closes with: an oscillator characterization
   over C-rc and the §0.5 Monte Carlo, and the `TRIM-F` interface it needs.
   A continuous-load claim also needs a bound between the graded loads.
6. <a name="residual-6"></a>**125 °C EM qualification and li1/licon limits.** The applicability of the
   listed LEF values at 125 °C needs a source or qualified derating curve.
   The tool reports neither li1 nor licon limits at
   the pin (§5.4). Closes with: the foundry documentation's figures, pinned
   by a record, before the power-stage layout is signed off. Until then the
   EM leg of `SIGNOFF` is unmet by construction.
7. <a name="residual-7"></a>**`VABS`'s 6.5 V switch-node peak** needs the pad-to-switch inductance and
   the dead-time and edge-rate choices before it can be called achievable.
   Record the voltage from the die-side SW pad to the die-side power GND
   pad and the signed device-terminal traces with the implemented drivers,
   the extracted path and the specified fixture (spec §0.6). Include the
   body nodes and the spec §0.4 numerical interval for each signed SW, VGS,
   VDS and VBS extremum. Qualify reverse-channel and junction
   characteristics for the signed excursions of spec §0.6, including
   normal LS freewheel.
8. <a name="residual-8"></a>**`DT`'s 3–20 ns window** sits on gate nodes charged by 40 mA drivers that
   are not designed, with delays that spread over C-full and mismatch.
   Record the commutation intervals, overlap and direct shoot-through charge
   on the implemented stage under each tier's `DT` grading conditions.
9. <a name="residual-9"></a>**`IQ` in PFM** depends on a PFM controller that does not exist: the burst
   energy and the oscillator duty are allocations (§5.2).
10. <a name="residual-10"></a>**`VDDC` regulation and stability.** Verify the internal rail and its
    stability with the 1 µF external capacitor over the controller's load
    and input ranges, including VIN 5.5 V (outside the sibling's ratified
    input).
11. <a name="residual-11"></a>**The package model** (spec §0.3) is an assumption; it moves the §4.3
    loss by ≈ 1.3 mW at 100 mA and ≈ 6.5 mW at 250 mA (target, 2 wires per
    net, typical R, 3.3 V → 1.8 V; it scales with I_rms²). Close `PKG` with
    a selected package and a sourced or characterized parasitic model for
    each tier's wire count, including mutual inductance and pad capacitance.
    Until then spec §0.3 uses zero coupling for both wire counts and
    models each die pad's capacitance as a shunt to the board-side GND pin.
12. <a name="residual-12"></a>**The external fixture's DCR, ESR, ESL** are a chosen envelope for the
    part class, not one part's data-sheet columns. §4.5 names reference
    parts and lists what is still unverified for them (bias curves and
    capacitor derating). Qualify the selected parts against spec §0.2 and
    implement the winding and pad shunts of spec §0.2 and §0.3, along with
    the tier-specific bond-wire counts, in the runnable benches. The
    [shared smoke fixture](../../sim/common/lc_parasitics.spice) omits
    those shunts.
13. <a name="residual-13"></a>**Stretch tier not opened**: the 500 mA / 4 MHz stage may not drive the
    layout until the target closes (`CLAUDE.md`).
14. <a name="residual-14"></a>**Fault protection and system thermal design.** Verify the HS trip,
    ≤ 50 ns cutoff and LS retry interlock on the extracted stage. The
    maximum target short-circuit inductor current is 2.0 A on any pulse
    (3.0 A stretch). Identify each peak by startup case or named onset in
    spec §0.4 and record the bias curve used. Replay the ramps and shorts with
    the selected inductor's qualified bias curve (§4.5). Keep the
    arbitrary-onset peak, delay and thermal exposure open until the
    intervals between tested onsets are bounded (§4.2, §7).
    Target lacks on-die thermal shutdown. The integrator
    must limit dissipation or fuse the input. Before ratifying the product
    target, identify the protective device and qualify it through a sustained
    short on the intended board and package. Use the worst sustained fault
    dissipation and the package/system thermal response from the highest
    operating junction temperature to determine how quickly protection
    must act. Verify that it clears the fault before the junction limit, or
    that the limited dissipation keeps the junction within its limit
    indefinitely. Record the qualified fault duration at VIN 5.5 V and
    the protective device's worst-case clearing time, or the equilibrium
    junction temperature for continuous current limiting. The 1 ms bench
    alone leaves this protection unqualified.
    For stretch `TSD`, qualify the sensor model over the full specified
    junction-temperature sweep and record the up/down trip and release
    traces.
15. <a name="residual-15"></a>**Joint duty and dead-time feasibility.** Close with RC-extracted
    switching traces for each tier at VIN 3.0 V, the upper `VACC` edge of
    the 2.5 V setpoint and rated load. Use the 64 output-part and package
    combinations in spec §0.5 for each high-duty point and die/control pair.
    Use the deterministic C-full and C-rc corners in its `DT` row
    (C-rc at VIN 3.0 V with its frozen trim codes), the 21 C-skew
    points of spec §0.1 (7 sections × 3 temperatures, each with its frozen
    C-skew trim code) and all fifteen high-duty mismatch cells of spec §0.5
    per tier (nine `tt`/`ss`/`ff` cells and six `sf_mm`/`fs_mm` skew cells).
    Record the `sf_lh` disposition here: a justified bound from the run data,
    a qualified substitute, or an explicit open `DT` grade under spec §0.7.
    Closing this item without all 21 points and 15 cells, or without that
    disposition, leaves it open. The 21 deterministic points and the 15 cells
    also leave local mismatch at skewed oscillator R/C unbounded. Document
    a bound on the remaining low-side interval under that combination before
    closing high-duty timing in either tier (spec §0.5). For the nine
    `tt_mm`/`ss_mm`/`ff_mm` cells, replay the matching 3.3 V cell.
    For the six skew cells, use each section's 3.3 V, 27 °C calibration
    as the source of the frozen die draws and codes at all three replay
    temperatures. Apply the static reference offset and verify both
    output-window means under timestep refinement per spec §0.5,
    then measure frequency, high-side duty, both dead times and the minimum
    low-side on-time. A converged cycle without a low-side on interval
    fails `DT` for that point or die. Log the failure before adjusting
    commutation within the existing `DT` limits. Apply the zero-overlap
    and shoot-through charge limits on the same runs. If off-time still falls short, propose a lower high-duty
    `FSW` ceiling in a new decision record, preserving the `DT`, `VACC`
    and `VOUT` bounds.
    Set the ceiling from the measured time budget, allowing margin for
    positive low-side on-time across corners, and regrade the
    frequency-dependent rows with the proposed ceiling.
16. <a name="residual-16"></a>**Closed-loop converter and operating range.** Commit the closed-loop
    DUT and runnable row benches using the specified fixtures. Record PVT
    results tied to the DUT netlist hash. Show regulation through the
    `VIN`, `VOUT` and `IOUT` ranges in both tiers, including line, load and
    temperature accuracy in the specified modes. Report the tested loads
    and their `VACC` grades in each tier. Keep the full-range grade open
    until evidence bounds the settled output error between tested loads
    (spec §0.5). For each `VACC` grade, retain the bound on remaining drift
    of the output, tap and raw reference means alongside their timestep
    errors (spec §§0.4–0.5). Apply item 15 at high duty.
17. <a name="residual-17"></a>**Operating modes, ripple and loop response.** Record the mode
    transition and inductor valley current across the load sweeps. Check
    period-one PWM at required points. For alternating peaks, on-times or
    turn-on spacing against the oscillator,
    record their evolution in later windows and the bounds on the limiting
    parity values, including differences inside the 1 % uniformity
    tolerance (spec §0.4). A confirmed multi-cycle orbit fails
    `MODE` at that point or die. Leave inconclusive mode traces and
    measurements that require settled PWM ungraded (spec §§0.4, 0.7).
    Check the derived `ILRIP` envelope against switched traces and record
    filtered ripple in each mode on the 17 output-part tuples of spec §0.1.
    Report the worst tuple for each bounded ripple grade. Ripple between
    tested tuples stays open pending a bound that covers it. Record the
    load and line steps and the separate CCM switched-step and averaged-loop
    comparison under the `LOOP` conditions. Limit deterministic loop and
    transient claims to the 145 fixtures in spec §0.2 and, for `TRAN` and
    `TRAN-LINE`, to the §0.4 trigger phases; arbitrary step phase stays open
    until bounded for the whole period. VDDC endpoints with
    non-typical output parts remain outside that coverage.
18. <a name="residual-18"></a>**Bias, startup and shutdown.** Record settled no-load switching
    current and shutdown leakage at the specified line and temperature
    points. At zero input ESR on the direct feed, retain the input LC
    transient and bound its contribution to each feed-current averaging
    window using the pin-voltage history (spec §0.2).
    For `IQ-SD`, retain the refined two-window measurements,
    resolve the current-limit decision at bounded points and apply the
    10 nA (P-T) or 5 nA (P-S) convergence tolerance at report-only points
    (spec §0.4). Verify the soft-start ramp, peak current and overshoot under
    both startup conditions. Retain the internal UVLO decision and board-side
    VIN on each completed leg of the 1 V/ms sweep, including observed
    release and trip intervals from timestep refinement and the separate
    SW pulse observations. Apply the rising minimum to the first release
    and the rising maximum to the sustained release. Grade hysteresis
    independently and propagate the sustained-release and first down-leg
    trip intervals into its width. If the 5.5 V hold expires after 10 ms,
    preserve the rising grade and any independently resolved re-entry
    failure. The falling threshold and width are unavailable.
    With no observed release, retain the 5.5 V ramp endpoint
    and fail the C-full rising threshold if powered lockout is verified
    through 2.8 V under spec §0.4. Leave falling threshold and hysteresis
    ungraded in that case. Keep the 216 C-rc rising reference traces per
    tier and startup fixture for each extraction style (spec §0.4).
    For each power-on run, retain the UVLO release on the
    1 V/µs trace used to time the rise to 90 % of setpoint (spec §0.4).
19. <a name="residual-19"></a>**Physical verification.** Record the floorplan and final macro
    dimensions, check `AREA` and `AREA-EFF` from the GDS, and record DRC and
    LVS results. Run EM against the qualified limits in item 6 and regrade
    the rows on the RC-extracted netlist. Qualify and record the temperature
    dependence of extracted wire, contact and via paths under spec §0.1.
    Preserve extracted transistor diffusion geometry under the appendix's
    grading rule.
20. <a name="residual-20"></a>**Statistical execution.** Run spec §0.5 for `VACC`, `FSW`, `TRIM-F`,
    `OCP`, `DT` and `LOOP`. Record seeds, enabled and same-seed disabled
    controls, sample counts, variation witnesses and per-cell statistics.
    Each mean ± 3s verdict covers only the sampled cohort. Numerical
    refinement reuses those dies. Record any interval certificate that
    proves a cohort failure with unresolved measurements. A population
    endpoint requires a separate bound on sampling uncertainty. Verify
    the parameter families each metric depends on, including oscillator
    timing resistance and capacitance for `FSW` and `TRIM-F`.
    Verify draw retention across supply and temperature and preserve each
    die's calibration code for the rows with trim.
    For `VACC`, `FSW`, `TRIM-F` and `OCP`, qualify the joint model and
    grade each metric on the joint dies per spec §0.5. The pinned library's
    separate ensembles cannot resolve process-dependent mismatch or changes
    in trim code. Keep each combined grade open until joint evidence is
    available. Report the disposition of every required point and attempted
    die, the demonstrated-pass fraction and the conditional yield with
    their respective denominators per spec §0.7. For `DT`, determine
    applicability per die and direction. Require a directional mean ± 3σ
    when the full cohort is applicable. In a mixed cohort, retain each
    applicable die's individual grade and distinguish missing waveforms
    from valid traces without a transfer in that direction. Report the
    independent restart overlap and charge grades.

## 10. Acceptance cross-check

| Issue #1 acceptance item | Where |
|---|---|
| `spec/target-spec.md` defines every committed parameter row, test condition, external component/load model, and PVT + statistical corner matrix, including `AREA` and `AREA-EFF` | spec §1–§2 (32 rows each, columns *Grading condition*, *Corner set*, *External parts*), §0.1 corner sets, §0.2 external parts and load model, §0.5 statistical matrix; rows `AREA`, `AREA-EFF` |
| `DR-0001` records the public datasheet/literature comparison, topology selection, PDK device/metal choices, sibling adopt-or-keep decisions, with `Status: RATIFIED` | §7, §3 and §6, §3.1 and §5.4, §8. The status line scopes ratification to the verification plan |
| README table matches the spec row-for-row and drops its `DRAFT` marker upon ratification | `README.md` has the same 32 IDs in order and publishes each row's ratification status |
| Public-repo hygiene: zero private references | every citation is to this organisation's public repos, SkyWater's public documentation, TI's public datasheets or a published textbook; no host, path, credential or private repo is named |

## Appendix: device screening

**These are screening numbers, not evidence.** They exist so §3 and §4 cite
something checkable instead of asserting device behaviour from memory. They
are not a `sim/` record. The on-resistance tables cover three of five process
corners. No spec row is set from these probes.

- PDK: `sky130A`, open_pdks `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`.
  Simulator: ngspice 47.
- **Screening model library and geometry.** The probes load
  `libs.tech/combined/sky130.lib.spice` with instance parameters `W`, `L`
  and `nf` only. To reproduce this single-device screen and its sizing
  estimate, omit `ad`/`as`/`pd`/`ps`/`nrd`/`nrs` so the model defaults
  apply (see the sensitivity control below).
- **Post-layout grading.** Use the pinned combined library selected by
  `sim/pdk.json`. Preserve the extracted source and drain areas (`as`, `ad`)
  and perimeters (`ps`, `pd`) and any source and drain squares supplied by
  the qualified extraction flow. Keep those parameters with the extracted
  network across temperature sweeps and Monte Carlo replays. Record the
  graded netlist and extraction style.
- Method: DC transfer characteristic, single device, W = 10 µm, `nf` = 1,
  L = 0.50 µm (the `lmin` bin floor of both devices), bulk tied to source,
  \|VDS\| = 50 mV (deep triode), R_on = \|VDS\| / \|I_D\|, reported as
  R_on·W in Ω·µm at each gate voltage. One single-corner run per device and
  corner (`tt`, `ss`, `ff`), the three temperatures inside each run. The same
  method as sky130-ldo DR-003's appendix.
- Known optimism: a 10 µm-wide, single-finger device is not how 30 mm of
  switch is drawn (narrow-width effects, contact resistance, metal IR drop,
  self-heating), and the gate is an ideal source.

`sky130_fd_pr__nfet_g5v0d10v5`, R_on·W [Ω·µm]:

| Corner | T | 2.5 V | 3.0 V | 3.5 V | 4.0 V | 4.5 V | 5.0 V |
|---|---|---|---|---|---|---|---|
| `tt` | −40 °C | 2 125 | 1 842 | 1 675 | 1 567 | 1 493 | 1 441 |
| `tt` | 27 °C | 2 686 | 2 305 | 2 076 | 1 925 | 1 820 | 1 745 |
| `tt` | 125 °C | 3 631 | 3 104 | 2 774 | 2 550 | 2 390 | 2 270 |
| `ss` | −40 °C | 2 237 | 1 919 | 1 734 | 1 615 | 1 534 | 1 476 |
| `ss` | 27 °C | 2 836 | 2 412 | 2 159 | 1 993 | 1 878 | 1 795 |
| `ss` | 125 °C | 3 839 | 3 256 | 2 894 | 2 650 | 2 476 | 2 347 |
| `ff` | −40 °C | 2 021 | 1 768 | 1 618 | 1 520 | 1 453 | 1 406 |
| `ff` | 27 °C | 2 545 | 2 205 | 1 997 | 1 860 | 1 764 | 1 696 |
| `ff` | 125 °C | 3 437 | 2 960 | 2 660 | 2 454 | 2 306 | 2 196 |

`sky130_fd_pr__pfet_g5v0d10v5`, R_on·W [Ω·µm] (source at 5.5 V):

| Corner | T | 2.5 V | 3.0 V | 3.5 V | 4.0 V | 4.5 V | 5.0 V |
|---|---|---|---|---|---|---|---|
| `tt` | −40 °C | 7 505 | 6 125 | 5 332 | 4 821 | 4 466 | 4 207 |
| `tt` | 27 °C | 9 112 | 7 509 | 6 548 | 5 911 | 5 459 | 5 123 |
| `tt` | 125 °C | 11 197 | 9 368 | 8 212 | 7 414 | 6 829 | 6 382 |
| `ss` | −40 °C | 8 015 | 6 469 | 5 593 | 5 034 | 4 647 | 4 366 |
| `ss` | 27 °C | 9 728 | 7 938 | 6 878 | 6 180 | 5 686 | 5 320 |
| `ss` | 125 °C | 11 934 | 9 899 | 8 624 | 7 748 | 7 108 | 6 618 |

Interpolated to 3.3 V at `tt` / 27 °C: PMOS 6.93 kΩ·µm, NMOS 2.17 kΩ·µm.
Cross-check against sky130-ldo DR-003 (PDK `c6d73a35`, VSG = 3.30 V,
L = 0.50 µm): 6.93 kΩ·µm at `tt` / 27 °C (DR-003: 6.88, +0.7 %) and
9.13 kΩ·µm at `ss` / 125 °C (DR-003: 9.07, +0.7 %).

**Sensitivity control (earlier revisions of this record used the first
row).** Same devices, `tt` / 27 °C, interpolated to 3.3 V, R_on·W in kΩ·µm:

| Library | Diffusion parameters | PMOS | NMOS |
|---|---|---|---|
| `libs.tech/ngspice` (superseded) | `ad=as=10.5 pd=ps=11.0 nrd=nrs=1` | 6.53 | 2.06 |
| `libs.tech/combined` | same, `nrd=nrs=1` | 36.97 | 11.06 |
| `libs.tech/combined` (**pinned**) | none (library defaults) | **6.93** | **2.17** |

With `nrd=nrs=1` the combined library adds a series resistance that
dominates the channel, so those parameters are wrong for this screen there.
The `ngspice`-library row is the superseded earlier appendix, kept as the
record of why this one differs. At 30 mm / 10 mm the combined `nrd=nrs=1` row
would give about 15 mW of switch conduction loss against the ≈ 2.9 mW
budgeted in §4.3 with the screening geometry.

Deck (NMOS shown; the PMOS deck moves the source to 5.5 V, the drain to
5.45 V, and sweeps the gate from 0.5 V to 3.0 V so that VSG runs 5.0 → 2.5 V;
the `.lib` line selects the corner):

```spice
.lib <PDK_ROOT>/sky130A/libs.tech/combined/sky130.lib.spice tt
.temp 27
Vds d 0 50m
Vg g 0 2.5
X1 d g 0 0 sky130_fd_pr__nfet_g5v0d10v5 W=10 L=0.5 nf=1
.dc Vg 2.5 5.0 0.5
.control
foreach t -40 27 125
  option temp=$t
  run
  echo "TEMP=$t"
  print i(Vds) v(g)
end
.endc
.end
```

### Power-FET skew probe

To identify the MOS skew used in spec §0.1, run a DC operating point using
the same single-finger devices, geometry and library defaults as above.
At 27 °C, set the NMOS source and bulk to 0 V, gate to 3.0 V and drain to
0.05 V. Set the PMOS source and bulk to 5.5 V, gate to 2.5 V and drain to
5.45 V. Select each section of the pinned combined library in turn and
read the magnitude of the current through each drain voltage source.

| Section | NMOS drain current (µA) | PMOS drain current (µA) |
|---|---:|---:|
| `sf` | 226.46 | 63.27 |
| `tt` | 216.88 | 66.59 |
| `fs` | 207.13 | 69.92 |

At these biases, `sf` gives higher NMOS current and lower PMOS current
than `tt`, identifying the fast-N/slow-P skew for these power devices.
