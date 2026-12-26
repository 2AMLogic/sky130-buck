# Target specification — sky130-buck

- **Status: RATIFIED** for the verification plan on merge of the pull request
  that carries [DR-0001](decision-records/DR-0001-target-spec.md) (issue #1).
  The scope covers §0.1–§0.7, including the fixtures, grading methods and
  disposition of required points and dies, and the `PVT` and `MC` matrices
  in both tiers.
  The grading methods and fixture definitions specify how future results
  will be evaluated. The converter design targets remain proposed in both
  tiers pending the evidence linked in each row.
- **Date**: 2026-12-15
- **Wording**: [DR-0002](decision-records/DR-0002-grading-wording.md)
  restates the §0.4 load-step confirmation and the §0.5 `VACC`
  continuous-range rule. It changes no number, limit or grading outcome.
- **PDK pin used for every PDK fact here**: `sky130A`, open_pdks
  `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`; PDK facts were read with
  `klt 0.10.6.dev29+gbc7d44747585` (`klt pdk corners|em-limits|stackup`) and
  ngspice 47, and the SkyWater device documentation (cited in the decision
  record).
- **Changing a number** here needs a new decision record. Agents do not relax a
  row to make a result pass (`CLAUDE.md`).

The README's DRAFT table was the starting point. Every value that differs from
it, and every row it did not have, is explained in the decision record (§2
"Departures from the README draft").

## How to read this document

**Two tiers, each fully specified.** Target and stretch are separate tables
with every row filled in. A row that is identical across tiers says so by
repeating the value, never by "same as target". The stretch tier is one
operating point (500 mA, 4 MHz, external parts P-S); it is not opened until the
target tier closes.

**Cell conventions.**

| Cell | Meaning |
|---|---|
| a number | a bound or a defined value |
| `n/b` | deliberately **no bound** on that side |
| `exp: x` | a first-order analytic expectation from the arithmetic in the decision record. It is **not** a result, not graded, and not evidence |
| `rep` | reported at every grading point, no pass/fail bound ratified yet (the decision record's residual register names what sets it) |

**Directions.** For a "max-type" row the max cell is the bound; for a
"min-type" row the min cell is the bound; for a range row both are.

**Row status.** Ratified rows define the verification matrices. Proposed
rows are design targets or reporting requirements. The linked numbers identify
the evidence to collect in the DR-0001 residual register. A simulated number
is never called measured (`CLAUDE.md`).

## 0. Grading conventions used by every row

### 0.1 Corner sets

Process corners are the `.lib` sections of the pinned
`sky130A/libs.tech/combined/sky130.lib.spice`, selected by
[the simulation harness](../sim/pdk.json). `klt pdk corners --pdk sky130A`
reports `tt` as the only complete bundle among the single-family names
(the combined `<mos>_<rc>` and `*_mm` sections also report complete);
`ss`, `ff`, `sf`, `fs` skew the MOS family and leave resistor/capacitor
typical; `ll`, `hh`, `hl`, `lh` skew resistor/capacitor and leave MOS typical;
the combined sections `<mos>_<rc>` (e.g. `ss_hh`) skew both.

| Set | Process | Temperature | Input supply | Points |
|---|---|---|---|---|
| **C-full** (default) | `tt`, `ss`, `ff`, `sf`, `fs` | −40, 27, 125 °C | VIN 3.0, 3.3, 5.0, 5.5 V | 5 × 3 × 4 = **60** |
| **C-rc** | 12 sections from the table below | −40, 27, 125 °C | VIN 3.0, 5.5 V | 12 × 3 × 2 = **72** |
| **C-typ** | `tt` | 27 °C | VIN named in the row | 1 |
| **C-skew** | `sf_ll`, `sf_hh`, `sf_hl`, `fs_ll`, `fs_hh`, `fs_hl`, `fs_lh` (high-duty `DT` only) | −40, 27, 125 °C | VIN 3.0 V | 7 × 3 × 1 = **21** |
| **C-ex** | the extremes of C-full that bind the row, named per row | | | stated in row |

Use these exact `.lib` section names for C-rc in both tiers.

**High-duty skew sections (C-skew).** C-rc leaves out the mixed-MOS sections
`sf_<rc>` and `fs_<rc>` (opposite PMOS/NMOS skew combined with each R/C
skew) that the pinned library provides. At high duty the oscillator R/C sets
the period while opposite PMOS/NMOS skews change the two commutation delays,
which can consume the remaining low-side on-time. The joint high-duty `DT`
check (VIN 3.0 V, both tiers) therefore also runs the following **7
sections, listed explicitly from the pinned combined deck**: `sf_ll`, `sf_hh`,
`sf_hl`, `fs_ll`, `fs_hh`, `fs_hl` and `fs_lh`, at −40, 27 and 125 °C
(7 × 3 = **21 points** per tier), each with its own frozen §0.5 trim code
produced by the C-skew calibration in §0.5. The combined deck documents
`sf_lh` in its header comment but defines no `.lib sf_lh` block, so that
combination is **not runnable**: the high-duty `DT` grade stays open under
§0.7 for the **fast-N/slow-P**, low-R/high-C combination unless a decision
record shows from the run data that the C-rc, C-full and C-skew points bound
it or accepts a qualified substitute. The
[power-FET skew probe in DR-0001](decision-records/DR-0001-target-spec.md#power-fet-skew-probe)
identifies `sf` as fast-N/slow-P for these devices. List all 21 points and the `sf_lh`
disposition with the result. `klt pdk corners --pdk sky130A` reads the golden
`libs.tech/ngspice` deck, which does define `sf_lh`; use it only as a
cross-check, not as the membership authority.

| MOS corner | R/C `ll` | R/C `hh` | R/C `hl` | R/C `lh` |
|---|---|---|---|---|
| `tt` | `ll` | `hh` | `hl` | `lh` |
| `ss` | `ss_ll` | `ss_hh` | `ss_hl` | `ss_lh` |
| `ff` | `ff_ll` | `ff_hh` | `ff_hl` | `ff_lh` |

C-full is the PDK-corner × supply × −40…125 °C set that `CLAUDE.md` and the
issue ask for. The supply points are the two ends of the input range and the
two nominal rails. C-rc adds device-library resistor and capacitor variation
for rows such as oscillator frequency, soft-start ramp and loop compensation.
A literal routing resistor in an extracted netlist keeps its assigned value
when the simulator changes the device-library section.

**Post-layout interconnect corners.** For each electrical row graded or
reported on the extracted circuit, cross its named device, VIN, temperature,
load and fixture conditions with five extractions of the same layout.
Use the following Magic styles from `sky130A/libs.tech/magic/sky130A.tech`
at the open_pdks pin above. This applies to both tiers, including the
C-typ efficiency point, the high-duty `DT` cells and the `SIGNOFF` reruns.

| Routing R and parasitic C | Extraction style | met1 (Ω/square) | mcon (Ω/cut) |
|---|---|---:|---:|
| nominal | `ngspice()` | 0.125 | 9.3 |
| low R, low C | `ngspice(lrlc)` | 0.105 | 1.6 |
| low R, high C | `ngspice(lrhc)` | 0.105 | 1.6 |
| high R, low C | `ngspice(hrlc)` | 0.145 | 23 |
| high R, high C | `ngspice(hrhc)` | 0.145 | 23 |

Retain the distributed wire, contact and via resistances in the simulation
netlist. Use the value from each extraction style as the **27 °C reference**.
For each represented wire layer, contact class and via class, use a qualified
resistance-versus-temperature model applicable to that class, extraction
corner and grading temperature range. Multiply each extracted resistance
by its model's R(T)/R(27 °C), or use an equivalent temperature-aware element
anchored to the same extracted value. Apply the temperature dependence
once. A device-library corner change or simulator temperature setting alone
does not scale a literal extracted resistor.

Before grading, check DC resistance on representative extracted paths
that isolate each used layer or cut class. At 27 °C, compare against the
path geometry and the style's sheet and cut values. At the ends of the
row's temperature range, compare against the qualified temperature
dependence. Record the tolerance and its basis, the path and resistance
at each test temperature, and the model and its source. Include the
layout hash, extraction style, graded netlist hash and device section
with each result. A missing resistive network or unqualified temperature
behavior leaves the affected routing-dependent grade open (§0.7).
Package and board components retain their own §0.2–§0.3 values.

Crossing all five styles with C-full gives 300 post-layout points.
Crossing them with C-rc gives 360, before load and fixture combinations.
Treat each extraction as a distinct physical case. Perform the §0.5 trim
calibrations once per section or sampled die **within each style**, then
use the frozen codes for that case. Replay the same MC draw list for each
style and grade each sampled cohort separately.

Grade each **C-full** row at its worst combination of §0.2 external-part
tolerances unless the row specifies a finite fixture set. For a finite set,
identify the fixture giving each worst result. Extending that grade to
untested combinations requires a bound covering them.

The **17 base output-part tuples** are the Cartesian product of the low
and high values of (L, effective output C, inductor DCR, output ESR) in §0.2,
plus the all-typical tuple. Hold input C/ESR at 4.7 µF / 3 mΩ, VDDC C/ESR
at 1.0 µF / 10 mΩ and the §0.3 package at 0.10 Ω / 2.0 nH per wire in
all 17. Use the tier's P-T or P-S values and retain its specified parasitics.

- For `VRIP` and `VRIP-PFM`, run all 17 tuples at each C-full point and
  setpoint, for each applicable extraction. Measure the mode boundary
  separately on each tuple and run the row's fixed and boundary-derived
  loads on that same tuple. At 1.8 V the grade covers these tuples only.
  Report the other setpoints on the same fixtures. Intermediate L or C
  can change the pulse count in a PFM burst, so endpoint runs alone leave
  the ripple there open.
- For `VACC` and `SS`, add the 16 VDDC-endpoint runs of §0.2 to the 17
  base tuples (33 fixtures per tier, corner, setpoint and load).
- Deterministic `LOOP`, `TRAN` and `TRAN-LINE` cover the 145 fixtures in
  §0.2. For these three rows, `VACC` and `SS`, combinations of a VDDC
  endpoint with non-typical output parts remain ungraded until bounded.

### 0.2 External parts (the parts every efficiency, ripple, transient and stability number assumes)

Two sets, one per tier. The inductor is modelled as L in series with DCR and a
parallel winding capacitance; the capacitor as C in series with ESR and ESL.

| Set | Used by | Inductor L (tolerance) | DCR min / typ / max | Isat (L −30 %) | Output capacitor C nominal / **effective at each VOUT setpoint, −40…125 °C** | ESR min / typ / max | ESL |
|---|---|---|---|---|---|---|---|
| **P-T** | target | 2.2 µH (±20 %) | 0 / 100 / 180 mΩ | ≥ 2.0 A | 10 µF / **≥ 5 µF** (typ 8 µF, max 12 µF) | 0 / 3 / 10 mΩ | 1 nH |
| **P-S** | stretch | 1.0 µH (±20 %) | 0 / 60 / 100 mΩ | ≥ 3.0 A | 10 µF / **≥ 5 µF** (typ 8 µF, max 12 µF) | 0 / 3 / 10 mΩ | 1 nH |

- **Damping endpoints.** Zero DCR and ESR are ideal low-loss fixture limits.
  Short only the zero-valued series resistor in the model and keep L, ESL,
  winding capacitance and the specified package parasitics. For the
  deterministic `LOOP`, `TRAN` and `TRAN-LINE` grades, test all combinations
  of minimum and maximum inductor L, output C, inductor DCR and output ESR.
  For these three grades, also vary input ESR independently over 0 and
  10 mΩ. Cross these 32 external-part combinations with the four package
  endpoints in §0.3 at each operating point. Run the all-typical fixture
  once as well (32 × 4 + 1 = 129 fixtures per tier and operating point,
  repeated for each post-layout extraction style).
  Use identical fixtures in the switched and averaged models. Report the
  external and package values giving each worst result. Use the all-typical
  fixture for the separate mismatch `LOOP` distributions in §0.5.
- **ESL convention (ripple rows).** For ideal triangular CCM current, the
  ESL voltage is a square wave with peak-to-peak value ESL × VIN(max) / L(min).
  With L at its −20 % tolerance this gives 1 nH × 5.5 V / 1.76 µH =
  **3.13 mV** (P-T) and 1 nH × 5.5 V / 0.8 µH = **6.88 mV** (P-S).
  Adding it to the ideal ΔIL/(8fC) and ΔIL × ESR terms bounds the sum of
  those three ideal components. The 3 pF winding branch also drives
  current through the output ESL at switching edges, and the 20 MHz
  filter only attenuates that contribution. Grade ripple from the
  filtered capacitor-terminal waveform of the full fixture (§0.4).
- **Current-dependent inductor (`OCP`).** Use the same bias law from
  rated-load settling through the current-limit ramp and hold, and
  throughout each short and recovery. Set L₀ to the fixture's rated-load
  inductance. Include minimum L₀ at every deterministic setpoint. For
  §0.5 ramps use nominal L₀ on each sampled die and its paired control.
  At every temperature, for signed series-inductor current I from SW to
  VOUT, use the following incremental inductance L_inc(I) = dλ/dI.

  | Tier | L₀ at minimum tolerance | End of constant-L₀ region (Iₖ) | Start of fault floor (Iₘ) | L_inc,min |
  |---|---:|---:|---:|---:|
  | P-T | 1.76 µH | 0.50 A | 2.0 A | 1.232 µH |
  | P-S | 0.80 µH | 0.80 A | 3.0 A | 0.560 µH |

  Use L₀ for |I| ≤ Iₖ, interpolate L_inc linearly in |I| between Iₖ and Iₘ,
  and hold L_inc at the floor for |I| ≥ Iₘ. The floor scales with each
  run's own L₀: L_inc,floor = 0.70 × L₀ of that run. At minimum tolerance
  this is the tabulated L_inc,min (1.232 µH P-T, 0.560 µH P-S); a
  nominal-L₀ run uses 1.54 µH (P-T, 2.2 µH) or 0.70 µH (P-S, 1.0 µH). Every
  run therefore loses 30 % of its inductance at Iₘ (2.0 A P-T, 3.0 A P-S),
  as the fixture Isat column requires. The tabulated L_inc,min remains the
  absolute worst-case floor for the di/dt bounds in DR §4.2. The knees clear the ideal
  rated-load peaks even at VIN = 5.5 V, minimum rated-load L and minimum
  frequency (DR §4.2). Implement the inductive voltage as dλ/dt, with
  λ(I) = ∫₀ᴵ L_inc(u) du and λ(0) = 0. Keep DCR and winding capacitance
  as specified for the fixture. Before a rated-load trigger, check that
  the settled series current stays in the constant-L₀ region.
  Record the observed current range and treat a run outside that region
  as an unresolved rated-load fixture under §0.7.

  The absolute worst-case floor is 0.70 × 0.80 × nominal L. Qualify a selected physical part
  against its own incremental-inductance curve with tolerance, temperature
  and DC bias included. Check the rated-load band over the measured
  rated-load cycle and the fault floor through the full allowed fault
  current. Re-run the current-limit ramps and short tests with the
  qualified bias curve for a selected-part result.
- Connect the external feedback divider across the output-capacitor terminals
  in both fixtures. Use 600 kΩ from FB to the capacitor's board-side GND
  return. From the positive terminal (VOUT) to FB use 400 kΩ, 1.20 MΩ or
  1.90 MΩ at 1.0, 1.8 or 2.5 V, respectively. At 0.600 V across the
  lower resistor the divider draws 1 µA. Include it in no-load input energy.
  Use the absolute resistor values defined in §0.5 to grade the external
  contribution to `VACC`. Apply the physical-divider checks in §0.5
  before extending a fixture grade to a selected divider.
- Use the 5–12 µF effective output-capacitance envelope at 1.0, 1.8 and
  2.5 V in both fixture models, including the DC bias allowed by `VACC` and
  the temperature range. Qualify the selected part against **both ends** of
  that envelope (a part above 12 µF fails the loop-grading maximum as a part
  below 5 µF fails the minimum) at each setpoint, over the `VACC` output
  excursions and −40…125 °C, before using it to grade the design.
- Inductor operating bands (L at operating bias and temperature, tolerance
  included): **P-T 1.76–2.64 µH, P-S 0.80–1.20 µH** for rated-load tests. The
  selected part must also meet the separate fault floor above. For example,
  1.50 µH under target bias clears the 1.232 µH fault floor and falls below
  the 1.76 µH rated-load minimum.
- Connect the 3 pF winding capacitance across the board-side SW pin
  and VOUT at the output capacitor, in parallel with the series L and DCR.
  Use this connection in both sets. The output and input capacitors are
  Class-II ceramics, X7R dielectric (−55…125 °C), 0805, rated ≥ 10 V,
  with ±10 % nameplate capacitance tolerance before derating. The output
  capacitor uses the effective range in the table above.
- **Input fixture (both sets).** Fix the simulated input capacitance at
  **4.7 µF effective** at every VIN and temperature. Apply tolerance,
  DC-bias and temperature derating only when characterizing a physical
  part. For a board comparison, report the selected part's effective
  capacitance over 3.0–5.5 V and −40…125 °C and rerun the affected grades
  at its measured or specified endpoints. Connect the fixture capacitor
  with 1 nH ESL and 0 / 3 / 10 mΩ ESR across the board-side VIN and
  GND package pins. The VIN and GND bond-wire banks connect those pins to
  the respective die pads (§0.3). Measure the input voltage between the
  package pins. Measure input power as that voltage times the current
  delivered by the feed into the board-side VIN pin. In both tiers, tie EN
  directly to this pin for enabled operation unless §0.4 specifies an EN
  stimulus. For `TRAN`, `TRAN-LINE` and the `LOOP` step, keep this connection
  from pre-step settling through the load or line ramp and recovery. EN
  follows the instantaneous pin voltage downstream of the feed resistor,
  even when the upstream source is held fixed. Preserve the same node and
  EN input loading in the averaged `LOOP` model for its operating point,
  AC linearization and step replay. Record the EN connection. Place the
  feed-current probe upstream of the junction of EN, the input capacitor
  and the VIN wires, downstream of the 50 mΩ resistor when present. The single signed feed
  current includes EN leakage and charging current exactly once.
  With either feed, die current flows through the wire resistance
  and its I²R loss is inside the measurement. Input-capacitor ESR loss
  depends on the ripple current in the capacitor branch.
- For `TRAN`, `TRAN-LINE`, `LOOP`, `EFF` and `EFF-LOAD`, drive the VIN pin from an ideal voltage
  source through a **50 mΩ** series resistor with its return at the GND pin.
  This bench resistance gives a 235 ns RC time constant with 4.7 µF at
  zero ESR, so the input network responds on the timescale of the line
  ramp. Use the same feed in the switched and averaged models. At each
  initial load, set the DC source level so the settled mean pin voltage
  equals the specified VIN within 1 mV.
  Hold that source level throughout a load step. For a line step, determine
  the source level for each endpoint at the row's fixed load, then ramp
  the source linearly between those levels at 1 V/µs and hold. Record
  the source and pin waveforms. Start the recovery clock at the source
  ramp onset. For `EFF` and `EFF-LOAD`, use the same feed and measure input energy at
  the board-side pin, downstream of the 50 mΩ resistor, so the input
  capacitor's ripple current and ESR loss are inside the measured energy
  (the resistor's own loss is not; the source level is set as above).
  `EFF` uses the typical 3 mΩ input ESR, and `EFF-LOAD` the 10 mΩ
  endpoint. Every other row drives the board-side VIN pin directly with
  the specified supply. This zero-series-impedance feed applies to every
  `TRIM-F` calibration code and every post-trim `FSW` and `TRIM-F` replay
  in §0.5, including paired controls. The source clamps the pins and
  supplies the DUT's pulsed input current. Initialize the input branch at the starting DC
  pin voltage with zero current and retain its state through every ramp
  and hold. With positive ESR its transient decays during a constant-VIN hold.
- **Direct feed at zero input ESR.** ESR loss is zero, but a ramp can excite
  persistent current in the 1 nH / 4.7 µF branch. Keep this signed current
  in the upstream feed measurement. For any constant-pin-voltage window
  of duration Δt, its contribution to mean feed current is
  C·[v_C(end) − v_C(start)]/Δt, with v_C measured across the ideal capacitor,
  positive at the VIN end. Its long-time mean is zero. Bound the magnitude
  of the finite-window contribution from the lossless solution for the actual
  pin stimulus. For example, if the hold starts with capacitor voltage v₀
  and current i₀, the capacitor voltage oscillates about VIN with amplitude
  A = √[(v₀ − VIN)² + (L/C)·i₀²], giving a phase-independent bound 2CA/Δt.
  A 0–3.3 V ramp at 1 V/µs from rest gives about 16.45 A peak-to-peak
  at 2.32 MHz throughout the hold. Over a 1 ms window, 2CA/Δt is
  1.13 mA. A tighter bound can use the actual window phase. Require the
  §0.4 numerical interval for integrated branch charge to contain the
  analytical charge between those boundaries, accounting for timing
  uncertainty. Include the bounded mean branch current in
  the §0.4 settling error of any grade using mean feed current, including
  `IQ` and `IQ-SD`, alongside the numerical and stored-energy checks that
  apply to that row. Extend the window or leave the result open under
  §0.7 if the contribution prevents a decision.
- **Control-rail capacitor** (both sets): 1 µF X7R 10 V 0603 at the VDDC pin
  (row `DEV`). The fixture is fully specified, so two benches load the VDDC
  regulator with the same impedance:
  - *Effective C* at VDDC = 1.8 V over −40…125 °C: **0.5 µF min, 1.0 µF typ,
    1.1 µF max** (±10 % nameplate, then DC-bias and temperature derating). The
    "typical" capacitor of any grade is the 1.0 µF value.
  - *ESR* 0 / 10 / 20 mΩ (min / typ / max), ESL 1 nH.
  - *Connection*: the capacitor sits between the board-side VDDC pin and the
    board-side GND pin. The VDDC pin reaches its die pad through **one** bond
    wire of the §0.3 per-wire R and L, with the §0.3 pad capacitance to
    GND (0.5 pF, counted once under the §0.3 pad rule). Its return is the GND wire bank of §0.3, so VDDC regulator current
    returns through that bank, not an ideal node. An ideal die-to-pin
    connection is not allowed in a graded run; a bench that uses one states
    it and grades nothing.
  - *Use*: calibration, trim and the §0.5 Monte Carlo populations use the
    typical C (1.0 µF) and typical ESR (10 mΩ). Deterministic `VACC`, `LOOP`,
    `TRAN`, `TRAN-LINE`, `SS` and the VDDC-rail checks of `DEV` **add** the
    four endpoint pairs {0.5, 1.1 µF} × {0, 20 mΩ} as a union, not a
    product: each pair runs with the all-typical external-part fixture at each
    of the four §0.3 package endpoints (4 × 4 = **16 additional runs** per
    tier and operating point, repeated for each post-layout extraction style).
    All other external-part combinations keep typical VDDC. Deterministic
    `LOOP`, `TRAN` and `TRAN-LINE` cover only these 129 + 16 = **145**
    fixtures. A VDDC endpoint combined with non-typical output parts remains
    ungraded. The shared ground return can couple the two responses. `VACC`, `SS` and
    `DEV` do not use the 129-fixture set: `VACC` and `SS` run the 17 base tuples of
    §0.1 plus the same 16 runs, and `DEV` runs its own fixtures plus them. Report the worst result over the whole set. Record C, ESR
    and the VDDC wire R/L with each grade.
- **Excluded from every efficiency number**: inductor core and AC (skin /
  proximity) loss, and capacitor dielectric loss beyond ESR. They are not
  modelled here, so an efficiency figure in this spec is "efficiency excluding
  inductor core loss", and is stated that way wherever it is quoted.
- The load is an ideal current sink with the edge rate named in each row. A
  resistive load is named where a row needs one (soft start).
- These parameters are the fixture. The reference parts are named in decision record
  §4.5 together with what remains unverified for them; a bench that assumes different
  external parts grades a different design point and must say so.

### 0.3 Package model (both tiers)

Assumed, not taken from a package datasheet (none is chosen): each power net
(VIN, SW, GND) reaches the die through **N parallel bond wires** to a pad. One
wire is 25 µm gold, 2 mm long: R = ρL/A = 2.44·10⁻⁸ × 2·10⁻³ / 4.91·10⁻¹⁰ ≈
0.10 Ω, L ≈ 2 nH (≈ 1 nH/mm rule of thumb), pad capacitance 0.5 pF.

| Quantity | min | typ | max |
|---|---|---|---|
| R per wire | 0.075 Ω | 0.10 Ω | 0.125 Ω |
| L per wire | 1.5 nH | 2.0 nH | 2.5 nH |
| Wires per power net | target 2, stretch 4 | | |

Use zero mutual inductance (`M = 0`, coupling coefficient `k = 0`) between
all wires, including wires on different nets, in both fixtures. For equal
parallel wires the equivalent series R and L per power net are the per-wire
values divided by N. At typical values the target uses 0.050 Ω and 1.0 nH,
and stretch uses 0.025 Ω and 0.50 nH. Model pad capacitance as a shunt to the
board-side GND pin in both fixtures. Connect one 0.5 pF capacitor from each of
the die-side VIN, SW and GND pads to that pin. The ground-pad capacitor is in
parallel with the GND wire bank. **Count pad capacitance once, on every pad
(VIN, SW, GND, VDDC and FB).** The pad-model boundary is the die-side pad
node; its return is the board-side GND pin. The return node is part of the model:
the fixture capacitor returns to the **board-side GND pin**, not die GND, and
die GND and board GND are separated by the GND wire bank, so a die-GND-return
capacitor carries current when die GND moves. An extracted capacitor
replaces the fixture shunt only if one terminal is the die-side pad node and
the other is the board-side GND pin. An extracted capacitor from the pad to die
GND (or any other net) does not satisfy the fixture: keep it as extracted, and
still add the 0.5 pF shunt to the board-side GND pin, so both networks are
present; record the endpoint pair of each. Never merge the two returns. Record
per pad the die-side pad node, the return node (board-side GND pin or die
net) and the capacitance of each element, so two benches construct the same
network. With no extracted pad capacitance the 0.5 pF shunt
is the only pad capacitance. A run records, for each of the five pads, which
case applies; a run that cannot tell leaves its `VABS`, `DT` and `LOOP`
grades open (§0.7), because the FB pad network of the next paragraph sets
the phase lag at the crossover and the cases differ in that lag. Use each
pad's recorded board-GND shunt in the §0.4 starting timestep calculation.

**EN pin (the sixth pin, outside the five-pad rule).** EN is a logic input
with no bond-wire bank and no fixture pad shunt: the board-side EN pin and the
die-side EN input are **one ideal node** (zero wire R and L, no 0.5 pF
capacitor). Its only load is the die's own EN input network (the input device
and any extracted capacitance, which stays as extracted and is never replaced
or supplemented by the fixture shunt). When EN is tied to VIN (§0.2) that node
is the board-side VIN pin, so its leakage and charging current flow through
the single feed-current probe of §0.2 and are counted once. For the enable
start, the 50 % crossing of the EN ramp is read at this node, which equals the
ideal ramp source's output because the source has zero series resistance.
Record that the run used this ideal EN connection.

**Feedback pin.** The board-side FB node (the divider tap of §0.2) reaches
the die-side FB pad through **one** wire with the run's per-wire R and L, like
the VDDC wire. Connect one 0.5 pF capacitor from the die-side FB pad to the
board-side GND pin, under the same count-once rule as the power pads above. Use this FB network in every fixture with the §0.2
divider, including the averaged, switched and Monte Carlo `LOOP` grades.

**Package selection.** This fixture assumes the same wire geometry on VIN,
SW and GND. Choose one per-wire R and one per-wire L for a run and apply
that pair to every power wire and to the VDDC and FB wires. Sweep R and L
independently over {0.075, 0.125} Ω × {1.5, 2.5} nH. Keep the tier's
wire count, pad capacitances and zero coupling fixed. Use all four pairs for deterministic
`LOOP`, `TRAN` and `TRAN-LINE` as specified in §0.2. Use all four also
for `VABS`, `DT` (including the high-duty cells) and the `EM` package
tolerance sweep in DR §5.4. For deterministic `VACC`, `SS` and the VDDC
rail checks of `DEV`, use the typical pair (0.10 Ω, 2.0 nH) for each row's
base fixtures. For the 16 additional §0.2 runs, cross each of the four
VDDC capacitor C/ESR endpoint pairs with all four package R/L pairs,
keeping the other external parts typical. Calibration and the remaining
grades use the typical package pair.

Record the pair and wire count with each grade. The four pairs cover the
assumed symmetric package. Qualifying net-to-net differences and coupling
in a selected package remains open under DR §9, item 11. State this
package assumption with every efficiency figure.

### 0.4 How a switching-converter number is graded (run length, step, steady state)

`CLAUDE.md` requires the run length, step and steady-state method next to every
number. They are fixed here once; a result record must restate them.

| Item | Rule |
|---|---|
| Analysis | ngspice `.tran`. ngspice has no periodic steady-state analysis, so steady state is reached by running, not solved for |
| Max time step | **T/200** (2.5 ns at 2 MHz, 2.9 ns at 1.7 MHz, 1.25 ns at 4 MHz); `.tran … uic` off. Refine PWM settling, switching edges, steps and soft start as specified below |
| Start-up run | from `VIN = 0` (power-on) and from VIN applied with EN low (enable), through the soft-start time of the tier, then ≥ 200 further switching cycles |
| Steady-state test (PWM) | Screen two consecutive 20-cycle windows. Their mean VOUT must differ by < 0.1 % and their peak inductor currents by < 1 %. In **each** window, every cycle peak must be within 1 % of the mean cycle peak, and every high-side on-time within 1 % of the mean on-time. Apply the settling-error and PWM trace rules below. Record the window start and measure over the last 20 settled cycles |
| Ripple and efficiency (PWM) | averaged over ≥ 20 settled cycles (efficiency: whole cycles only, ending on a cycle boundary) |
| PFM rows | Use complete burst-start to burst-start intervals, including idle time. For two successive groups of 20 intervals, require < 0.1 % difference in time-mean VOUT and < 1 % difference in peak inductor current. Apply the settling-error and burst alternation rules below. Measure efficiency over ≥ 100 complete intervals, IQ over ≥ 100 spanning ≥ 1 ms, and ripple over ≥ 20. Record interval boundaries and counts |
| Load step | Apply the step at each trigger defined below after settling. Run ≥ 100 switching periods after the step. For `TRAN` and `TRAN-LINE`, center the recovery band on the settled post-step mean VOUT, determined with the PWM or PFM settling windows above. Measure peak deviation from that mean on the **unfiltered** capacitor-terminal VOUT trace. Time recovery from the start of the step to final entry into the inclusive band, that entry being confirmed for ≥ 20 consecutive switching cycles in PWM or ≥ 20 complete burst intervals in PFM. Judge entry on the capacitor-terminal trace after the 20 MHz first-order low-pass (filter definition in §0.4). Count every crossing of the band on that filtered trace, whatever its cause, including filtered switching-edge spikes. Grade a missed deadline independently of peak deviation under the step-response rule below |
| Line step | as the load step, at the loads named in the row |
| Loop gain | **both** of: (a) an AC loop-gain from an **averaged** (state-space / behavioural switch) model, and (b) a switched `.tran` load step. They are cross-checked (row `LOOP`). Neither alone closes the stability row |
| Mode of a test point | Use the settled descending-load search below at each corner, VOUT setpoint and passive fixture. Record both endpoints for the mode-dependent test currents |
| Post-layout | the same rows re-run on the RC-extracted netlist with the extracted power path (pad to switch), the wire and cut temperature rules in §0.1 and the extracted diffusion geometry (DR appendix) |

**Numerical intervals for timestep-derived decisions (both tiers).** Apply
this rule to each limit and to the measurements used to establish its
stimulus, mode, settling or calibration in §§0.4–0.5. Keep the specified
refinement tolerances and trace-agreement checks. Compare unrounded values.

For an observable x, record its values x₀, x₁ and x₂ on the last three
matched resolutions, coarsest to finest. Use [x₂ − u, x₂ + u], with u
at least max(|x₂ − x₁|, |x₁ − x₀|) and large enough to cover the remaining
numerical error in x₂. Document the bound for the measured quantity on
that run. One method uses a reference solution with independently bounded
error, giving an interval [l, h] for the same model, stimulus, events
and window. In that case u must also
cover max(|x₂ − l|, |h − x₂|). Another uses a validated contraction bound
for this observable. If each subsequent absolute timestep increment is at
most q times the previous one, 0 ≤ q < 1, the remaining sum is at most
|x₂ − x₁| q/(1 − q). Establish that the refinement converges to the
specified solution and include any other bounded errors, such as solver
tolerance or event-location error, in the total. A ratio fitted to the
last two changes or three identical readings cannot establish that bound.

For a quantity derived from several measurements, propagate their
supported intervals through the calculation, or bound the derived quantity
directly. Include uncertain integration limits, crossings, thresholds
and reference means where they enter the measurement. Resolve the event
sequence over the window before using a pulse count or a crossing time.
A proved identity can establish an exact interval, for example [0, 0]
for the voltage difference between two pins on the same netlist node.

Pass when the entire interval meets the requirement. Record a violation
when the entire interval violates it. An endpoint on an inclusive limit
is allowed. For a strictly positive requirement, for example, the lower
endpoint must exceed zero to pass and an upper endpoint at or below zero fails.
Refine if the interval admits both outcomes or a bound is missing. If
it remains unresolved, leave the affected check open under §0.7 and
retain independently resolved grades.

**Remaining settling error (both tiers).** The window comparisons screen
for drift. Whenever a grade uses a settled value, also bound the difference
between the exact finite-window measurement and its limiting value for
the same operating point, startup history and observable. For an absolute
settling-error bound b and a timestep interval [l, h], grade the settled
quantity using [l − b, h + b]. Carry the combined interval through
dependent calculations, including reference
means for transient bands and each die's inputs to the §0.5 statistics.
For a report-only settled value, report the combined interval.

For example, continue the run at fixed stimulus and compare consecutive,
equal-count windows aligned to the same cycle or burst phase. Let D bound
the latest absolute change in the measured quantity, including numerical
uncertainty in both windows. If the circuit model establishes that each
subsequent change is at most q times the preceding one, with 0 ≤ q < 1
for the states reachable from this window, the remaining change is at most
D·q/(1 − q). Alternatively, enclose the limiting response directly and
establish that the trajectory from this startup reaches it. Record the
windows, measurements and basis for the bound. A fitted decay ratio or
timestep agreement over the same windows gives no bound on later drift.
When the bound is missing or the combined interval straddles a limit,
extend the run, repeat the window and timestep checks, and leave the
affected grade open if it still cannot be decided.

For equal-duration cycles with mean VOUT/setpoint = 1 + 0.04·0.999ⁿ
starting at n = 0, the first two 20-cycle means are 1.03962 and 1.03884.
They pass the drift screen. Here the specified recurrence gives
q = 0.999²⁰ per window and a remaining change of 0.03884 from the
second mean to 1. With exact integration, a symmetric bound at this
window spans about 1.0000 to 1.0777 and leaves the ±3 % grade open.
For cycles 1000–1019 the same calculation gives an upper endpoint
below 1.0292 and a lower endpoint of 1, so the target accuracy passes.

**PWM settling trace (both tiers).** Align cycles to the oscillator. For
each pair of windows, use the same 40 cycle indices, startup history,
fixture, die and trim on every timestep refinement. Use a PWM window with
one commanded high-side pulse per cycle and resolved turn-on and turn-off
crossings. Save every accepted solver
point. For each cycle take the maximum signed current in the series inductor
branch (positive from SW to VOUT).
Measure high-side on-time as the total duration of the DR §3.1 union of
PMOS segment on-intervals in that cycle. Between bracketing solver points,
interpolate the zero crossing of local gate drive minus the threshold at
the segment's instantaneous body bias.
Measure turn-on spacing as the time between the first rising crossing of
half the local supply on the commanded pulse of one cycle and the same
crossing on the next cycle's pulse, interpolated between bracketing
points. Compare each spacing with the oscillator clock (timed from its
edges) and with the window's mean spacing.

Starting at T/200, halve `tmax` across both complete windows and recompute
the window statistics and period-one checks. For two successive halvings
require each cycle peak, on-time and turn-on spacing to change by at most
0.1 % of the finer trace's mean cycle peak, mean on-time or mean spacing
for that window, respectively.
This allocates one tenth of the 1 % uniformity tolerance to step convergence.
Record the timesteps, cycle values and decisions. Require every settling
decision to agree across those halvings and use the finest trace. Once the
inter-window drift tests pass, apply the settling-error rule to the 1 %
uniformity checks for peak current, on-time and turn-on spacing. Check each
spacing against both the window's mean spacing and the oscillator period.
Screen for alternating cycles even inside these tolerances. Flag a
candidate when the odd and even ranges of any metric are disjoint with
the same higher parity in both windows at all three resolutions.

For a candidate, continue at the same operating point for at least two
more consecutive 20-cycle windows. Keep the original oscillator parity
and repeat the timestep checks on the later windows. Record the odd and
even means, their signed difference, and the extrema for each window.
To confirm sustained period doubling, establish that the observed
trajectory approaches a two-cycle orbit. For example, enclose the states
reached on each parity, verify that one cycle maps each enclosure into
the other, and bound contraction of the two-cycle return map there.
Bound the limiting odd and even values O and E of the flagged metric,
including settling and numerical errors. A strictly positive lower
bound on the limiting difference |O − E| establishes distinct cycles
even inside the 1 % screen. For example, peaks of 1 + 0.02·(−0.999)ⁿ
have separated parities in the early windows, but both approach 1. Peaks of
1 + 0.02·(−1)ⁿ sustain a 2 % deviation. If the alternation decays,
repeat the settling checks on later windows.

**SW fundamental.** Use the reciprocal of the shortest repeat time of the
complete settled SW voltage waveform. Qualify period-one PWM by establishing
that the limiting waveform repeats after one oscillator cycle and has one
distinct switching pulse in that cycle. For a prescribed waveform this can
be checked directly from all its edges, levels and segments. For a converter,
one method is to enclose the states that determine SW at a fixed oscillator
phase after the specified startup. Show that the one-cycle return map takes
that enclosure into itself and is a contraction there. Its attracting fixed
point then reproduces the whole cycle under the same drive. Record the basis
for the repeat period. Agreement of a finite set of edges, widths or peaks
within tolerance leaves smaller persistent differences possible.

Use these prescribed pulse trains as grader checks with a 500 ns clock,
identical voltage levels and edge shapes, and positive CCM valley current.
All four have a mean rate of 2 MHz over 100 clock periods.

| Successive rising-edge spacings | Successive pulse widths | Shortest SW repeat | Expected result |
|---|---|---|---|
| 500 ns | 275 ns | 500 ns | Period-one control, 2 MHz |
| 488 / 512 ns | 275 ns | 1 µs | 1 MHz, fails the spacing screen and period-one PWM |
| 502 / 498 ns | 275 ns | 1 µs | 1 MHz, fails period-one PWM inside the spacing tolerance |
| 500 ns | 275 / 276 ns | 1 µs | 1 MHz, fails period-one PWM inside the width tolerance |

A confirmed multi-cycle orbit at a point requiring period-one PWM fails
`MODE` there. Report the SW repeat period when resolved and leave dependent
settled-PWM grades open under §0.7. If the limiting period is unresolved,
leave the mode check and its dependent grades open too.

**PFM settling (both tiers).** Count active high-side pulses in each
burst, from the first pulse after a skipped opportunity to the next skip.
One switching opportunity adds or removes one pulse. Across the 40 intervals
above, compare the odd and even bursts. If the smallest odd count
exceeds the largest even count by more than one pulse, or vice versa, flag
long/short alternation. Alternating two- and three-pulse bursts
meet the count tolerance, while two- and four-pulse bursts exceed it.

For the same 40 intervals, measure each idle time from the end of the
burst's final freewheel interval to the next burst's first high-side
turn-on. Apply the same odd/even range test to these durations. Allow one
nominal switching period of separation (0.50 µs for P-T, 0.25 µs for P-S).
If the shortest odd idle exceeds the longest even idle by more than this
tolerance, or vice versa, flag idle-time alternation. For
example, one-pulse bursts with alternating 2 µs and 8 µs idles exceed
the idle tolerance in both tiers.
Record the counts and idle durations. Starting at T/200, halve `tmax` over
the same 40 intervals until both alternation decisions agree across two
successive halvings. For a flagged metric, check later groups with the
same burst parity and establish that the separation persists beyond its
tolerance using the settling-error rule before calling it sustained.
Sustained alternation in either metric, or an
unresolved burst boundary or decision, leaves the dependent PFM
measurements ungraded under §0.7.
Measure the full filtered ripple envelope, including idle intervals.

**Energy and charge convergence (`EFF`, `EFF-LOAD` and `IQ`, both
tiers).** Match the same complete settled cycle or burst indices on every
rerun, using each trace's corresponding boundary times. Use the same die,
trim, fixture and startup history. Keep the full measurement interval,
including idle time in PFM and the minimum interval counts and duration
above. For efficiency, integrate board-side input power (§0.2) and
delivered load power separately over that interval and divide load energy
by input energy. For `IQ`, integrate the board-side feed current over
the full interval and divide input charge by elapsed time. Use the §0.2
probe for all three rows with EN on its load side. An independent EN-high
voltage source would bypass the probe.

Start with T/200 and use the `SS` edge-window timestep below around
every switching and gate-drive transition through its charge tails and
ringing, including any cross-conduction pulses. Save every accepted
point for the port voltages and currents. Integrate power or current
with trapezoids, interpolating the integrand at the exact window
boundaries. Halve both the background and edge-window `tmax` on each
rerun. On each of **two consecutive halvings**, require:

- For `EFF` and `EFF-LOAD`, both input and load energy to change by at
  most 0.1 % of their respective finer-trace magnitudes and efficiency
  by at most 0.1 percentage point.
- For `IQ`, input charge to change by at most 0.1 % of its finer-trace
  magnitude and the interval-average input current by at most 0.1 µA.

For bounded points, the pass/fail decision must agree across all three
resolutions. Apply the numerical tolerances to report-only points as
well. Check settling on the finest trace. Record the steps, measurement
boundaries, integrals, resulting efficiency or current, and any limit
decisions. If the windows cannot be matched or convergence stays
inconclusive, leave the affected result ungraded under §0.7.

**Stored energy at the boundaries.** At the same two cycle or burst
boundaries, record the energy in each storage element inside the measured
ports. Include the input, output and VDDC capacitors, the inductor, winding,
ESL and package parasitics, and on-die storage. Use the voltage across the
capacitive element and the current in the inductive branch. For linear
elements use ½CV² and ½LI². Use the model's stored energy for nonlinear
elements, or bound their endpoint changes. Let B (joules) be the sum of
the absolute endpoint energy changes plus conservative bounds for any
unobserved storage. Record the terms so opposite changes cannot cancel.

- For `IQ` the pin supply is constant. Over duration Δt the endpoint-energy
  contribution to mean input current is bounded by B/(VIN·Δt). Require
  this to be ≤ 0.1 µA and B/VIN to be ≤ 0.1 % of the measured input
  charge. For example, an
  8 µF capacitor moving from 1.800 to 1.801 V contributes 14.404 nJ,
  equivalent to 0.436 µA at 3.3 V over 10 ms. That window is too short.
- For both efficiency rows let E and W be the positive measured input and
  load energies. Require B ≤ 0.1 % of each. Bracket the port ratio by
  (W − B)/(E + B) and (W + B)/(E − B), with E > B. Both endpoints must
  lie within 0.1 percentage point of W/E. This conservatively allows the
  stored energy at either port. Report the measured W/E.

Apply these tests at all three timestep resolutions. For a bounded point
take the range covering all three resulting IQ or efficiency intervals
(`IQ` uses measured mean ± B/(VIN·Δt)). Expand both ends by at least the
largest change in the measured metric over the two halvings. Apply the
numerical and settling-error rules to the metric and the finest storage
interval's endpoints, including uncertainty in B, the energies or charge,
and the window duration.
Grade only when the combined range gives one decision.
If the storage tests miss either tolerance
or the storage interval straddles a limit, keep the start boundary and
double the number of complete intervals.
Repeat the integration, storage and timestep checks on the extended window.
Record B, duration, interval count and bounds even at report-only points.
Unbounded storage or an unresolved window leaves the point ungraded (§0.7).

**Switching-edge convergence (`VABS` and `DT`, both tiers).** Use one common
starting `tmax` ceiling for all edge and refinement windows that refer here.
Compute 2π√(LC)/20 separately for VIN, SW, GND, VDDC and FB. For VIN, SW
and GND, L is the run's per-wire inductance divided by the tier's number of
parallel wires. For VDDC and FB, L is the full single-wire inductance. For
each pad, C is the total shunt capacitance directly between that die-side pad
and board-side GND, taken from its §0.3 replacement or the 0.5 pF fixture.
Keep capacitances to other nodes in the simulated circuit. EN has no wire.

Take the minimum of the five pad results, 100 ps and 2π√(LC)/20 for the
output ESL and SW-to-VOUT winding capacitance. At typical P-T, the three
power pads give 7.02 ps each (1 nH, 0.5 pF), VDDC and FB give 9.93 ps
each (2 nH, 0.5 pF), and the winding branch gives 17.21 ps (1 nH, 3 pF).
The starting ceiling is 7.02 ps. Replacing only the SW shunt by 0.125 pF
makes SW govern at 3.51 ps with the same wiring. Use unrounded values for
the minimum and record the limiting branch or branches. Save every
accepted solver point through the complete commutation, charge tails
and subsequent ringing. Use the loaded circuit with the
specified parasitics, stimulus, trim and die fixed across refinements.

Halve the maximum step and rerun the same edges. For **two consecutive
halvings**, require each signed SW and device-terminal minimum and maximum
to change by at most 1 mV, each integrated through-charge by at most 2.5 pC
(1 % of the 0.25 nC limit), and each graded low-side on-time, dead-time
or overlap interval by at most 10 ps, as applicable. Require each limit
decision to agree on all three traces. Under the numerical interval rule
above, bound each signed voltage extremum, integrated through-charge,
and dead-time, overlap or low-side on interval in its own units. Include
the uncertainty of both threshold crossings when bounding a duration.
Determine each segment's on-interval using its signed local VBS trace and
the threshold at that bias (DR §3.1). For a zero-overlap limit, disjoint
enclosures of the HS and LS above-threshold intervals over the entire edge
establish zero overlap.
Grade each quantity separately and apply §0.6 to resolved reverse-voltage
excursions. Record the steps, measurements, error bounds and decisions.
An unresolved edge stays ungraded under §0.7. For high-duty `DT`, also
refine both complete voltage windows and verify the stimulus per §0.5
before grading timing.

**Charge per commutation or idle restart (`DT`, both tiers).** Bound the
direct VIN → HS → LS → GND current at each instant using DR §3.1.
Save the branch currents or their supported bounds, including competing
sources and sinks at a shared drain and the forward currents of any
interconnect cut used. Verify Kirchhoff's current law and `0 ≤ I_lo ≤ I_hi`
before integration. If the evidence is inconsistent, leave the affected
segment at [0, +∞] charge pending a valid bound. Retain independently
supported bounds on other segments. Carry both current endpoints
through background subtraction and event allocation below.
Mark each transfer at the driver command input. For either direction use
the earlier of the outgoing switch's off command and the incoming
switch's on command. For a restart use the first HS on command after
idle. Timestamp a discrete command at launch. For a slewing input, use
its first crossing of half the local logic supply in the commanded
direction, interpolated between bracketing solver points. Record the
probed nodes, polarities and timestamps. The initial window runs from
that mark to the next mark or 50 ns later, whichever comes first.

Save enough history to cover the command's **leading charge** as well as
its tail. Assign zero before the mark only if the command timing and
circuit paths establish that the command could not yet affect the
through-current. Otherwise integrate from a demonstrated pre-response
time, such as the start of the earliest command ramp, through the mark
using the segment rule below. This includes any response during the slew
to half supply. If onset is uncertain or the history is truncated, add
lower and upper bounds for any omitted leading charge. Use zero for an
unsupported lower bound and +∞ for an unsupported upper bound. Continue
through below-threshold current and later ringing.

*Background.* If available, record the median and range of I_hi in the
latest complete, transition-free 5 ns interval before command onset.
Otherwise record that the interval was unavailable and use the bounds
supported independently on each segment. To subtract leakage, establish
lower and upper bounds b_lo(t) and b_hi(t) for background alone at the
biases reached during integration. A quiet
pre-command range alone cannot establish those bounds after a command.
For example, bound leakage with the same die's static channel currents
over the observed off-state bias range. In an interval where leakage
could be mixed with a previous tail, use zero as its lower bound unless
independent evidence supports a positive minimum. If background could
account for all of I_lo, its subtraction leaves zero as the lower bound
on excess current. Use +∞ for an unsupported b_hi.

*Charge on the saved trace.* Partition the trace at command marks, the
boundaries of leading intervals and window ends. On each segment where
the event could contribute, including before its mark, enclose the total
excess charge by integrating max(0, I_lo − b_hi) for E_lo and
max(0, I_hi − b_lo) for E_hi. Use all saved solver points and interpolate
at boundaries and crossings. For the event being graded, bound the part
of that excess attributable to **all other commands together** on the
same segment by [O_lo, O_hi]. Include earlier tails, later commands
and their leading charge wherever they share the segment. The graded event's
charge on the segment lies in `[max(0, E_lo − O_hi), E_hi − O_lo]`.

If only the event being graded can contribute, assign it [E_lo, E_hi].
If its contribution has provably ended, assign it zero thereafter.
Where ownership is unknown, use [0, E_hi] for the other commands,
giving [0, E_hi] for this event too. Narrow this range only with evidence
valid in the loaded, switching circuit, for example a bound on the prior
ringing current through the new command. Integrate that bound over the
shared segment to cap the prior edge's contribution and subtract that cap
when bounding the new edge from below. Include any other contributing
edges in O_hi. Using a replay with a command suppressed requires evidence
that its bounds cover the actual switching states. Keep the joint
constraints below alongside the per-event bounds. For example, 252 pC
of measured excess with 0–4 pC attributable to a preceding edge gives
[248, 252] pC for the new edge. If the preceding
edge is established to supply all 4 pC, the new edge contributes 248 pC.

*Charge beyond the record.* Sum the event's segment bounds through the
saved trace. Include an isolated tail in both bounds even below the
smallest current used to detect a transition. Add [0, R] for any
remaining charge after the record ends at T. Justify R over **all** later
times, including subsequent commands that could excite ringing. For
example, if the circuit model bounds the attributable current by
A·exp(−(t−T)/τ) for all t ≥ T, then R = Aτ. Record the basis and units
for A and τ. A quiet last sample or a decay fitted to saved points
supplies no such bound. Extend the acquisition if needed. Without a
finite supported R, retain the observed lower bound and use +∞ for the
upper bound. For example, an isolated edge has accumulated 249 pC at
50 ns. Another 100 ns at 0.020 mA adds 2 pC. The resulting 251 pC
lower bound already establishes failure, even if more tail follows.

*Joint allocation.* For each segment s keep a nonnegative charge
q(s,e) for each command e that could contribute. Constrain their sum
on s to [E_lo, E_hi] and apply the independently supported bounds on
individual contributions and on the sums for other commands. A command
can be excluded only when the evidence rules out its contribution.
Include possible contributors outside the group being graded, such as
prior commands whose tails reach the grading window. For each edge e,
its total Q(e) is the sum of its segment contributions and any charge
outside the saved trace. Represent omitted leading charge and the
remaining charge by variables within their supported bounds. Include
each contribution once. Use zero for an unsupported lower bound and
leave an unsupported upper bound unbounded.

*Decision.* Apply the §0.4 numerical error bounds to the allocation
constraints, including integration and boundary locations. For one edge
or a group G of edges, bound its maximum charge over the same feasible
allocations. The lower endpoint is the minimum possible t subject to
Q(e) ≤ t for every e in G. The upper endpoint is the largest possible
Q(e) over the edges in G, or +∞ if any is unbounded. A linear program
can compute these bounds. Keep the constraints for contributors outside
G and apply no charge limit to them in this calculation. Check that
the measured constraints are feasible before comparing with the limit.
Inconsistent evidence leaves the affected grade open. Preserve any
failure established independently. Apply the switching-edge refinement
checks to each finite endpoint and require the decision to agree across
the three matched traces. Allow for solver error in the bounds.

Compare the unrounded interval with the inclusive 250 pC maximum.
Pass when its upper bound is at most 250 pC. Fail when its lower bound
exceeds 250 pC, which means no supported allocation can keep every edge
in G within the limit. Otherwise leave the charge grade open (§0.7).
At each point apply this test to all required transfers and restarts
together, even when the failing edge cannot be identified. Also retain
the individual grades. Apply these decisions even without a quiet interval.

For example, suppose two required transfers are the only possible
contributors to a shared segment with at least 502 pC of excess after
leakage and numerical uncertainty. Either transfer alone can have a
lower bound of zero. Together they require a maximum of at least 251 pC,
so the point or die fails `DT` without attribution to either transfer.
If the total were exactly 500 pC with no other contributions, the
250 pC/250 pC split would meet both limits, and the possible uneven
splits would leave the charge grade open.

For example, suppose independent leakage and ownership bounds establish
at least 2 pC before the mark and 249 pC after it, including numerical
uncertainty. The 251 pC lower bound fails even without a 5 ns baseline.
If the leading contribution is only known to be 0–2 pC and the rest is
249 pC, the interval is [249, 251] pC and the grade stays open.
If neither the trace nor independent evidence bounds the excess on a
segment, carry [0, +∞] for it and retain any failure established elsewhere
on the edge. Record the background evidence, command and integration
boundaries, segment and remainder bounds, eligible commands and joint
constraints, and the resulting intervals and decisions.
Apply the same rule to both transfer directions and to the first HS
turn-on after each idle. For each restart, also grade zero overlap using
the DR §3.1 on-interval unions. Record overlap and charge separately.
Only a commanded transfer between switches supplies a paired dead-time
sample. Log idle intervals and skipped opportunities separately.

**Step-response convergence (`TRAN` and `TRAN-LINE`, both tiers).** The
SW-to-VOUT ringing timescale (3 pF winding capacitance, 1 nH output ESL,
about 0.34 ns) is shorter than the T/200 step, so the peak deviation and the
band-entry instant depend on sampling. Grade the peak deviation on the
unfiltered capacitor-terminal trace, and the band crossings, the
confirmation interval and any deadline excursion on the
same trace after the 20 MHz low-pass of the filter definition. As in
`VRIP`, the filter attenuates the C·dV/dt and ESL edge contributions.
Use the T/200 step plus the `VABS`/`DT` refinement
window (starting `tmax` at the §0.4 common ceiling above) around every SW edge and
around each candidate peak and band crossing over the full observation,
through at least the row's deadline and the end of any confirmation interval.
Match the trigger and observation duration on reruns. On two successive
halvings of both the background and edge-window `tmax`, recompute the
peak and timing results. At each resolution establish the post-step mean
in matched settled PWM or PFM windows and center the band on that mean.
Require the mean to change by ≤ 1 mV on each halving. Filter each
refined trace with the initial state y = VOUT at the start of the
pre-step settling window, and use the interior extrema of the filter
definition for crossings and maxima. Grade peak deviation
over the full observation independently. Require changes ≤ 1 mV and
agreement of the peak-limit decision at all three resolutions. Bound the
remaining error in the unfiltered peak deviation, including its settled
reference mean, and compare the entire interval with the row maximum.

For a confirmed final entry, require its time to change by ≤ T/200 on
both halvings and the timing decision to agree on all three traces.
Bound the entry time from ramp onset, accounting for uncertainty in the
filtered trace and the band center through confirmation. An upper endpoint
at the deadline meets the timing limit if VOUT stays in band.
The deadlines from ramp onset are 50 µs (P-T `TRAN`), 25 µs (P-S `TRAN`)
and 100 µs (both `TRAN-LINE`). A resolved excursion outside the band at or
after the deadline proves **failed recovery timing**, even without a
confirmed final entry. At a common elapsed time on the three matched
traces, bound the signed difference between filtered VOUT and that
trace's settled post-step mean. Include filter and interpolation error,
uncertainty in elapsed time from ramp onset, and numerical and settling
error in the mean. If the time interval starts at or after the deadline
and all three difference intervals lie strictly above the upper limit or
all strictly below the lower limit, fail timing. For example, at 51 µs
on P-T `TRAN`, three intervals contained in [+37, +39] mV establish a missed
50 µs deadline against the ±36 mV band, even if a larger, later excursion
is unresolved. A value on a band edge is inside.

The maximum absolute filtered deviation from the deadline through the
common observation end (both endpoints included) can also establish
failure. For this test require all three maxima to exceed the half-width,
their changes to be ≤ 1 mV on both halvings, and the finest maximum's
supported lower bound to exceed the half-width. Either test suffices.
Record the excursion times and deviation intervals used for the decision.
Leave an unobserved final entry time unknown. Refine
borderline decisions and extend short traces for settling or confirmation.
If evidence remains inconclusive, leave only the affected grade ungraded
(§0.7). Record peak and timing dispositions separately for each trigger.

**Averaged AC loop (`LOOP`, both tiers).** Linearize at each required CCM
operating point with its DC bias, divider and port loading preserved. Break
the voltage loop at the error summing junction. With the reference perturbation
zero, let L be minus the returned perturbation divided by the injected
perturbation, in the same signal polarity. Reclosing the loop gives the
characteristic equation 1 + L = 0. Record the injection point and polarity.

Cover DC to infinite frequency **of this averaged model**. Record every unity
gain contact (upward, downward or tangent) and every contact with the negative
real axis. Include finite nonzero endpoint limits on that axis. For a real
rational L = N/D, one way to establish coverage is to isolate all positive
real frequency roots of |N(jω)|² − |D(jω)|² = 0 and of Im(N(jω)·conj(D(jω))) = 0,
keeping negative-real L for the latter. Check DC and high-frequency limits
separately and exclude poles from the contact list. Bracket and refine the
frequencies and margin values until their limit decisions resolve. A sampled
AC plot alone cannot exclude missed contacts or establish an infinite margin.

- At **every** unity contact, grade its frequency against both ends of the
  tier's crossover band and its signed phase margin against 45°. Use the
  principal angle of −L in (−180°, 180°], e.g. +45° for L at −135° and
  −20° for L at −200°. Record the minimum margin and the lowest and highest
  unity frequencies. A verified absence of unity gain fails the crossover requirement.
- At each negative-real contact, gain margin in dB is −20 log10(|L|).
  The smallest margin must be ≥ 10 dB. A verified absence of such contacts
  gives +∞ for this individual grade. One verified negative-real contact whose
  |L| lower bound exceeds 10^(−10/20) ≈ 0.31623 (margin strictly below
  10 dB, e.g. L = −0.40 gives 7.96 dB) proves the individual gain-margin
  failure even when the AC search is incomplete: further contacts can only
  lower the minimum. Record that failure and leave the exact worst margin
  open. A contact exactly at the limit (margin 10 dB) passes the limit and
  proves nothing alone: with an incomplete search it leaves the individual
  grade ungraded unless another contact proves failure. A pass requires complete frequency coverage. Otherwise an
  incomplete frequency range or unresolved contact leaves the affected grade
  ungraded (§0.7).
- Independently compute **all internal poles** of the reclosed averaged
  linearization, retaining states even if they cancel in the return ratio.
  Each must have strictly negative real part. A resolved unstable or marginal
  pole fails `LOOP` regardless of the margins. Record the poles and preserve
  the switched-step cross-check below at the same operating point.

**Loop-comparison convergence (switched `LOOP` step, both tiers).** The
237.5 ↔ 250 mA target step and the 475 ↔ 500 mA stretch step both require
CCM at the settled endpoints, during the load ramp and throughout the
resulting recovery and its confirmation interval (DR §6). For the
deadline-failure check, confirm CCM at both settled load points and
throughout the observed step and recovery trace. For every
direction and trigger, check for one high-side pulse per oscillator
opportunity and a signed inductor-current valley above +1 mA in every
active cycle, including the end of freewheel. Use the PWM gate-crossing
threshold above to identify each pulse. Check these on the
refined switched traces below. Include the gate crossings and each
candidate valley in the edge windows. Require the pulse and valley
decisions to agree across two consecutive timestep halvings. Record the
trigger, affected cycle, pulse count and valley current for any violation.

A confirmed skipped pulse or valley at or below +1 mA fails the required
`MODE` check for that run or sampled die, even if both endpoints settle
in CCM or recovery remains inconclusive. An inconclusive mode waveform
leaves the mode check ungraded. In either case, leave the dependent
switched/averaged comparison ungraded (§0.7).

When the switched trace confirms CCM, apply DR §6 to each deterministic
run and every §0.5 die. Start both models at T/200 and refine the switched
trace around every SW edge, candidate peak and band crossing using the
`VABS`/`DT` refinement windows. On each rerun halve both models' background
timesteps and the switched edge-window timestep. Match the trigger, ramp
and observation interval across the two models and all refinements.

At every resolution, align both VOUT traces at ramp onset. Use the switched
trace's settled pre-step period T as the window length for a trailing
time mean on both traces, including their pre-step history. From ramp
onset through the end of the run, measure each cycle-mean trace's maximum
absolute deviation from its own settled post-step mean. Center
one inclusive recovery band on the averaged model's settled post-step mean
with half-width 10 % of its cycle-mean peak deviation. Measure both recovery
times from ramp onset to final entry into that band, with the 20-period
confirmation and steady-state failure rule in DR §6.

Treat each saved VOUT trace V as piecewise linear. Evaluate its trailing
mean y(t) by integrating V from t − T to t and dividing by T. Split the
observation at its endpoints, every saved knot in it and every knot shifted
forward by T that falls in it, including those from the pre-step history.
Between successive split points, y′(t) = [V(t) − V(t − T)]/T is linear
and y is at most quadratic. Include the endpoints and every interior zero
of y′ on a nonconstant segment when finding the peak and the settled
range. Split at these extrema and solve for the times when y(t) equals
either band edge on each monotone piece. A flat segment on an edge is
entirely in band. Take final entry at the end of the last outside interval
followed by the required in-band observation. A touch from inside leaves
recovery uninterrupted.

Recompute each available comparison margin at every resolution. For **two
consecutive halvings**, require each trace's peak deviation to change by
at most 1 mV for the peak comparison and each confirmed final-entry time
by at most T/200 for the two-time recovery comparison.

For each metric, let A and S be its averaged and switched values in the
same units. Evaluate M = (3A − 10|S − A|)/10 with exact arithmetic on
the extracted values or with outward rounding of the interval. Bound M
directly or propagate supported errors u_A and u_S from the finest
measurements. For example, |ΔM| ≤ 0.30u_A + (u_S + u_A), so
1.30u_A + u_S covers the input errors without assuming independence.
For recovery time, include uncertainty in the averaged peak and mean that
set the common band, and in both final-entry times. Apply the numerical
interval rule to M itself, retaining the two observed changes in M as
a floor on its error bound.

For each comparison require the three margin decisions to agree and both
traces to meet its refinement tests. Pass if the lower margin endpoint is
≥ 0 and fail if the upper endpoint is < 0. Refine if either check is
inconclusive or the interval spans both outcomes. An independently
established exact equality has interval [0, 0] and passes. For example,
three measurements of A = 10 mV and S = 13 mV give M = 0 each time.
With A exact and S uncertain by 0.01 mV, M spans −0.01 to +0.01 mV
and the peak comparison stays open.

**Recovery deadline with unconfirmed switched entry.** With CCM confirmed,
use the refined averaged final-entry time to set the latest allowable
switched recovery. If A_hi is the supported upper bound on averaged
recovery time, the deadline is 1.30 × A_hi.
Evaluate the switched trailing mean at the same elapsed time t on all
three matched resolutions. Confirm that it lies strictly outside the
common band, including numerical uncertainty in the mean and numerical
and settling uncertainty in the band edges. If t_lo is the supported
lower bound on that elapsed time, fail the individual comparison when
t_lo ≥ 1.30 × A_hi on all three resolutions. Use exact arithmetic or an
upward-rounded deadline. The continuous switched mean is strictly outside
at t, so final entry, if it occurs, must be later than t. For example,
with A exactly 4.00 µs, a strictly outside value at exactly 5.20 µs
proves late recovery. A confirmed final entry at 5.20 µs meets the limit.

For the §0.5 cohort retain the one-sided interval with unbounded lower end
and upper end 1.30 × A_hi − t_lo (rounded outward) at each resolution. That
upper end is **excluded**: the continuous switched mean is strictly outside
the band at t, so final entry is strictly later than t and M is strictly
below the bound, not merely at most the bound. In the example the interval
is M < 0 (upper end zero, not attained). An excursion at
t_lo = 6.00 µs instead gives M < −0.80 µs. Do not replace the open end by a
closed one, which would admit the impossible M = 0. Keep the unconfirmed switched
entry time unknown and grade peak deviation independently. If neither the
two-time comparison nor the failure rules resolve recovery, leave it
ungraded (§0.7).

Record both timesteps, the available A, S and M values at each resolution,
and the finest supported margin interval and its justification. For a
deadline failure also record the excursion time, its separation from the
band and the supporting intervals at each resolution. Retain these per
die for the §0.5 cohort.

**Soft-start peak convergence (`SS`, both tiers).** The 3 pF winding
capacitance carries C·dV/dt from each SW edge into VOUT, and the output ESL
turns that current into a voltage step, so the unfiltered capacitor-terminal
peak that `SS` limits can fall between T/200 points. Grade the `SS` overshoot
and running-peak drop only on a converged trace. Run the whole ramp and settled tail at the
T/200 step of §0.4, and add a **refinement window** of the `VABS`/`DT`
starting `tmax` (the §0.4 common ceiling, which already includes the
SW-to-VOUT winding-capacitance / output-ESL term) around
every SW edge during the ramp and around each candidate peak of the filtered
and unfiltered VOUT, from 5 ns before the edge through the complete charge
tail and ringing, and ±20 ns about the peak. Include every SW edge through
the settled tail. On each rerun halve **both** the background step over the
entire startup and the refinement-window `tmax`. Keep the stimulus and
its time origin fixed. Save every accepted point needed for the timing
origin, VOUT and series-inductor current.

On each trace locate the start time (internal UVLO release for power-on,
50 % EN crossing for enable) and the first upward crossing of 90 % on
filtered VOUT as defined below. Record both timestamps from the stimulus
origin and their difference. For **two consecutive halvings**, require
each timestamp and their difference to change by at most 1 ns. Over the
same halvings require the unfiltered VOUT maximum and the maximum filtered
running-peak drop each to change by at most 1 mV, and peak inductor
current by at most 5 mA. Require the same decisions on timing, overshoot,
drop and current against the minimum `OCP` trip at all three resolutions.
If the timing origin resolves but there is no 90 % crossing by the inclusive
deadline (1 ms P-T, 500 µs P-S after that trace's origin), test the maximum
filtered VOUT from the origin through the deadline, including the endpoints
and interior extrema below. Require complete coverage on all three traces,
origin shifts ≤ 1 ns and maximum changes ≤ 1 mV on both halvings. If all
three maxima and the upper endpoint of the finest maximum's numerical
interval are below 90 %, record **failed startup timing**, even if the eventual
crossing time is unknown. A resolved crossing exactly at the deadline
meets the upper limit. A missing origin, truncated trace or unresolved
crossing decision leaves timing ungraded. Retain independently resolved
failures of overshoot, running-peak drop or current under §0.7.
Apply this to both the 0-load and resistive-load starts and to every
start-up condition in the table above.

**Filter definition (`VRIP`, `VRIP-PFM`, `SS`, and the `TRAN`/`TRAN-LINE` band).** The 20 MHz first-order
low-pass is H(s) = 1/(1 + s·τ) with τ = 1/(2π · 20 MHz) = 7.958 ns, applied to
the saved capacitor-terminal VOUT trace in the time domain. Treat the trace as
piecewise linear between saved points. For each interval of width h between
points k and k+1, with slope m = (x[k+1] − x[k])/h, update exactly:
y[k+1] = x[k+1] − m·τ + (y[k] − x[k] + m·τ)·exp(−h/τ). This is exact for
non-uniform spacing, so the result does not depend on how ngspice spaced the
points. The initial state is y = VOUT at the start of the first of the two
settling windows (PWM) or groups (PFM) of §0.4, and for `SS` the initial VOUT.
Take the peak-to-peak only over the last 20 settled cycles (PWM) or the 20
complete burst intervals (PFM), which begin after at least 20 time constants.
Do not use ngspice behavioural filters or `.meas` on a resampled trace.

**Interior extrema.** Between saved points y can turn where x = y, because
y′ = (x − y)/τ. For each interval put g = x[k] − y[k]. When m ≠ 0 and
s* = τ·ln(1 − g/(m·τ)) lies strictly inside (0, h), add the point at
s* with y = x[k] + m·s* as an extra sample of the filtered trace. Include
these points in the peak-to-peak of `VRIP` and `VRIP-PFM`, in the `SS` running-peak
maximum and drop, in the monotonicity check, and in the `TRAN`/`TRAN-LINE` band
crossings and post-deadline maxima. The first crossing of 90 % is
solved on the exact segment expression, using the interior extremum to split an
interval that is not monotone. Apply the convergence tests of this section to the
values that include these points. Sampling-error bounds do not replace them.

**Ripple-envelope convergence (`VRIP` and `VRIP-PFM`, both tiers).** The
20 MHz pole passes part of the edge-coupled content that §0.4 refines for
`VABS`/`DT`, so the filtered peak-to-peak depends on `tmax`. Run each graded
ripple window with the T/200 step plus the `VABS`/`DT` refinement window
(starting `tmax` at the §0.4 common ceiling) around every SW edge through its
complete charge tail and ringing, keep the refinement active across the whole
graded window, and save every accepted point. Halve both the background
and edge-window steps. Match settled cycle or complete burst indices
across reruns and recompute the filtered peak-to-peak. For **two consecutive
halvings**, require it to change by at most 0.2 mV (`VRIP`) or 0.5 mV
(`VRIP-PFM`). At the bounded 1.8 V setpoint, all three runs must give the
same limit decision and the §0.4 numerical interval for the peak-to-peak
must resolve it. The `VRIP` maximum is 20 mV in both tiers. The
`VRIP-PFM` maximum is 54 mV in P-T and 27 mV in P-S. At report-only setpoints apply the numerical tolerance and report
the finest value and its numerical interval. Check settling on the finest
trace and record the steps, windows, peak-to-peak values and intervals.
An unresolved ripple window stays ungraded under §0.7.

**Step triggers (`TRAN`, `TRAN-LINE` and the switched `LOOP` test).** For
each direction, run a settled trace at the initial load and VIN without
the step. Use the first complete PWM cycle or PFM burst after the settling
test passes. Use the DR §3.1 segment unions for switch timing. In PWM,
record the high-side turn-on and turn-off times. In PFM, identify the first high-side
pulse after a skipped switching opportunity. Record its turn-off time and
the midpoint of the idle interval from the end of the burst's final
freewheel interval to the next burst's first high-side turn-on.

Replay the same initial state and stimulus history for each of the two
recorded times. Start one load or source ramp per run. Record the mode,
trigger time and inductor current just before the ramp. For each direction,
identify the triggers giving the largest peak deviation and the longest
recovery. Grade those extrema independently for `TRAN` and `TRAN-LINE`.
These runs grade only the named trigger phases. Recovery and deviation at
intervening step phases stay open until bounded for the whole period.
For `LOOP`, compare each switched run with the same load ramp in the
averaged model using the cycle-mean peak and recovery measurements in the
loop-comparison rule above.

**Current-limit ramp (`OCP`, both tiers).** Use the §0.2 bias curve through
the trip crossing, peak and hold on every run. At each required VIN and
setpoint, settle the switched converter at rated load (250 mA P-T,
500 mA P-S) and check for a false trip there. On the first HS turn-on
(DR §3.1) after the settled PWM windows, start increasing the
board-side output current sink linearly at 10 mA/µs. Stop the ramp at
1.50 A P-T or 2.30 A P-S and hold for 20 PWM periods if needed to observe a
trip. Use this same stimulus relative to **each run's own** settled edge,
including every sampled die and its disabled control. Record the edge time,
initial inductor current, setpoint, fixture and actual load waveform.

Save the unblanked comparator input differential and its offset-inclusive
trip level, oriented positive toward trip. Also save the sensed main PMOS
channel current (VIN to SW), signed series-inductor current (SW to VOUT),
blanking, latch reset and gate waveforms. Acquire from before HS turn-on
through turn-off and commutation to freewheel. Winding capacitance alone
carries 15 mA around the inductor at 5 V/ns. Use two timestamps on each
threshold-reaching pulse, including events inside leading-edge blanking.

- **Trip sample.** Interpolate the first rising crossing of the actual
  unblanked sense differential through its trip level. At that time sample
  both currents. Grade the signed **series-inductor current at the sense
  crossing** against the trip window on the first such ramp pulse. Use
  this same sample for each §0.5 die and its control.
- **Delay.** Refer the offset-inclusive trip level back to main HS current
  using that die's measured static sense transfer at the pulse bias.
  Start the 50 ns clock at the first rising crossing of this level by the
  main HS current upstream of the dynamic sense path. Keep that origin
  through blanking and any recrossings. Stop at the first attainment of
  the largest subsequent series-inductor current through commutation to
  freewheel. Record both timestamps, sense and latch events, peak current
  and delay. For the conditional estimate in DR §4.2, also bound the
  series-inductor current at the timing origin and the voltage across the
  inductive element through the peak. Check the absolute inductor peak
  over the whole pulse even if either timestamp is missing. Use the same
  probes and definitions for the ramp, named faults, retries, enabled
  dies and paired controls.

A resolved excursion above the upper trip current while the unblanked
sense input remains below threshold on the rising active pulse fails the
upper bound. A demonstrably missed active-pulse reset or false trip fails
protection. A missing probe, unexcited or unbracketed crossing leaves
its dependent measurement ungraded (§0.7). Keep any independent failure.

**Output-short onset (`OCP`, both tiers).** At 5.5 V and rated load settle on
the continuous bias fixture of §0.2 with the fault shunt open. Use the first
pair of successive HS turn-ons after the settled PWM windows. The first
turn-on is t₀ and their time difference is T. On the undisturbed trace
use DR §3.1 for both HS turn-on and turn-off. Locate both edges of the
HS sense-blanking signal at half its local logic swing. An unresolved
reference period or edge leaves its onsets ungraded (§0.7). Apply
one fault at each of 16 phases kT/16 (k = 0…15), and at −0.5 ns, 0 and
+0.5 ns from HS turn-on, HS turn-off, blanking assertion and blanking
release. Also test the midpoint of the asserted blanking interval. Reduce
offsets modulo T, add them to t₀ and record coincident triggers once. Replay
the same initial state and pre-fault history for each onset. At the recorded
time close only the 10 mΩ shunt across the output capacitor terminals for
1 ms, then open it and check recovery at rated load. The series-inductor
flux linkage carries through both edges. Since L_inc is strictly positive,
its current is continuous through each edge even when the inductive voltage
changes. Save the pre-onset series current with each trigger and check
current continuity on the refined trace. Measure this current in the
inductive branch, excluding current through the winding capacitance and
the fault shunt.
For startup into a short, preconnect the shunt across the discharged output
and use each §0.4 start with final VIN 5.5 V, the same bias law and the shunt
as the load.
Hold the short for 1 ms from the start of the VIN or EN ramp, then replace
it with rated load and verify that the settled output meets `VACC` after
clearing in all cases.

Measure the first and every retry peak, delay on each threshold-reaching
pulse, and valley before each retry. Starting with the switching-edge
timestep above, halve it around fault application, release and every HS
pulse through its peak. Require the same triggering pulse and limit decisions,
and changes ≤ 5 mA in trip current and each peak and ≤ 0.1 ns in both
crossing times, peak time and end-to-end delay, on two consecutive halvings
for both ramp and fault tests.
Report the worst result and its trigger for each quantity. These runs grade
only the named onsets and startup cases. Protection at intervening phases
stays open until bounded for the whole period (DR §4.2 and residual 14).

**Zero-current search (both tiers).** Measure signed inductor current,
positive from SW to VOUT. Read the minimum over active switching cycles in
the settled PWM or PFM window, including the end of freewheel and excluding
the idle time between bursts. A valley at or below +1 mA counts as reaching
zero, including a crossing into reverse current. The CCM side must have all
valleys above +1 mA and no skipped cycles. Begin at settled rated load and
step down. Use the ideal ΔIL/2 from
`ILRIP`, with the frequency measured at rated load, as the first trial load
if it lies inside the operating range. Use zero external load as the lowest
trial if needed to find the zero-valley side.

Bisect between a lower load that reaches zero and an upper load confirmed
in CCM. Start each midpoint trial at the settled upper load, then settle
again at the midpoint. Stop when the two loads are no more than 1 mA apart,
then set I_ZC to the lower endpoint. PWM with a zero valley is allowed at
that endpoint. Record both loads, their valley currents and modes, I_ZC
and the derived test loads. If a valid bracket cannot be obtained or the
classification is unstable, leave the boundary-dependent points ungraded
and report what prevented the bracket from closing.

For `FSW`, the first graded load is the **upper, confirmed CCM endpoint**.
Test that endpoint, rated load and each of the tier's tabulated `VACC`
loads between them. At each load, require all valleys above +1 mA and
one SW pulse per oscillator cycle for ≥ 100 consecutive settled periods.
Apply the SW fundamental rule above to that operating point. Only after
establishing a one-cycle repeat, divide the number of complete periods by
the elapsed time between the first and last SW rising edges. Count the
first crossing of half the local supply on each commanded high-side pulse.
Rated load requires CCM even if the bracket cannot be found.

The frequency grade applies at the tested loads in both tiers. Record
the tested loads and leave coverage of the intervening load intervals
open. At a target corner with an upper CCM endpoint below 100 mA, for
example, SW can repeat once per 500 ns at 100 and 250 mA but alternate
pulse widths at 175 mA on the same clock. The 175 mA waveform then has a
1 µs repeat period and fails the period-one requirement there.

**Active-valley resolution.** The +1 mA decision above depends on the
minimum active-cycle current, so convergence of peak current and high-side
on-time alone does not qualify it. In both PWM and PFM, apply the §0.4
numerical interval and step refinement to the active valley, including
the low-side turn-off and zero crossing through the end of freewheel. Repeat until the valley's +1 mA
threshold decision and the resulting bracket endpoints are unchanged by a
further halving. A valley whose decision or endpoint still changes is
unresolved: leave the bracket, the loads that depend on it and the affected
frequency grades and paired statistics open, and carry each unresolved
endpoint into the §0.7 counts with its reason. At every load that requires CCM, confirmed skipping
or a valley at or below +1 mA on a settled trace fails `MODE`. An invalid
trace leaves that mode check ungraded. If the bracket is missing, leave the
endpoint and any loads that depend on it ungraded. If there is no qualifying
PWM window at a required load, leave `FSW` there ungraded and record the
reason and the separate `MODE` result (§0.7).

**Soft-start ramp (`SS`, both tiers).** Begin with the output discharged.
**EN stimulus.** Use the §0.2 EN-to-VIN pin connection throughout power-on,
the `UVLO` sweep, `EFF`, `EFF-LOAD`, `IQ`, `TRAN`, `TRAN-LINE` and `LOOP`,
including the averaged loop analysis. Hold EN at board-side GND for `IQ-SD`.
For the separate enable start, drive the EN ramp below from an ideal source
referenced to board-side GND with zero series resistance and no added pin capacitance.

**Shutdown current (`IQ-SD`, both tiers).** Start with the output
discharged and VIN applied with EN at board-side GND (the enable-start
initial state of the Start-up run). Use the `IQ` feed-current probe of §0.2
(upstream of the EN, input-capacitor and VIN-wire junction, downstream of the
50 mΩ resistor when present). Hold all conditions for at least 10 ms of
simulated time and until the VDDC pin voltage and every die-internal rail
change by less than 1 mV/s (about 1 nA of charging current on the 1 µF
VDDC fixture, 0.2 % of the 0.5 µA stretch limit) over the trailing 1 ms.
For each of two successive 1 ms windows, divide the integrated feed
charge by the window duration. Require the means to differ by less than
1 % of the larger magnitude. Two zero means satisfy the current settling
test.

Starting at T/200 (using the tier's nominal switching period), compare
the same two 1 ms windows on each rerun and verify settling on all traces.
On each of two consecutive `tmax` halvings, require the mean of each
window to change by at most 1 % of the limit for that cell. Use **10 nA
for P-T** and **5 nA for P-S** at every report-only cell (1 % of the
respective 27 °C bound).

Report the final-window mean at the finest resolution. For a bounded
cell, take the range of both window means across the three resolutions
and expand each end by the larger supported error bound for the two
finest window means.
Pass when the upper end is at or below the cell limit and fail when the
lower end exceeds it. If the range straddles the limit, refine again and
extend the hold if needed to resolve window drift. Record the steps,
window means and range. An unsettled, unconverged or unprobed run, or a
bounded result whose decision remains unresolved, is ungraded (§0.7).

**UVLO thresholds.** For each C-full process and temperature and each
required passive fixture, run the sweep below at each nominal divider
setpoint (1.0, 1.8 and 2.5 V). At each setpoint run once with zero
external load and once with the `SS` resistor sized for rated current at
that setpoint (P-T 4.0, 7.2 and 10 Ω respectively, P-S 2.0, 3.6 and
5.0 Ω). Keep the same divider, load and fixture through both legs and
the hold. Grade the rising threshold and hysteresis for each sweep using
that sweep's release and trip events.

Ramp board-side VIN from 0 V to 5.5 V at 1 V/ms. Start the 5.5 V hold
only after a powered release that persists through the up-ramp endpoint.
Otherwise end the run at that endpoint (5.5 ms from ramp onset). Hold
for at most **10 ms** after reaching 5.5 V (15.5 ms from ramp onset).
Start the 1 V/ms down-ramp to 0 V when the applicable PWM or PFM
settling test in §0.4 first passes, up to and including that deadline.
If a powered trip occurs during the hold, end the sweep as soon as
accepted points bracket the trip. A hold trip takes precedence over
settling or expiration at the same time. If the hold reaches 10 ms
without settling or a trip, end the sweep there. Use the deadline as an
explicit solver time point on every rerun that reaches it and apply the
same event rules.
Record the hold duration and the reason it ended. At expiration retain
the rising grade and mark the falling threshold and hysteresis width
unavailable because the down leg was skipped. Leave hysteresis ungraded
unless a resolved re-entry already failed it. The C-rc reference ramps
end at the up-ramp endpoint.

Probe the internal UVLO decision that inhibits the controller, before EN
or pulse-skipping logic. Record the node, polarity and local supply.
Identify a **release** as any transition out of lockout and a **trip** as
any transition into lockout. Record **every** powered transition on both
legs and during the hold in time order with its VIN interval. For a logic
voltage, verify both states of each observed transition while the decision
circuit is powered. Interpolate the crossing of half its instantaneous
local rail swing, relative to local ground, between bracketing accepted
solver points.
Sample VIN between the board-side VIN and GND pins at each
event time. Retain the pin VIN at both accepted points bracketing
each event.

For observed transitions, start at T/200 and halve `tmax` from ramp onset
through the event, including any hold before it. Keep the fixture
and ramp rates fixed. Match the same unambiguous, powered release or
trip across the last three resolutions (two consecutive halvings).
For each event, take the smallest and
largest bracketing VIN values across these traces. Expand each end by the
supported error bound for the interpolated event voltage, including the
uncertainty in its crossing time. Record the voltages, brackets and resulting
intervals. Refine further when a grade remains borderline.

Select the events that determine the grades. The **first release** is the
first powered release on the up leg. The **sustained release** is the final
powered release on that leg, after which the decision stays powered and
out of lockout through the 5.5 V endpoint. The **falling threshold** is the
**first** powered trip on the down leg, the highest-VIN one. A powered trip
after release on the up leg or during the hold is a **re-entry**, as is a
powered release after a trip on the down leg. Report every re-entry with
its interval. A resolved re-entry fails `UVLO` hysteresis in either tier,
even with a missing width or a measured width of at least 100 mV.
If a resolved trip follows the last release on the up leg and leaves the
decision powered and in lockout through the 5.5 V endpoint, fail the
rising grade as well. For example, a release at 2.60 V followed by a trip
at 2.70 V and lockout through 5.5 V fails both grades. Report the two
observed events, with the falling threshold and width unavailable.
A trip on the 5.5 V hold preserves the rising grade from the up leg.
Report the hold trip separately and mark the falling threshold and width
unavailable because the down-ramp was skipped.

Grade the C-full rising threshold independently. Apply the 2.4 V minimum
to the first release and the 2.8 V maximum to the sustained release.
Pass when the lower endpoint of the first-release interval is ≥ 2.4 V and
the upper endpoint of the sustained-release interval is ≤ 2.8 V. Fail if
the first-release interval is wholly below 2.4 V or the sustained-release
interval wholly above 2.8 V. Either resolved violation suffices. In the
absence of a resolved failure, leave the rising grade ungraded if a
required release is unresolved or its interval straddles its limit. The
same release can supply both intervals. Report both intervals when
available. A release at 2.30 V, a trip at 2.35 V and a sustained release
at 2.60 V fail both rising threshold and hysteresis when the events are
resolved. A first release at 2.60 V followed by a trip and a sustained
release at 2.90 V also fails both.

Report the falling threshold with its trip interval (2.4 V typical in
both tiers). For hysteresis, take the sustained release and the first
down-leg trip from the same three sweeps.
Subtract the upper trip endpoint from the lower release endpoint for the
lower bound, and the lower trip endpoint from the upper release endpoint
for the upper bound. A width with an upper bound below 100 mV also fails
hysteresis. Pass hysteresis when the lower bound is at least 100 mV and
the sweep has no resolved or ambiguous re-entry. When neither failure
rule applies, leave hysteresis ungraded if either threshold is missing or
ambiguous, the width interval straddles 100 mV, or the powered state or
interval of a suspected re-entry remains unresolved. Retain all
independently resolved grades (§0.7). C-rc rising ramps report events and
their intervals for reference.

For a C-full up leg with no observed release, retain the decision signal,
local rails and pin VIN through the endpoint. Starting at T/200, halve
`tmax` twice over the complete up leg, resolving the closest approaches to the
decision threshold. Verify on all three traces that the decision circuit
is powered and continuously in lockout from its first valid state
through the top of the specified release range (VIN 2.8 V). Use the signed
distance to the switching threshold, positive on the lockout side. If its
minimum over VIN from the first valid state through 2.8 V is positive on all
three traces and the lower endpoint of its numerical interval exceeds
zero, record **failed rising threshold**, even if the rail later
collapses before the 5.5 V endpoint. Report release voltage as unobserved
and falling threshold and hysteresis as ungraded. Power validity above 2.8 V
affects only those ungraded items. An invalid rail, a
truncated trace or an ambiguous transition leaves the affected grade
ungraded (§0.7). On a C-rc reference ramp record the observation only.
Report the first commanded SW pulse on the up leg and the last on any
completed down leg separately. For each, record the time and pin voltage
at the SW rising crossing of half the local supply, or record its absence.
A PFM idle interval can separate either pulse from the corresponding
lockout transition.

For power-on, ramp board-side VIN from 0 V at 1 V/µs to the corner's final
VIN (3.0, 3.3, 5.0 or 5.5 V for C-full, 3.0 or 5.5 V for C-rc), then
hold it through the run. Start the `SS` clock at the internal UVLO release
on this **same power-on trace** and record its time and pin voltage. A
missing or ambiguous release leaves this timing ungraded (§0.7). Retain
the separate 1 V/ms rising-threshold measurement for each C-rc section,
temperature, frozen section trim code, setpoint and startup load. The 12
sections × 3 temperatures give 36 reference up-ramps **per divider and load**.
Schedule 36 × 3 divider setpoints × 2 startup loads = **216 reference
up-ramps per tier and startup fixture**, repeated for each extraction style.
Record each combination once and reuse its 0–5.5 V slow ramp for both
final VIN values. Each final VIN still requires its own 1 V/µs power-on trace.

For enable startup, hold VIN at the final value with EN at 0 V, then
ramp EN linearly from 0 V to the final VIN at 1 V/µs
starting at t = 0. Start timing when EN crosses 50 % of the final VIN on
that ramp. Use the same EN ramp, timing crossing and 90 % crossing for the
target and stretch tiers. For each startup fixture, setpoint and load in
the tier's `SS` row, run this enable start at all 60 C-full and all 72
C-rc points (12 sections × 3 temperatures × 2 final supplies for C-rc).
Record the timing origin for each start (UVLO release for power-on, EN
crossing for enable) and the filtered VOUT crossing on the same run.
For timing and monotonicity, apply the 20 MHz first-order low-pass used by
`VRIP` to VOUT at the capacitor terminals, starting with the filter at the
initial VOUT. Measure the time to the first upward crossing of 90 % of the
nominal setpoint on that trace. From the start of timing through that crossing,
subtract each filtered value from the highest filtered value reached so
far. The maximum drop must be ≤ 54 mV for P-T or ≤ 27 mV for P-S. These
tier-wide bands use the respective `VRIP-PFM` ripple budgets and apply
through PWM, pulse skipping and transitions at every setpoint and load
in the `SS` row. Record the start and crossing times and the maximum drop.
Grade peak overshoot above the nominal setpoint on the **unfiltered**
capacitor-terminal trace over the entire start-up run, including the
post-ramp interval.

**PFM ripple fixture (both tiers).** Use an additional load of 0.90 × the
measured I_ZC for each §0.1 ripple tuple, corner and setpoint. After
start-up, confirm recurring skipped switching opportunities on the SW
trace before collecting the settled burst window.
Observe the settled SW pulses and oscillator timing at this load for
200 periods of the PWM frequency at the confirmed CCM endpoint.
Settled continuous PWM throughout that observation fails `MODE` and leaves
`VRIP-PFM` ungraded. A trace that
cannot establish either behaviour leaves the mode check and ripple ungraded.
At I_ZC itself, record the mode and valley current without a burst-count or
ripple requirement. If I_ZC is zero, report the derived point as ungraded
and run the separately specified fixed-load PFM tests.

### 0.5 Statistical matrix

The pinned `sky130A/libs.tech/combined/sky130.lib.spice` has 49 sections.
Of these, 24 enable only per-instance mismatch (`mc_mm_switch`, the `*_mm`
sections), one enables only global process variation (`mc_pr_switch`, the
`mc` section), and 24 disable both switches.

| Kind | Library section | Samples N | Cells | Rows |
|---|---|---|---|---|
| Local mismatch | `<mos>_mm`, `mc_mm_switch = 1` | ≥ 300 per cell | {`tt`, `ss`, `ff`} × {−40, 27, 125 °C} × VIN 3.3 V = 9 | `VACC`, `FSW`, `TRIM-F`, `OCP`, `DT`, `LOOP` |
| Local mismatch, high duty | same `<mos>_mm` sections and dies | ≥ 300 per cell | same MOS corners and temperatures × VIN 3.0 V = 9 additional cells | joint duty and dead-time check in `DT` |
| Local mismatch, high duty, skew | `sf_mm` and `fs_mm` (pinned sections; `mc_mm_switch = 1`), same die count and seed list | ≥ 300 per cell | {`sf`, `fs`} × {−40, 27, 125 °C} × VIN 3.0 V = 6 additional cells | joint duty and dead-time check in `DT` (HS and LS delays skew in opposite directions) |
| Local mismatch, frequency at supply endpoints | same `<mos>_mm` sections and dies | ≥ 300 per cell | same MOS corners and temperatures × VIN {3.0, 5.5 V} = 18 additional frequency cells | post-trim `FSW`, paired `TRIM-F` residual mismatch |
| Global process | `mc`, `mc_pr_switch = 1` | ≥ 300 | 27 °C, VIN 3.3 V | `VACC`, post-trim `FSW`, `TRIM-F`, `OCP` |
| Joint process and local mismatch | qualified model required below | ≥ 300 joint dies per cell | same dies at −40, 27 and 125 °C, VIN 3.3 V | `VACC`, post-trim `FSW`, `TRIM-F`, `OCP` |
| Joint variation, frequency at supply endpoints | same qualified model and joint dies | ≥ 300 per cell | same temperatures × VIN {3.0, 5.5 V} = 6 additional frequency cells | post-trim `FSW`, paired `TRIM-F` residual mismatch |

- **Supply and fixture for sampled `VACC`.** Draw and grade local, global and joint
  populations at VIN 3.3 V on the tier's single all-typical fixture.
  Use nominal L and typical DCR (2.2 µH / 100 mΩ for P-T, 1.0 µH / 60 mΩ
  for P-S), output C/ESR 8 µF / 3 mΩ, input C/ESR 4.7 µF / 3 mΩ,
  VDDC C/ESR 1.0 µF / 10 mΩ and the §0.3 typical package. Use it
  for each frozen die and each paired control at every required setpoint,
  load and both divider endpoints. Keep statistics separate by endpoint
  and fixture as prescribed below. The 33-fixture sweep applies to the
  deterministic grade. C-full covers VIN 3.0 V and 5.5 V deterministically.
  The sampled endpoint grades stay open until a later decision record
  adds replays of the frozen dies and trim codes at those voltages.
- **Coverage of high-duty `DT`.** The 21 C-skew points use deterministic
  device parameters. The six `sf_mm`/`fs_mm` cells sample local mismatch
  at nominal device R/C. Neither set measures delay spread with skewed
  oscillator R/C and opposite MOS skews together. The pinned deck has
  mismatch sections for the seven runnable C-skew combinations (for
  example, `sf_ll_mm`), but the matrix specifies no replay there. Record
  each required point's result. Even if all pass, the combined high-duty
  timing grade stays open until a decision record demonstrates a bound
  for the omitted combination (DR residual 15).
- **Ordinary dead-time mismatch at 3.3 V.** In each of the nine local
  cells, use the single typical output, input and VDDC tuple specified
  for sampled `VACC` above. Cross it with all four §0.3 per-wire R/L
  endpoint pairs. At each of these four fixtures replay every enabled die
  and its paired control with separately frozen codes, zero injected
  offset and all three nominal §0.2 dividers (1.0, 1.8 and 2.5 V).
  For each divider use loads {0, 50, 250} mA in P-T and {0, 100, 500} mA
  in P-S. This gives 36 points per die and per control in each cell, tier
  and extraction style. The 3.3 V statistics cover typical passives only.
  Grade every commanded commutation and idle restart in the final 20
  settled PWM cycles or 20 complete PFM burst intervals (§0.4), including
  active edges at burst boundaries. Retain the waveform around boundary
  edges as needed to grade them. Count a restart in the interval it starts.
  Record the observed mode and form the directional statistics below
  separately at each divider, load and fixture. The injected upper-edge
  stimulus applies only to the 3.0 V high-duty cells.
- For the joint high-duty `DT` check, use VIN 3.0 V and rated load. Form
  the 16 output tuples from all independent min/max choices of L and
  inductor DCR (P-T {1.76, 2.64} µH × {0, 180} mΩ, P-S {0.80, 1.20} µH
  × {0, 100} mΩ), effective output C {5, 12} µF and output ESR {0, 10} mΩ.
  Cross each tuple with all four per-wire R/L endpoint pairs of §0.3 for
  **64 fixtures**.
  Keep input C/ESR at 4.7 µF / 3 mΩ, VDDC at 1.0 µF / 10 mΩ and the
  remaining parasitics as specified in §§0.2–0.3. Apply the stimulus
  below to all 64 fixtures at each deterministic high-duty corner.
  In all 15 high-duty mismatch cells, replay every frozen die and its
  paired control over those same 64 fixtures, verifying the output edge
  separately for each run. Keep the §0.5 dead-time statistics separate
  by fixture. Calibration uses the typical package.
  The nine `tt_mm`/`ss_mm`/`ff_mm` cells reuse the dies and frozen codes
  of the corresponding 3.3 V cells. For each of `sf_mm` and `fs_mm`,
  draw the skew cohort once and calibrate its dies and paired controls at
  3.3 V, 27 °C. Replay those same draws and their individual frozen trim
  codes at 3.0 V at −40, 27 and 125 °C. Record the calibration draw ID
  and codes for each replay within its tier and extraction style.
- Keep the 1.90 MΩ / 600 kΩ divider and the converter loop connected. Add
  a series DC test voltage between the reference tap and the error
  amplifier's reference input, positive toward the amplifier. The nominal
  divider gain is 25/6. For P-T, 2.575 V needs 0.618 V at FB (start with
  +18 mV). For P-S, 2.550 V needs 0.612 V (start with +12 mV). Adjust
  only the DC test voltage between settled trials to account for the
  die's reference, divider and loop errors. Freeze it for acquisition.
  Require mean VOUT at the output capacitor to be within 0.1 mV of the
  tier's edge in **both** consecutive settled 20-cycle windows (§0.4).
  With the injected offset frozen, halve `tmax` over both complete windows
  as well as their switching edges (§0.4). On each run integrate the
  capacitor-terminal VOUT over the same two sets of 20 cycle indices and
  divide each integral by its window duration. For two successive halvings,
  require each mean to change by at most 0.01 mV (one tenth of the edge
  tolerance) and both means to be within 0.1 mV of the edge on all three
  runs. Each finest mean's numerical interval must also lie within that
  0.1 mV band. Apply this test to deterministic corners, sampled dies and
  their controls. A new offset starts a new refinement sequence. Record the
  offset, steps, both means and their individual edge decisions. Grade
  timing on the finest trace meeting both the stimulus and edge convergence
  tests. At rated load, require a positive low-side on interval in **every
  cycle of both windows**. Measure the duration of the DR §3.1 low-side
  on-interval union during high-side off-time, using each segment's threshold
  at its instantaneous VBS. A resolved cycle with no such interval has zero
  on-time and **fails `DT`** for that point or die, even if the overlap and charge tests
  pass. Apply §0.4 step refinement to the minimum interval and to its
  positive/zero decision. A missing trace, unverified output stimulus or
  unresolved timing leaves the affected check ungraded (§0.7). Record any
  independently demonstrated regulation failure against its own row.
  Calibrate the paired disabled control to the same output edge by the
  same procedure. Use zero test offset for `VACC`.
- **Dead-time statistics.** Check every commanded commutation against the
  individual `DT` bounds and every restart against the §0.4 overlap and
  charge limits. Keep restart results separate from the directional
  statistics. Within each mismatch cell, tier, extraction style,
  operating point and fixture, determine applicability for each die and
  direction (HS-to-LS or LS-to-HS).

  - A commanded transfer makes that direction applicable to the die.
    Preserve every resolved edge grade. If any required edge is missing
    or unresolved, the direction's per-die grade is ungraded unless an
    individual or joint check establishes failure in that direction.
  - If an allowed mode has no commanded transfer in a direction anywhere
    in the complete, valid grading window, mark that direction
    inapplicable to the die. For example, single-pulse PFM
    bursts can have only HS-to-LS transfers, with the next HS turn-on
    graded as a restart. A missing, truncated or invalid trace that
    cannot establish whether a transfer was commanded leaves applicability
    unknown and the grade ungraded. If the required mode or a recorded
    command already establishes applicability, count the missing waveform
    as applicable and ungraded. Preserve any independently resolved
    failure, including zero low-side on-time in the high-duty check.

  For each direction, report attempted, applicable, inapplicable and
  unknown die counts and the pass fractions in §0.7. The matrix still
  requires at least 300 attempts per cell. When all attempted dies are
  applicable, the direction requires the full cohort. Each die
  supplies its minimum and maximum dead time, maximum overlap duration
  and maximum integrated through-charge. For charge, use the §0.4
  joint allocation interval for the required edges in that direction.
  Include all possible contributors on shared segments, including
  other directions and restarts. A missing required edge with no
  supported charge bounds contributes [0, +∞]. At each operating
  point and fixture, also apply the joint test across all required
  transfers and restarts on the die. If no allocation satisfies their
  limits together, fail `DT` on that die even when the failing direction
  or restart is unresolved. Keep the separate grades for the directions
  and restarts.
  Compare mean − 3σ to each lower limit and mean + 3σ to each upper
  limit. Carry each direction's full per-die timing and joint charge
  intervals into the cohort uncertainty and failure checks below. When at
  least one die is confirmed inapplicable, apply the individual bounds to
  every applicable die and mark the full-cohort direction statistic N/A.
  Unknown applicability or an unresolved required edge grade keeps the
  affected check open unless a failure is established. With zero applicable
  dies and no unknowns, the direction has no applicable grade at that
  point. All restart and other required checks still apply.

  For the high-duty check, take the minimum low-side on-time over all
  40 cycles on each die and require its full-cohort mean − 3σ, with its
  widened interval, to be strictly positive. Keep controls separate throughout.
- Repeat the seed list with the sampled variation disabled and every other
  condition fixed. The all-disabled control distribution must have zero spread
  across runs at identical conditions. At die-dependent loads, compare each
  all-disabled trace with a reference run at the same load, using a fixed
  seed declared before sampling. Apply the applicable **mean ± 3σ** bounds
  in every cell. Report σ and both pass fractions per §0.7.
- **Joint statistical grade.** The pinned library enables global variation
  in `mc` and local variation in `*_mm` separately. Their marginal spreads
  cannot establish a combined bound when process or trim code changes
  mismatch sensitivity. Keep the combined grade for each metric open under
  §0.7 until a decision record accepts a model that samples both on the same
  die. The record must identify the model revision and its basis for the
  shared process draw and conditional per-instance mismatch. Reproduce the
  pinned single-source distributions with each source enabled alone, verify
  both sources on the joint draw, and run a paired all-disabled control.
- For each tier, calibrate each joint die once, freeze its parameters and
  trim codes, and grade the measured joint distribution at each temperature
  and required row condition. Report the mean and both 3σ endpoints for
  each metric separately against the applicable row limits. For `VACC`,
  use the external divider-ratio endpoints below on each die. For `FSW`,
  use the post-trim loads and measurement below.
  Apply the `TRIM-F` span, step-count and largest-gap tests below to each
  die. For its residual mismatch metric, pair the joint die with the same global draw but local
  mismatch disabled. Calibrate this control independently, freeze its code
  and apply the drift calculation below. This matched process control
  varies across dies. Report both fractions under §0.7 for every cell.
- **OCP statistics.** In each local, global and joint OCP cell at 3.3 V,
  use the tier's typical parts and package, nominal divider at each setpoint,
  and frozen trim for that die. Run the §0.4 current-limit ramp with
  the same §0.2 L_inc(I) curve on the enabled die and its paired control.
  For each tier, cell, setpoint and extraction style, grade the
  series-inductor current sampled at the unblanked sense crossing and both
  endpoints of its enabled full-cohort mean ± 3σ in amperes against the
  trip window (0.55–1.40 A for target, 0.90–2.20 A for stretch).
  Apply the cohort uncertainty and failure checks below to both endpoints
  and to the joint window, keeping unresolved trips in the required cohort.
  Keep the paired controls separate and retain the upstream delay origin
  and the inductor peak.
- Verify variation separately for `tt_mm`, `ss_mm`, `ff_mm`, `sf_mm`, `fs_mm`, `mc` and both
  sources of variation in the joint ensemble. Before sampling, list the
  instances and parameter families each metric relies on for each source
  of variation. Record a fingerprint of those sampled parameters or
  variation-sensitive witnesses covering the listed families. For `FSW`
  and `TRIM-F`, include the oscillator's timing resistors and capacitors
  separately, using their sampled values or effective resistance and
  capacitance at fixed conditions. A fixed-bias FET current can witness
  device variation. For each required source and family, verify spread
  above the documented numerical repeatability tolerance with that source
  enabled and reproducibility when it is disabled with other sources
  held fixed. Evaluate circuit witnesses at identical bias and temperature.
  Require the combined fingerprint or witness values to distinguish each
  enabled seed and repeat across all-disabled seeds. If the measurements
  cannot distinguish the enabled draws at that tolerance, add witness
  values or inspect the sampled parameters. Reject repeated draws. If a
  variation source required by a metric is absent or cannot be verified
  for a listed parameter family, leave that metric open until the model
  covers it or a decision record justifies treating that family as fixed.
- Sample each die once. Keep the expanded parameters fixed through trim,
  temperature and supply changes, or reload the frozen sampled parameters.
  Verify the same fingerprint at each condition or, when using a circuit
  witness, run it on the same loaded die at the fixed witness conditions
  before calibration and again after each grading condition. Its value
  must repeat within the documented tolerance. If a replay is needed, set
  the seed before the netlist is loaded and verify the draw. A matching seed
  alone does not establish that the draw was retained.
- Every mean ± 3σ grade in this plan applies only to the declared, sampled
  cohort. Here σ denotes its sample standard deviation s (denominator N − 1).
  Report N, the sample mean and s. A population mean ± 3σ claim stays open
  until a separate analysis bounds sampling uncertainty in the endpoint.
- For `VACC`, include the reference, its on-chip 0.600 V tap and the error
  amplifier at that input common mode. Archive the netlist revision, seeds,
  enabled and disabled-control samples, variation witnesses and per-cell
  statistics.

**Numerical decisions for accuracy and frequency.** Use the last three
matched timestep resolutions specified below. Bound each individual metric
under §0.4, including the input intervals specified below. Use the finest
x ± u and require agreement on the individual limit at all three resolutions.
An interval wholly inside an inclusive limit passes. An interval wholly
beyond one limit fails. Refine an interval that straddles a limit.

**Numerical uncertainty of sampled-cohort endpoints.** This rule covers
accuracy, frequency, the two transient `LOOP` margins, both `OCP` trip-current
endpoints, every `DT` statistic (minimum and maximum dead time, overlap
duration, through-charge and the high-duty low-side on-time) and the AC `LOOP`
phase-margin, crossover and reciprocal gain-margin statistics. For each
timestep-derived input xᵢ, use a supported bound uᵢ on the error of that
die's finest value under §0.4, including remaining settling error wherever
the input depends on a settled value. If its interval is asymmetric, use the
greater distance from xᵢ to either endpoint. For `DT` and `OCP`, match the
same commanded events on all refinements. For a per-die minimum, take the
smallest lower endpoint and the smallest upper endpoint across events.
For a per-die maximum other than through-charge, take the largest of each.
For the AC statistics use the width of the contact bracket propagated to
the die's quantity.

For **maximum through-charge**, carry both DR §3.1 current bounds
through the §0.4 excess-charge integrals and joint event allocation.
Use the resulting interval [Lᵢ, Hᵢ] for each die's maximum over required
transfers in the graded direction at each matched resolution. For a
single required edge with [0, 300] pC as in the shared-drain example,
the die contributes [0, 300] pC to that direction. This charge interval
takes precedence over the individual-edge endpoint rule. Include the
§0.4 numerical error bounds in the allocation constraints. When every
interval at all three matched resolutions is finite, use each midpoint
as xᵢ and half-width as uᵢ in the cohort widening below. Preserve any
established individual, directional or whole-die failure.

For example, suppose two transfers in the same direction share exactly
502 pC on one die, with no other contributors, charge or uncertainty.
Either transfer can carry zero. An equal split minimizes their maximum
at 251 pC, and assigning all the charge to one transfer maximizes it at
502 pC. The direction fails the 250 pC limit. Its input to the cohort
mean + 3s calculation is [251, 502] pC (xᵢ = 376.5 pC, uᵢ = 125.5 pC).

For the cohort widening, recompute the mean and sample standard deviation s
at each resolution over the identical declared membership. This calculation
requires a finite error bound for every required member. Apply the
cohort failure check below before leaving any required statistic open,
including when a bound is missing or the widened interval straddles a limit.
Widen each finest mean ± 3s endpoint by mean(u) +
3√(Σu²/(N − 1)) on either side. The first term bounds the change in mean.
The second bounds the change in 3s because subtracting the mean cannot
increase the Euclidean norm of the error vector. Require the widened
endpoint and all three estimates to give the same decision against its
applicable limit. For AC `LOOP`, use the widened endpoint for the direct
limit comparison and the contact intervals for the cohort failure check
below. The averaged model has no timestep ladder.
For an ambiguous individual or cohort decision, halve the timestep again
or refine the AC contact brackets, as applicable. Extend any run whose
remaining settling error limits the decision. This widening covers
measurement uncertainty for the same frozen dies. Even with exact
measurements, another independent cohort can give a different mean and s.
Archive the steps, raw measurements, uncertainty intervals and
dispositions (§0.7). Retain independently resolved failures.

**Proven cohort failures with unresolved measurements.** For every required
full-cohort statistic, retain the same declared dies or pairs at each
matched resolution. Use each member's supported interval, including
settling and numerical uncertainty. Leave any unsupported side unbounded.
For maximum through-charge, use the directional joint intervals above,
including [0, +∞] when only nonnegativity is known. Apply this test to a
conditional statistic once its full-cohort applicability is established.

Let x be any completion of these intervals, with sample mean m and sample
standard deviation s. For an inclusive lower limit a, a certified positive
lower bound on the minimum of a − m + 3s establishes failure of the lower
endpoint. For an inclusive upper limit b, use m + 3s − b. For a strict
lower limit (positive low-side on-time), a certified bound of zero also
establishes failure. When both inclusive limits apply to the same quantity,
take the minimum of max(a − m + 3s, m + 3s − b) over the **same** x. A
certified positive lower bound proves failure of the window even if the
failing endpoint remains unidentified. For a joint grade on several
quantities with inclusive limits, minimize the maximum of their signed
excesses over one common completion, preserving supported relationships
between the inputs. These objectives are convex because s is the
Euclidean norm of the mean-centered values divided by √(N − 1). Use a
certified solver bound or a direct inequality and account for rounding
and solver error.

Require proof at all three matched resolutions for timestep-derived
statistics and from the contact intervals for AC `LOOP`. Record the
intervals, certificate and disposition at each required resolution. Fail
the cohort when the proof rules out every passing completion. Keep
unresolved individual grades and unresolved endpoints open, and retain
any independently established endpoint grade. An inconclusive proof leaves
the unresolved cohort grade open. The requirements for a cohort pass
still apply.

For example, each of 149 disjoint pairs with exact values p and q
contributes at least (q − p)²/2 to the sum of squared deviations about
any mean. With N = 300, the following inputs at every matched resolution
give three certificates.

- **Target OCP.** Pairs at 0.60 and 1.35 A, with two unresolved trips,
  give 6s ≥ 6√(149 × 0.75² / (2 × 299)) A ≈ 2.2462 A. The allowed
  0.55–1.40 A window is 0.85 A wide, so the cohort fails. This span
  certificate alone leaves both endpoint grades open.
- **Target maximum dead time.** Pairs at 4 and 18 ns, one further die at
  4 ns and one die in [0, 200] ns give m ≥ 10.94 ns and
  3s ≥ 3√(149 × 14² / (2 × 299)) ns ≈ 20.9649 ns. Their sum exceeds
  31.90 ns, so the upper endpoint fails the 20 ns limit.
- **Directional maximum through-charge.** Pairs at 10 and 210 pC, one
  further die at 10 pC and one die in [0, +∞] pC have a nonnegative
  mean and 3s ≥ 3√(149 × 200² / (2 × 299)) pC, above 299 pC. The
  upper endpoint fails the inclusive 250 pC limit.

For an AC phase-margin example, take 150 dies at 50° and 150 in [56°, 60°].
Every individual meets 45°. With the bracket width as u, the widened
mean − 3s interval is about [31.48°, 52.48°]. Let h be the mean of the
second group. The full mean is (50° + h)/2 and the between-group
variation alone gives s ≥ (h − 50°)/2. Thus mean − 3s ≤ 100° − h ≤ 44°
for every completion. The lower endpoint fails.

**Feedback-divider accuracy (both tiers).** The external divider contributes
at most ±0.20 % to VOUT through the feedback gain 1 + R1/R2. Keep R2 (FB to
the output capacitor's board-side GND return) at 600 kΩ and set R1
(output capacitor's positive terminal to FB) as follows.

| Setpoint | R1 at −0.20 % gain | Nominal R1 | R1 at +0.20 % gain |
|---|---:|---:|---:|
| 1.0 V | 398 kΩ | 400 kΩ | 402 kΩ |
| 1.8 V | 1196.4 kΩ | 1200 kΩ | 1203.6 kΩ |
| 2.5 V | 1895 kΩ | 1900 kΩ | 1905 kΩ |

These are the absolute resistor pairs used to grade the external gain
envelope. At the nominal 1.8 V values, R1 ∥ R2 = 400 kΩ, giving a 200 ns
time constant with the §0.3 0.5 pF FB pad shunt before additional
parasitics. Scaling both resistors by the same factor preserves the
divider ratio and changes the time constant, divider current and
voltage error due to FB input current. To extend a fixture result to
selected parts, show that the external gain stays within ±0.20 % over
part tolerances and temperature. Bound the additional effects of both
absolute resistances, including FB loading and the pad response, within
the available margins for the affected grades. Alternatively, replay
the affected grades with the selected parts over their resistance
ranges. Keep physical-divider coverage open until one of these checks
establishes it.

Allocate ±0.199 % to the loaded on-chip tap ratio relative to its nominal
1/2. The product of the external gain and tap factors then stays within
the combined ±0.4 % allocation (DR §5.1).

Grade both endpoints at every required deterministic or statistical
`VACC` point, including each die and its controls, with zero injected
reference offset and with the reference trim state prescribed below.
In the §0.4 settled window, measure mean VOUT across the external output
capacitor, from its positive terminal to its board-side GND return. Grade
mean VOUT / setpoint − 1 against the tier's full output-accuracy limit.
In the same window, measure both the on-chip tap (Vtap) and raw bandgap
output (Vraw) relative to die GND. Grade 2 × mean(Vtap) / mean(Vraw) − 1
against the tap allocation.
Form separate distributions of each quantity by cell, setpoint, load,
fixture and divider endpoint. Keep the chip variation and trim codes
fixed between the two endpoint runs.

Label every `VACC` pass with the grid it actually covers, in both tiers.
A deterministic pass is a pass **on the tested VIN, temperature and load
grid** (C-full points and the tabulated loads). A sampled (local, global or
joint) pass is a pass only on its own sampled cells: VIN 3.3 V, the tier's
all-typical fixture, the cell's temperature and the tabulated loads. It
says nothing about the other VIN values or fixtures.

Report the tested loads and their individual and applicable statistical
`VACC` grades in each tier. A continuous-range `VACC` pass over VIN,
temperature and load requires evidence that bounds the settled output
error within the tier's limit over every interval between tested VIN,
temperature and load points, under the prescribed conditions including
both modes and their transitions. Until then continuous-range coverage
stays open. Preserve a resolved failure anywhere in the specified range.
The separate ±5 % `MODE` sweep cannot establish those bounds. For
example, at a 1.8 V setpoint, a settled curve with linear segments from
1.800 V at 50 mA to 1.872 V at 75 mA and back to 1.800 V at 100 mA, flat
elsewhere, passes the accuracy limit at both tiers' tabulated loads. Its
4 % excursion fails the continuous-range grade in both tiers. The same
interval argument applies to line and temperature: a curve that reaches
1.872 V at VIN = 4.0 V and returns to 1.800 V at the adjacent tested
voltages passes the grid and exceeds ±3 % and ±2 % between them.

At **each** divider endpoint, on deterministic points, enabled dies and
controls, integrate VOUT, Vtap and Vraw by trapezoids on accepted solver points
over the same final 20 settled PWM cycle indices or 20 complete PFM
burst intervals including idle time. Divide each integral by the actual
elapsed time on that trace. Match the interval boundaries by event index,
interpolating their endpoints. Start at T/200 with §0.4 switching-edge
refinement and halve both steps over the complete windows. Confirm settling
and the same mode at each resolution. On two successive halvings require
each voltage mean to change by ≤ 0.01 % of its nominal value (setpoint,
0.600 V and 1.200 V respectively). Recompute both fractional errors at
each step. Bound each finest voltage mean for both timestep and remaining
settling error under §0.4, including Vtap and Vraw. Divide the VOUT
interval by the positive setpoint and subtract one for the output error.
For the tap error propagate the Vtap and Vraw intervals through
2 × mean(Vtap) / mean(Vraw) − 1 using opposite endpoints, after verifying
the Vraw lower endpoint is positive. For each metric apply the numerical
decision rule above to the individual limits and each required ±3s bound.

**Loop mismatch fixtures (both tiers).** In each of the nine local
mismatch cells at 3.3 V, use each tier's all-typical fixture with the
nominal divider for each of the three VOUT setpoints. Use P-T or P-S at
nominal L and typical DCR (2.2 µH / 100 mΩ or 1.0 µH / 60 mΩ), output
C/ESR of 8 µF / 3 mΩ, and input C/ESR of 4.7 µF / 3 mΩ. Retain the
remaining §0.2 parasitics and feed and use the §0.3 typical package
(0.10 Ω and 2.0 nH per wire). Use these same parts and sampled device
parameters in the averaged and switched models of each die. Use the
die's frozen oscillator trim and the tier's reference-trim rule.

At each load (95 % or 100 % of rated), apply the §0.4 contact and pole
checks to each die. For each tier, cell, setpoint, load and extraction style,
use one minimum phase margin, one lowest crossover and one highest crossover
per enabled die. Compare the lower 3σ endpoints of the first two quantities
with their lower limits and the upper 3σ endpoint of the highest crossover
with the upper band edge. Widen each sample endpoint using the propagated
contact-bracket widths as u.

For gain margin, use **one reciprocal linear gain margin** q per die for
the cohort statistic. It is the largest |L| at a negative-real contact,
or zero if complete coverage proves there are none. Thus 10 dB gives
q = 10^(−10/20) ≈ 0.31623, 20 dB gives 0.1 and +∞ gives 0. Use this
scale for finite, mixed and entirely unbounded cohorts. A pass requires
each q and the upper end of the widened mean(q) + 3 × sample standard
deviation(q) endpoint to be ≤ 10^(−10/20), with q's bracket as u.
Report individual dB margins, finite and unbounded counts, and the
statistic on q. A verified individual failure of the 10 dB limit (a contact whose q lower bound strictly exceeds 10^(−10/20)) is recorded as that die's failure even if the search is incomplete; the cohort check is separate and may still pass. A contact with q exactly 10^(−10/20) meets the limit, so it is not a failure by itself. An incomplete search otherwise leaves the individual grade ungraded.
For phase margin, both crossover endpoints and reciprocal gain margin,
apply the cohort failure check above to the supported contact intervals
before leaving any endpoint or joint AC grade open. This includes a
widened interval that straddles its limit or cannot be computed. Record
proven failures and leave any unresolved grades open (§0.7). Keep
disabled controls separate.

For the transient comparison, group enabled dies by tier, cell, setpoint,
step direction, trigger and extraction style. Grade peak deviation and
recovery time separately. Apply §0.4 to each die's margin M for that
metric, retaining independently established equalities as zero. If a
switched entry is unconfirmed after a proven deadline failure, keep that
die in the cohort and use its one-sided recovery margin interval in the
cohort failure check at each matched resolution, treating the upper
end of that interval as excluded. If every die's M is strictly
negative, every completion has mean(M) − 3s(M) ≤ mean(M) < 0, so the cohort
fails even when the supremum of the bound equals zero. As for a
strict limit, a certified bound of zero on the unattainable side
establishes failure; do not leave a proven failure open because the
closed-interval supremum equals the limit. The individual failure stands
while the cohort decision uses its own bound.
With finite bounds for all dies, compute B = mean(M) − 3s(M) at each of the last three matched
refinement levels on the same frozen dies. Use each die's supported §0.4
margin error bound as its u in the widening of B. Compare before rounding.
Pass the cohort bound if all three B values and the lower end of the
widened finest interval are ≥ 0. Fail it if all three B values and the
upper end are negative. If the finite-bound calculation is unavailable
or inconclusive, apply the cohort failure check above. If the decision
is still ambiguous, refine the whole cohort together, even when every
individual margin passes.
Record unresolved grades under §0.7. Preserve resolved individual
failures, including `MODE`.
The paired all-disabled controls validate sampling. The 145 deterministic
fixtures still apply under §0.2.

**Reference trim (stretch `VACC`).** Calibrate once per deterministic
process section or sampled die, including each paired control independently,
before oscillator trim. At 27 °C and board-side VIN 3.3 V use the typical
P-S parts and package, nominal 1.8 V feedback divider, 500 mA load and the
oscillator's default code. Keep the internal regulator, 2:1 tap, error
amplifier and feedback loop connected, with zero injected reference offset.
For each legal reference code measure the settled mean **raw bandgap output**
relative to die GND with a high-impedance probe. Use the §0.4 settled window
in the observed mode. The 1.200 V bandgap output is upstream of the tap,
so the tap, external divider and amplifier errors remain in the `VACC` grade.

For every candidate repeat the raw-output mean measurement using the
integration, matched settled windows and two timestep halvings specified
for Vraw at the divider endpoints above. Keep the die, code, fixture and
startup history fixed on each replay. Require both mean changes to be
≤ 0.01 % of 1.200 V (120 µV). Bound the finest unrounded mean m with
its supported §0.4 uncertainty u. Bracket the absolute error e = |m − 1.200 V|
by [max(0, e − u), e + u]. Record each code's means, error interval and
whether the sweep brackets 1.200 V.

Select a unique winner only if it minimizes the error at all three
resolutions and its upper error bound is below every competitor's lower
bound. Use the lowest numeric code among tied minima only when their
equality is independently established and their error intervals are
separated from every higher error. Apply the same selection at
saturation. Continue halving while the ordering is ambiguous. If it
remains unresolved, record the candidates and leave calibration and
dependent grades ungraded. Retain the die or control in the §0.7 counts.
Freeze the resolved code through oscillator calibration and all subsequent
temperatures, supplies, loads, setpoints and divider-ratio endpoints on
that die. Grade `VACC` from settled closed-loop VOUT with that code. Report reference
allocation misses separately. A missing trim implementation or incomplete
calibration leaves stretch `VACC` ungraded. Target uses the untrimmed
reference throughout.

**Frequency trim (both tiers).** Calibrate at 27 °C and VIN 3.3 V once
per deterministic process section, sampled die or paired control. For
each legal code, measure the SW fundamental over ≥ 100 consecutive
settled PWM periods after establishing a one-cycle SW repeat for that code
under §0.4. If any required code lacks a qualified fundamental, record
its mode disposition and leave the trim selection and dependent grades
open. Minimize the absolute difference from the tier's nominal frequency
using the unrounded measurements. Choose
the lowest numeric code among resolved equal minima.

Repeat with halved timesteps over the same period indices. Bound each
code's frequency using the crossing-time intervals under “Frequency
measurement on replay” below. Propagate that interval through the
absolute difference from nominal and apply §0.4 to the resulting error.
Accept a unique winner when its upper error bound is below every other
code's lower bound and the same code wins at all three resolutions.
Apply the tie rule only to independently established equal minima whose
error intervals are separated from all higher errors.
Continue refining an ambiguous ordering. If it stays unresolved, record
the candidate codes and errors and leave the calibration and its dependent
grades ungraded under §0.7.

Use VOUT 1.8 V and rated load (250 or 500 mA). Connect an ideal 3.3 V
source directly across the board-side VIN and GND pins (0 Ω series)
for every calibration code, including each paired control. Use
the tier's typical passive parts and package from the loop mismatch fixture
with this direct feed. Use nominal L and typical DCR (2.2 µH / 100 mΩ or
1.0 µH / 60 mΩ), output C/ESR 8 µF / 3 mΩ, input C/ESR 4.7 µF / 3 mΩ
and VDDC 1.0 µF / 10 mΩ. Retain that code and, for Monte Carlo, the same
sampled device-parameter draw at every test temperature and VIN. Use the same
seed list at all three temperatures within each local-mismatch MOS corner.

**Trim span and resolution.** On each calibration sweep, grade the
attainable frequencies separately from the choice of the closest code.
Let f₀ be the tier nominal. Sort all legal codes by *attained frequency*
from low to high, retaining their numeric codes in the record. Equal
frequencies give one setting. Apply all three limits on each sweep.

- The lowest frequency must be ≤ 0.70 f₀ and the highest ≥ 1.30 f₀
  (1.40 and 2.60 MHz for P-T, 2.80 and 5.20 MHz for P-S).
- At least 32 distinct frequencies must give at least 31 positive steps.
- Across the full sweep, every gap between adjacent settings must be
  ≤ 0.02 f₀ (40 kHz P-T, 80 kHz P-S). A target gap from 1.40 to
  1.44 MHz meets the limit exactly.

At each of the three resolutions, bound the sorted frequencies even if
two codes could trade places. Sort all lower endpoints to obtain L₁…Lₙ
and all upper endpoints to obtain H₁…Hₙ. The i-th smallest frequency
then lies in [Lᵢ, Hᵢ]. Use the first and last intervals to grade the
span. Each adjacent gap lies between max(0, Lᵢ₊₁ − Hᵢ) and Hᵢ₊₁ − Lᵢ.
Take the largest lower and upper bounds for the maximum gap. The number
of gaps with a positive lower bound is a lower bound on step count, and
the number with a positive upper bound is an upper bound. A proven tie
contributes zero steps. Tighter joint bounds may resolve overlapping
intervals. Apply the §0.5 numerical decision rule to each limit. Refine
an ambiguous result and leave it open if the evidence still admits both
outcomes. For example, if an adjacent target gap lies in [39, 41] kHz,
its 40 kHz limit remains unresolved.

Record each code and its frequency interval, both span endpoints, the
step count and the largest gap with their bounds. For an unmeasured
code include every possible placement before using a partial sweep to
prove an outcome. Retain any established failure even if selection of
the closest code is unresolved.

- **Deterministic C-rc:** Per tier, calibrate once for each of the 12 `.lib`
  sections listed in §0.1 at 27 °C and VIN 3.3 V. These 12 calibration
  runs are separate from the 72 grading points within each extraction
  style at post-layout. Record the section and
  selected code, and use that code for all six temperature and supply
  combinations of that section. Keep the C-full calibrations separate.
- **Deterministic C-skew:** Per tier, calibrate once for each of the 7 C-skew
  sections of §0.1 at 27 °C and VIN 3.3 V by the same procedure, and use that
  code for the three temperatures of the section at VIN 3.0 V. Record the
  section and code. These 7 calibrations are separate from the 12 C-rc and
  the C-full calibrations.
- **Monte Carlo calibration.** At calibration, measure the SW
  fundamental over ≥ 100 consecutive settled PWM periods per §0.4 for
  the enabled die and each paired control. Pair local-mismatch and global
  runs with their same-seed all-disabled control. For joint residual
  mismatch use the process-matched control defined above, and retain the
  joint all-disabled control for the variation check.
  For each, record the default-code frequency and the span, step count and
  largest gap from the calibration sweep. Freeze the code selected by the
  common frequency-trim rule above. Record
  the calibration error against the ±2 % trim allocation.

**Frequency replays at the supply endpoints.** For each 3.3 V local or
joint mismatch cell, replay the same enabled dies and their corresponding
controls at 3.0 V and 5.5 V, at the same temperature and setpoints as the 3.3 V
frequency grade. The 3.3 V grading tuple for each tier is the typical
fixture of the frequency trim above, the only tuple used for post-trim
`FSW` and `TRIM-F` Monte Carlo grades. Reuse that tuple at both VIN
endpoints. Clamp the board-side VIN pin to each specified voltage with the
same 0 Ω feed for the enabled die and every control, including the load
search for each CCM bracket. Record the feed and tuple with each measured
bracket and statistic. Freeze their individual
codes and sample draws. Use the ordinary regulation setpoints and zero
reference offset. The 3.0 V high-duty `DT` runs use a separate stimulus.

**Post-trim loads and populations.** At each frequency cell and for each
setpoint and fixture, find the enabled and control CCM brackets separately
with the codes frozen. Use the same VIN, temperature, setpoint, fixture
and load for the two frequency traces in each drift calculation. Apply
§0.4 to each trace and report the grades at the tested loads. Keep
coverage between those loads open for both total error and paired drift.

1. **Rated load** requires CCM in both traces for every attempted die.
   Compute a fixed-load distribution over the enabled dies and, for local
   and joint mismatch, over the pairs for the residual mismatch metric.
2. **Tabulated loads below rated** are the tier's `VACC` loads. Require
   CCM and grade total frequency error at every load at or above the
   enabled die's upper endpoint. When the load also reaches the control's
   upper endpoint, require a CCM control measurement and grade paired drift
   in the local and joint mismatch cells. For each metric, grade a
   fixed-load distribution if the load is required for the full cohort.
   A load below the relevant upper endpoint is inapplicable for that die
   or pair. If a load is inapplicable for part of the cohort, report the
   applicable measurements and individual grades as a subset under §0.7.
   The fixed-load 3σ statistic then does not apply. A missing
   bracket leaves applicability unresolved unless the other trace already
   establishes inapplicability for that pair. An unresolved entry stays
   ungraded. If this leaves full-cohort applicability unresolved, keep the
   statistic open. If full-cohort applicability is established, apply the
   cohort failure check before leaving the statistic open.
3. **CCM endpoints** give separate distributions for total and paired
   error. For total frequency error, take one value per enabled die at
   its own upper endpoint. For local and joint residual mismatch, measure
   both traces at the **higher of the two upper endpoints** and take one
   drift difference per pair.
   This common load can vary across pairs. Both traces must show CCM
   there. Either missing bracket leaves the paired endpoint ungraded.

Calculate total `FSW` error as (f_SW − f_nominal) / f_nominal and grade it
against ±15 %. For residual mismatch, subtract each run's own rated-load
calibration frequency from its frequency at the common cell load. Subtract
the control's change from the enabled die's change, divide by the tier's
nominal frequency, and grade against ±1 %. Apply this calculation
separately at 3.0, 3.3 and 5.5 V for the local and joint pairs, always
using the original 27 °C / 3.3 V calibration frequencies. Apply mean ± 3σ
separately to each required distribution and report the calibration
errors separately.

**Frequency measurement on replay.** At every required deterministic
and sampled load, freeze the code, draw and stimulus. Starting at T/200,
refine the background step and the §0.4 edge windows at the SW crossings
together. Use the same ≥ 100 consecutive period indices at each resolution,
with homologous indices in the two traces of a pair. Interpolate the
first rising half-local-supply crossing on each commanded pulse, retain
all crossing times and check the CCM and PWM trace criteria at each
resolution. Establish the §0.4 one-cycle SW repeat separately for each
trace before using f = period count / (last time − first time) in its
own clock. Repeat for each member's selected-code, rated-load calibration
record when its frequency enters the drift calculation.

On two consecutive halvings require each boundary crossing time to change
by ≤ 0.1 ns and each resulting frequency by ≤ 0.01 % of nominal. Bound
each timestamp under §0.4. For elapsed time subtract the latest possible
first crossing from the earliest last crossing for its lower endpoint,
and the earliest first from the latest last for its upper endpoint.
Require a strictly positive lower duration before inverting the interval.
Multiply the result by the period count to bound the frequency.
Propagate these intervals through the total error and the **four**
frequency terms in the paired drift, adding
the absolute error contributions conservatively. Apply the numerical
decision rule above to both errors, their individual ±15 % or ±1 % limits
and their required full-cohort 3σ endpoints. Report enabled and control
edge indices, times, frequencies and calibration values. An unresolved
control can leave paired drift open while enabled total error is graded.

Before sampling, list the fixed loads, the two endpoint rules and the
attempted seed list for each cell. At each load and endpoint statistic
report counts of graded-pass, graded-fail, ungraded and inapplicable dies
or pairs against the full attempted list. Report the demonstrated-pass
fraction for the entire cohort and the yield for applicable members
under §0.7. Keep dies and pairs in separate counts. Missing calibration or a missing
required PWM window counts as ungraded for the affected frequency metric
and stays in the attempted count. Keep a valid enabled-die grade even if
its paired measurement is ungraded. Record a demonstrated enabled-die
mode failure separately per §0.7. A missing or out-of-mode control window
leaves the paired metric ungraded even when both brackets predict CCM.

For P-T at 3.3 V in, 1.8 V out and 2.2 µH, the ideal +1 mA
valley loads at 2.04 MHz and 1.96 MHz are 92.152 and 95.873 mA. If the
measured upper endpoints are 93 mA for the enabled die and 96 mA for its
control, grade the enabled endpoint at 93 mA. The control can skip there.
Use 96 mA for both traces in the paired endpoint calculation, and also
test both traces at 100 and 250 mA. If a required control window is missing,
keep that pair in the attempted count and leave the affected paired value
ungraded.

### 0.6 Signed device voltages (`VABS`, both tiers)

Grade the inclusive −1.0 to +6.5 V switch-node window on
V(die-side SW pad, die-side power GND pad). Both probe nodes are at the
die ends of their §0.3 package wire banks, including in the extracted
fixture. Keep the board-side pins distinct and record both probe node
names, the signed minimum and maximum, their times, and their §0.4
numerical intervals. The device-terminal checks below use each instance's
own terminals.

Use the drawn terminals, with VDS = VD − VS, VGS = VG − VS and VBS = VB − VS.
Save the local drain, gate, body and source traces at every instance,
including the drivers, level shifters and core. Save the actual connected
node waveform for a tied terminal as well. Record each pair's signed minimum
and maximum, time of occurrence and §0.4 numerical interval for each
extremum. Compare the minimum interval to the lower limit and the maximum
interval to the upper limit of the documented SPICE operating range below.
A missing body trace leaves the VBS check ungraded.
[SkyWater device tables](https://github.com/google/skywater-pdk/tree/7198cf647113f56041e02abf3eb623692820c5e1/docs/rules/device-details)

| Device in `sky130_fd_pr` | VDS (V) | VGS (V) | VBS (V) |
|---|---|---|---|
| `nfet_g5v0d10v5` | 0 … +11 | 0 … +5.5 | −5.5 … 0 |
| `pfet_g5v0d10v5` | −11 … 0 | −5.5 … 0 | 0 … +5.5 |
| `nfet_01v8` | 0 … +1.95 | 0 … +1.95 | −1.95 … +0.30 |
| `pfet_01v8` | −1.95 … 0 | −1.95 … 0 | −0.10 … +1.95 |

The [smoke stress helper](../sim/harness/stressmeas.py) screens the largest
magnitudes of VGS, VGD and VDS. Its VGD threshold is a smoke screening
threshold. The signed device ranges above govern `VABS`, including body bias.

Flag every excursion. For a power switch whose VDS reverses, record peak
signed voltage, duration, gate state, channel current and junction current.
With positive inductor current the enhanced LS NMOS freewheels source to drain
(VDS ≈ −IL × R_on) for the LS on-time. During dead time the gate is off and
the body diode can carry IL. Grade that diode interval against the tier's
maximum dead time and the commutating inductor current. Check the HS PMOS
for positive VDS whenever SW rises above its local VIN source. For either
switch, reverse operation needs separate device data or a model qualified
for the observed polarity, current, bias, duration and temperature. Keep
`VABS` open wherever that evidence is missing. The SW limits and all VGS/VBS
assertions still apply during these intervals.

### 0.7 Disposition of required points and dies

Record a demonstrated limit or mode violation as a failure of the affected
row. A dependent quantity can still be ungraded. For example, continuous
PWM at 0.90 × I_ZC fails `MODE` and leaves `VRIP-PFM` ungraded. Confirmed
skipping at a required CCM point fails `MODE` and leaves the dependent
PWM frequency or ripple ungraded. A confirmed multi-cycle orbit at a required
period-one PWM point fails `MODE` for that point or sampled die and
leaves dependent settled-PWM measurements ungraded (§0.4). An odd/even
split with unresolved persistence leaves both checks open. A resolved loss
of CCM during a required `LOOP` step also fails `MODE` and leaves the model
comparison ungraded, including on a sampled die. With CCM confirmed,
a resolved switched excursion strictly outside the band at or after the
`LOOP` recovery deadline fails recovery even when final entry is
unconfirmed (§0.4). Likewise, a settled,
edge-converged high-duty trace at the prescribed output and load that
shows a cycle without positive low-side on-time fails `DT` (§0.5).
A resolved joint charge violation fails `DT` at the point or on the
sampled die even when the individual offending edge is unknown
(§§0.4–0.5). Missing or inconclusive evidence leaves the affected check
ungraded.
A converged soft start that stays below 90 % through its resolved deadline
fails `SS` timing even when a later crossing has yet to be observed (§0.4).
A resolved powered lockout through VIN 2.8 V on a complete up leg fails
the C-full `UVLO` rising threshold. For observed `UVLO` transitions, grade
the rising threshold and hysteresis separately using the first and
sustained releases, first down-leg trip and re-entry rules in §0.4.
A resolved re-entry fails hysteresis even when its width is unavailable.
If the 5.5 V hold expires, preserve any resolved rising grade or re-entry
failure and report the falling threshold and width as unavailable.
Require a resolved comparison with the `IQ-SD` bound at graded points and numerical
convergence at report-only points (§0.4). A resolved
out-of-band excursion of the 20 MHz-filtered trace at or after the `TRAN`
or `TRAN-LINE` deadline fails recovery timing even if final entry is
unobserved. Keep the independent, unfiltered peak grade.

- Before a run, list every required point (corner × VIN × load × setpoint
  × fixture endpoint) and every attempted die for the row. Report the count
  of each by disposition: graded-pass, graded-fail, or ungraded with the
  failed condition. For conditional frequency loads and individual
  dead-time directions, report inapplicable entries separately under §0.5.
- A row **fails** if any required individual grade or required statistical
  bound fails. Otherwise the row stays **open** if any required measurement
  is ungraded, applicability is unresolved, a required model is missing, or
  a mandatory full-cohort statistic has fewer than **300 graded dies**
  (300 graded pairs for a paired metric). To pass, grade every attempted
  member of a mandatory distribution, even when more than 300 are attempted.
  Apply mean ± 3σ to the complete distribution. Under §0.5 a proven
  cohort failure fails the row even when individual grades or the
  identity of the failing endpoint are unresolved. The rated-load
  and endpoint frequency statistics and the required `VACC` and `LOOP`
  distributions in §0.5 are mandatory in each applicable cell.
  A row passes once all its required individual and statistical grades pass.
  For continuous-range `VACC`, this includes the evidence between tested VIN,
  temperature and load points required by §0.5. Report the tested-grid result,
  labelled as such, when continuous-range coverage remains open.
- At a conditional tabulated frequency load or for a dead-time direction,
  determine applicability per die or pair using §0.5. If all members
  are applicable, the full-cohort rule applies. If any member is known
  to be inapplicable, grade each applicable member individually and mark
  the full-cohort statistic N/A. An applicable failure fails the row.
  An unresolved member keeps it open in the absence of a failure.
- Report the **fraction of the cohort with a demonstrated pass** as
  graded-pass / all attempted. Within that same load and metric, report
  **conditional yield** as graded-pass / applicable once applicability and
  required grades are resolved. With zero applicable members, report N/A.
  While any bracket or required grade is unresolved, report conditional
  yield as pending and show the counts of confirmed applicable, confirmed
  inapplicable and unknown applicability. An applicable die with a missing
  trace counts as applicable and ungraded. Retain the fixture or convergence
  reason for every ungraded entry.
- For example, at a conditional 100 mA load, 299 passes and one confirmed
  inapplicable die give a demonstrated-pass fraction of 299/300 (99.67 %)
  and conditional yield of 299/299 (100 %). If all 300 are inapplicable,
  report 0/300 demonstrated passes and conditional yield N/A. Neither case
  requires a fixed-load 3σ statistic, and all other required grades still
  apply. For LS-to-HS dead time at 0 mA, 299 valid single-pulse dies and
  one die with passing LS-to-HS transfers give 1/300 demonstrated passes
  and 1/1 conditional yield, with no full-cohort statistic for that
  direction. A missing waveform on one of those dies cannot establish
  inapplicability.
- **Uncertainty of the pass fractions.** Report each denominator and
  its own exact one-sided 95 % Clopper-Pearson lower bound, separately
  per sampling cell, operating point, metric, extraction style and tier.
  For the probability of demonstrating a pass, use all attempted
  independent draws as n. Inapplicable and ungraded draws contribute
  to n and have no demonstrated pass. For conditional yield, use the applicable
  independent draws as n once their grades and the cohort's applicability
  are resolved. A pending or N/A conditional yield has no bound. Count
  one draw per die or per pair, according to the metric.

  For k passes in n draws, the lower bound is zero for k = 0 and n > 0.
  For k > 0 the bound is the probability p that solves P(X ≥ k) = 0.05
  for X binomial with n trials and success probability p.
  When k = n this is 0.05^(1/n), giving 5.0 % for 1/1 and 99.01 % for
  300/300. In the 299-pass example above, the demonstrated-pass bound
  is 98.43 % for 299/300 and the conditional-yield bound is 99.00 %
  for 299/299. These confidence bounds apply only to pass probabilities.
  Record the separate mean ± 3s verdict as a sampled-cohort result even
  when all attempted dies pass. A conditional population-yield claim
  requires at least 300 applicable graded draws. A smaller applicable cohort keeps its
  observed fraction and bound and leaves that claim open.
- Retry an ungraded die with its original frozen draw. Retain its run
  history and count the die once. Additional draws cannot replace missing
  members of the declared cohort.

## 1. Target tier

VIN 3.0–5.5 V, VOUT 1.8 V, 0–250 mA, 2 MHz, external parts **P-T**, package
§0.3 with 2 wires per power net.

| ID | Parameter | Min | Typ | Max | Grading condition | Corner set | External parts | Status |
|---|---|---|---|---|---|---|---|---|
| `VIN` | Input voltage (operating) | 3.0 V | 3.3 V, 5.0 V (two nominal rails) | 5.5 V | DC across the board-side VIN and GND package pins (§0.2); all other rows hold across this range. The README prose is aligned with this proposed range (decision record §2) | C-full (it *is* the line axis) | P-T | Proposed ([15](decision-records/DR-0001-target-spec.md#residual-15), [16](decision-records/DR-0001-target-spec.md#residual-16)) |
| `VABS` | Switch-node limits and signed device stress | −1.0 V (SW valley) | n/b | 6.5 V (SW peak) | Probe die-side SW pad to die-side power GND pad and measure signed device-terminal pairs as specified in §0.6. Apply the §0.4 switching-edge test through switching and bond-wire ringing and the §0.6 reverse-conduction checks. Limit the power gate swing to 5.0 V at every VIN. Keep core devices off VIN, SW, power gates and nodes above 1.95 V | C-full, loads 0, 50 mA, 250 mA | P-T, §0.3 | Proposed ([7](decision-records/DR-0001-target-spec.md#residual-7), [12](decision-records/DR-0001-target-spec.md#residual-12)) |
| `DEV` | Power-stage and device flavors | HS `sky130_fd_pr__pfet_g5v0d10v5`; LS `sky130_fd_pr__nfet_g5v0d10v5`; every device touching VIN, SW or a power gate is `*_g5v0d10v5`; controller `*_01v8` on an internal 1.8 V rail | — | — | High-side PMOS (gate swings between VIN and VIN − VDRV, no bootstrap), low-side NMOS, both 5 V-rated. Two internal rails: **VDDC = 1.8 V ± 5 %** (1.71–1.89 V) for the controller, from a regulator whose pass device is `pfet_g5v0d10v5`, decoupled by the §0.2 control-rail capacitor at a VDDC pin; and **VDRV**, a VIN-derived gate-drive rail clamped to ≤ 5.0 V at every VIN (decision record §3), for the power-gate drivers, which the 1.8 V logic drives through `*_g5v0d10v5` level shifters. Rationale in decision record §3 and §5 | n/a (design choice) | control-rail capacitor, §0.2 | Proposed ([2](decision-records/DR-0001-target-spec.md#residual-2), [7](decision-records/DR-0001-target-spec.md#residual-7), [10](decision-records/DR-0001-target-spec.md#residual-10)) |
| `VOUT` | Regulated output voltage | 1.0 V (lowest divider-set value) | 1.800 V | 2.5 V (highest divider-set value) | Divider-set by two external resistors from VOUT to FB to GND; graded at 1.0, 1.8 and 2.5 V unless the row names 1.8 V. Internal reference 0.600 V at FB (decision record §5) | C-full | P-T | Proposed ([15](decision-records/DR-0001-target-spec.md#residual-15), [16](decision-records/DR-0001-target-spec.md#residual-16)) |
| `VACC` | Output voltage accuracy (DC) | −3 % of the set value | 0 | +3 % of the set value | Design target over line, load (0–250 mA) and temperature in PWM and PFM, **untrimmed**. Grade settled mean VOUT across the external output-capacitor terminals at the listed loads (§§0.4–0.5). A pass is a pass on the tested VIN/temperature/load grid; the continuous-range grade stays open pending bounds between those points (§0.5). Budget: reference ±2.0 % + FB-divider ratio ±0.4 % + error-amplifier offset ±0.3 % + finite loop gain, line and load regulation ±0.3 % = ±3 % (linear sum, decision record §5). Statistical per §0.5 | C-full × load {0, 1, 10, 50, 100, 250 mA}; MC §0.5 | P-T | Proposed ([1](decision-records/DR-0001-target-spec.md#residual-1), [16](decision-records/DR-0001-target-spec.md#residual-16), [20](decision-records/DR-0001-target-spec.md#residual-20)) |
| `IOUT` | Load current | 0 | 125 mA (mid-point, for efficiency reporting) | 250 mA | DC, with VOUT inside `VACC` | C-full | P-T | Proposed ([16](decision-records/DR-0001-target-spec.md#residual-16)) |
| `MODE` | Light-load behaviour | PFM pulse-skipping below the zero-current boundary | ideal ΔIL/2 estimate: 34–228 mA over all VOUT setpoints, VIN and L, and 60–203 mA at VOUT 1.8 V | PWM (continuous conduction) above | **Pulse-frequency modulation with zero-current detection**: the converter skips pulses once the inductor valley current would fall below zero; fixed-frequency PWM above that load. Apply the period-one PWM requirement in §0.4. VOUT stays inside ±5 % of the set value during a 0 → 250 mA → 0 load sweep at 100 mA/ms through both boundaries (no limit cycle, no latch at the mode boundary). Forced continuous conduction is rejected (decision record §6). **Measure the boundary at each corner** (§0.4 "Mode of a test point"). Use that measurement to choose mode-dependent test loads | C-full | P-T | Proposed ([17](decision-records/DR-0001-target-spec.md#residual-17)) |
| `FSW` | Switching frequency | 1.7 MHz | 2.0 MHz | 2.3 MHz | Fundamental of SW over ≥ 100 consecutive settled PWM periods after establishing the one-cycle repeat. Grade the upper CCM bracket endpoint, rated load and tabulated `VACC` loads at or above the endpoint (§§0.4–0.5). Coverage between tested loads stays open. Grade total frequency error over PVT with the code selected by `TRIM-F` held fixed. Budget: temperature ±8 % + supply pushing ±4 % + trim quantisation ±2 % + residual mismatch ±1 % (decision record §5.3) | C-full **and** C-rc, local mismatch, global process and joint MC §0.5 | P-T | Proposed ([5](decision-records/DR-0001-target-spec.md#residual-5), [15](decision-records/DR-0001-target-spec.md#residual-15), [20](decision-records/DR-0001-target-spec.md#residual-20)) |
| `TRIM-F` | Frequency trim | range ≥ ±30 % of 2.0 MHz; ≥ 31 steps | one-time, at 27 °C and VIN 3.3 V | largest adjacent frequency gap ≤ 2 % of tier nominal (§0.5) | Select one oscillator code per process corner or sampled die, then freeze the code and any sampled parameters per §0.5. Grade global process trim-range fit and local residual mismatch separately from total `FSW` error. This trim applies only to oscillator frequency | MC §0.5 (local mismatch, global process and joint runs) | n/a | Proposed ([5](decision-records/DR-0001-target-spec.md#residual-5), [20](decision-records/DR-0001-target-spec.md#residual-20)) |
| `ILRIP` | Inductor ripple (derived) | 0.069 A p-p | 0.186 A p-p | 0.456 A p-p | **Not a design bound** — the consequence of `VIN`, `VOUT`, `FSW` and the P-T tolerances: ΔIL = VOUT(1 − VOUT/VIN)/(L·f). Min at **VOUT 2.5 V**, VIN 3.0 V / L +20 % / f 2.3 MHz (at VOUT 1.8 V the minimum is 0.119 A p-p); typ at VIN 3.3 V / 2.2 µH / 2.0 MHz; max at VOUT 2.5 V, VIN 5.5 V / L −20 % / f 1.7 MHz (0.405 A p-p at VOUT 1.8 V). Graded as a check that the build matches the arithmetic | C-ex: the combinations named | P-T | Proposed ([17](decision-records/DR-0001-target-spec.md#residual-17)) |
| `RON` | Power-stage on-resistance | n/b | exp: 0.23 Ω HS / 0.22 Ω LS | n/b | HS and LS on-resistance at VIN 3.3 V, tt / 27 °C, gate drive per `DEV`, **post-layout including the extracted power-path metal routing resistance**. Reported at every C-full point. Expectation from the device screening and the sizing of decision record §4 | C-full (reported) | n/a (on-die) | Proposed ([3](decision-records/DR-0001-target-spec.md#residual-3), [7](decision-records/DR-0001-target-spec.md#residual-7)) |
| `EFF` | Peak conversion efficiency | 86 % | exp: 92.4 % (nominal PWM loss budget, DR §4.3) | n/b | η = delivered load energy / input energy over the same settled interval (§0.4) at **VIN 3.3 V → VOUT 1.8 V, IOUT 100 mA** (the README's grading point), in **the mode the converter is actually in at that point** (the record states PWM or PFM, from the corner's own boundary; PFM uses total delivered and input energy over ≥ 100 complete burst intervals), input energy measured at the board-side VIN port (§0.2). Includes: on-die conduction (extracted power path), gate drive, controller, reference and control-rail quiescent, dead-time body-diode loss, inductor DCR, capacitor ESR. **Excludes** inductor core/AC loss (§0.2). Post-layout, extracted | C-typ (tt, 27 °C, VIN 3.3 V) | P-T, §0.3, C_in | Proposed ([3](decision-records/DR-0001-target-spec.md#residual-3)) |
| `EFF-LOAD` | Efficiency at full load, all corners | rep | rep | n/b | Same definition as `EFF` at IOUT 250 mA, and reported at {10, 50, 100, 250 mA}. **No floor is ratified**: a floor needs switch sizing and extracted routing resistance this issue does not have (decision record §9) | C-full | P-T, §0.3, C_in | Proposed ([4](decision-records/DR-0001-target-spec.md#residual-4)) |
| `VRIP` | Output voltage ripple (CCM) | n/b | exp: 1.85 mV p-p (nominal 3.3 V → 1.8 V, 2 MHz, 2.2 µH, 8 µF, 3 mΩ, 1 nH, summed ideal triangular-current ripple through the 20 MHz filter) | 20 mV p-p | Grade peak-to-peak VOUT at the full fixture's capacitor terminals after a 20 MHz first-order low-pass, **VOUT 1.8 V (other setpoints reported)**, PWM at test loads above the corner's `MODE` boundary, ≥ 20 settled cycles. Apply the filter and convergence method of §0.4. The bound for the three ideal triangular-current components (§0.2) at Ceff 5 µF, f 1.7 MHz, ESR 10 mΩ and ΔIL 0.405 A is 5.96 + 4.05 + 3.13 = 13.14 mV | C-full × 17 §0.1 tuples at rated load (250 mA) and at 1.2 × the tuple’s measured boundary when within rating. At the other setpoints report full-load ripple and observed mode even when the second load is unavailable | P-T | Proposed ([12](decision-records/DR-0001-target-spec.md#residual-12), [17](decision-records/DR-0001-target-spec.md#residual-17)) |
| `VRIP-PFM` | Output voltage ripple (PFM) | n/b | exp: 25 mV p-p | 54 mV p-p (3 % of VOUT) | Peak-to-peak of VOUT in PFM, **VOUT 1.8 V (the 3 % / 1.5 % bound is of 1.8 V; other setpoints reported)**, 20 MHz low-pass; filter and convergence per §0.4. Confirm skipped pulses and take the peak-to-peak across ≥ 20 complete settled burst intervals with idle time (§0.4) | C-full × 17 §0.1 tuples × {0, 1, 10 mA, 0.90 × that tuple’s I_ZC}. Report mode and valley at I_ZC | P-T | Proposed ([12](decision-records/DR-0001-target-spec.md#residual-12), [17](decision-records/DR-0001-target-spec.md#residual-17)) |
| `IQ` | Quiescent current (no-load, PFM) | n/b | exp: 35 µA | 60 µA | Average VIN current with the load sink at 0 A, EN high, in PFM, averaged per §0.4. Includes every internal consumer: reference, control-rail regulator, error amplifier, oscillator and comparators at their PFM duty, feedback divider, PFM burst energy. Budget in decision record §5. Report 27 °C typical and 125 °C separately, including the switching, no-load 1.8 V output case. DR §7 compares the published switching condition | C-full at each §0.2 divider setting. Grade 27 and 125 °C at all four VIN values. Report −40 °C at all four VIN values without a limit | P-T | Proposed ([9](decision-records/DR-0001-target-spec.md#residual-9), [18](decision-records/DR-0001-target-spec.md#residual-18)) |
| `IQ-SD` | Shutdown current | n/b | exp: 0.3 µA | 1 µA at 27 °C; 10 µA at 125 °C | VIN current with EN low and output discharged, settled and probed per §0.4 shutdown-current rule | C-full. Grade 27 and 125 °C at VIN 3.0 and 5.5 V. Report −40 °C at all four VIN values and VIN 3.3 and 5.0 V at 27 and 125 °C without a limit | P-T | Proposed ([18](decision-records/DR-0001-target-spec.md#residual-18)) |
| `TRAN` | Load-step transient | n/b | exp: 27 mV | 180 mV (10 % of VOUT) deviation; recovery to ±36 mV (2 %) in **50 µs** | At VOUT 1.8 V (other setpoints reported), with the §0.2 EN-to-VIN pin tie. Step 25 → 225 mA (10 % → 90 %) and back, 1 A/µs, applied after settling; the step **crosses the `MODE` boundary** and is graded as the large-signal, mode-crossing transient it is (it is not the `LOOP` cross-check step); measure deviation and sustained recovery around the settled post-step mean per §0.4. `exp` = ΔI/(2π·fc·Ceff) at fc 150 kHz, Ceff 8 µF | C-full. Only the §0.4 trigger phases are graded; arbitrary step phase awaits a bound | P-T, C_in | Proposed ([17](decision-records/DR-0001-target-spec.md#residual-17)) |
| `TRAN-LINE` | Line-step transient | n/b | n/b | 90 mV (5 % of VOUT) deviation; recovery to ±36 mV (2 %) in **100 µs** | At VOUT 1.8 V. Settled VIN pin endpoints 3.0 ↔ 3.6 V and 4.5 ↔ 5.5 V at loads 100 mA and 250 mA. Apply the §0.2 source ramp at each §0.4 trigger, with EN tied to the board-side VIN pin throughout (§0.2). Deviation and recovery as `TRAN` | C-typ at the named VIN points; `ss` and `ff` at −40 and 125 °C. Only the §0.4 trigger phases are graded; arbitrary step phase awaits a bound | P-T, C_in | Proposed ([17](decision-records/DR-0001-target-spec.md#residual-17)) |
| `LOOP` | Control architecture and stability | Phase margin ≥ 45°, gain margin ≥ 10 dB | PM 60°, GM 15 dB | crossover fc 200 kHz (min 100 kHz) | Voltage-mode PWM with type-III compensation. Use the §0.2 EN-to-VIN pin tie in both models. At 95 % and 100 % of rated load apply §0.4 to every AC contact and check the closed-loop poles. Step between those loads in both directions at 1 A/µs, starting settled. Compare switched and averaged peak deviation and recovery time for the identical step (both within ±30 %, method in DR §6). Confirm CCM at both endpoints and through the step (§0.4). Grade PFM separately by `VRIP-PFM`, `VACC` and `MODE` | C-full × P-T tolerances × VOUT {1.0, 1.8, 2.5 V}; C-rc; MC §0.5 | P-T, C_in | Proposed ([17](decision-records/DR-0001-target-spec.md#residual-17), [20](decision-records/DR-0001-target-spec.md#residual-20)) |
| `DT` | Dead time and shoot-through | 3 ns | 10 ns | 20 ns; shoot-through charge ≤ 0.25 nC per edge | At each commanded commutation, time gate-off to gate-on using the DR §3.1 segment unions. Compare local VGS (LS) or VSG (HS) to the threshold for that segment’s instantaneous VBS, geometry, process, temperature and mismatch draw. Require zero simultaneous above-threshold gate drive. Independently integrate direct VIN-to-GND channel current through each edge (DR §3.1), including below-threshold tails, to the charge and timing tolerances of §0.4. Grade idle restart overlap and charge per §0.4. **Joint duty/dead-time check:** at VIN 3.0 V, VOUT at the verified 2.575 V upper edge using the §0.5 reference stimulus, full rated load (250 mA), run each C-full process and temperature corner at that VIN (15 points), each C-rc section and temperature at that VIN with its frozen §0.5 trim code (36 points), each C-skew `sf_<rc>`/`fs_<rc>` section of §0.1 at that VIN and each temperature with its own frozen trim code (21 points), and each high-duty mismatch cell of §0.5, including the `sf_mm` and `fs_mm` cells. `FSW`, `LOOP` and `SS` are graded on C-rc because the on-chip resistor and capacitor corners move the oscillator, so the point with the least low-side on-time can sit there. Record on the same run the achieved VOUT, fsw, both dead times and the low-side on-time left in the cycle, including routing and diode drops. At 2.3 MHz and 91.125 % high-side duty the off-time is 38.59 ns, which two 20 ns dead times (40 ns) exceed, so the arithmetic alone cannot grade the cycle. A resolved cycle with zero low-side on-time fails `DT` under §0.5. At rated load, the 20 ns diode interval gives a nominal loss estimate of 0.75 V × 0.25 A × 2 × 20 ns × 2 MHz = 15 mW | C-full × load {0, 50 mA, 250 mA}; C-rc and C-skew at VIN 3.0 V for the joint check; MC §0.5 | P-T | Proposed ([8](decision-records/DR-0001-target-spec.md#residual-8), [15](decision-records/DR-0001-target-spec.md#residual-15), [20](decision-records/DR-0001-target-spec.md#residual-20)) |
| `SS` | Soft start | 100 µs | 500 µs | 1 ms | Time to 90 % of the nominal setpoint, with a maximum 54 mV drop from the running peak of filtered VOUT during the ramp (§0.4). Peak overshoot on unfiltered VOUT ≤ 3 % (30 mV at 1.0 V, 54 mV at 1.8 V, 75 mV at 2.5 V), into 0 load **and** a resistive load whose rated current is 250 mA **at the nominal setpoint** (4.0 Ω at 1.0 V, 7.2 Ω at 1.8 V, 10 Ω at 2.5 V). For both start-up conditions in §0.4, record peak load current (257.5 mA at the allowed 1.854 V peak with 7.2 Ω) and peak inductor current. Require the inductor peak to stay below the `OCP` minimum trip. Grade the peak under the §0.4 soft-start peak convergence rule. Analog ramp on the reference (decision record §6) | C-full **and** C-rc | P-T | Proposed ([18](decision-records/DR-0001-target-spec.md#residual-18)) |
| `OCP` | Cycle-by-cycle high-side trip threshold | 0.55 A | 0.9 A | 1.4 A | Use the §0.2 bias fixture for the §0.4 ramp and short tests. Grade signed series-inductor current at the unblanked sense crossing, and record the actual inductor peak separately. No trip at rated load (worst predicted peak 0.478 A). The VIN-referenced HS sense comparator must turn off and latch off the PMOS in the active pulse. After a trip inhibit retries until a low-side valley check admits a start below the minimum trip. Apply the 1 ms output short at VIN max from rated load at the §0.4 named phases and at startup. Keep all-phase coverage open per DR residual 14. Require ≤ 50 ns from the upstream HS-current crossing to the inductor peak (§0.4), including sense, blanking, comparator, latch and gate delay, and **first and every subsequent peak ≤ 2.0 A**. Report the worst phase, delay, peak and mean die dissipation during the short, and verify recovery after clearing it (DR §4.2) | C-full; MC §0.5 | P-T | Proposed ([14](decision-records/DR-0001-target-spec.md#residual-14), [20](decision-records/DR-0001-target-spec.md#residual-20)) |
| `UVLO` | Undervoltage lockout | 2.4 V rising; hysteresis ≥ 100 mV | 2.6 V rising, 2.4 V falling | 2.8 V rising | Use the 1 V/ms sweep and 10 ms hold cap in §0.4 at each setpoint, with zero external load and with the tier's rated-load resistor. Apply the minimum to first powered release and the maximum to sustained release. Max rising threshold leaves 200 mV below `VIN` min | C-full for rising and hysteresis limits, with falling voltage reported when observed. C-rc rising ramps for reference (§0.4) | P-T | Proposed ([18](decision-records/DR-0001-target-spec.md#residual-18)) |
| `TSD` | Thermal shutdown | not provided (n/b) | n/b | n/b | Target omits on-die thermal shutdown. The system must limit dissipation or fuse the input. Size that protection using the `OCP` fault record at VIN 5.5 V (≤ 2.0 A peak in the inductor, including delayed turn-off and retries) and a system thermal budget. A peak-current limit alone gives no junction-temperature bound (DR §9) | n/a | n/a | Proposed ([14](decision-records/DR-0001-target-spec.md#residual-14)) |
| `AREA` | Area | n/b | n/b | **0.65 mm²** | As-drawn bounding-box area of the DRC-clean, LVS-matched top-level macro: power switches, gate drive, controller, reference and control-rail regulator included; bond pads and sealring excluded. Measured from the committed GDS (`klt economy`); post-layout. Expectation from decision record §4 | n/a | n/a | Proposed ([3](decision-records/DR-0001-target-spec.md#residual-3), [19](decision-records/DR-0001-target-spec.md#residual-19)) |
| `AREA-EFF` | Layout efficiency | utilization ≥ 0.40; dead margins ≤ 20 µm on any edge; largest empty region ≤ 15 % of the bbox | | bbox tightness = 1.0 | `klt economy --area-eff-min-utilization 0.40 --area-eff-max-dead-margin-um 20 --area-eff-max-empty-region-fraction 0.15 --area-eff-require-bbox-tightness` on the final GDS, plus an `economy-review` verdict recorded beside it (decision record §5) | n/a | n/a | Proposed ([19](decision-records/DR-0001-target-spec.md#residual-19)) |
| `EM` | Electromigration strap and via budget | per-layer DC limits of decision record §5 (the PDK tech-LEF limits at the pin, × 0.8 design margin), pending source qualification at 125 °C | | | Size VIN → HS initially at 250 mA. Grade each segment and via bank using its worst settled mean current from the extracted circuit including the package (DR §5.4). If it exceeds its allocation, resize that path, re-extract and re-grade. Check the qualified current-density and per-cut limits with `klt power`; the li1 and licon limits remain open (DR §9) | C-full and C-rc × VOUT {1.0, 1.8, 2.5 V}, `VACC` range and loads through rated load | P-T, §0.3 | Proposed ([6](decision-records/DR-0001-target-spec.md#residual-6), [19](decision-records/DR-0001-target-spec.md#residual-19)) |
| `PKG` | Package model | R 0.075 / 0.10 / 0.125 Ω per wire; L 1.5 / 2.0 / 2.5 nH per wire | | | §0.3, 2 wires per power net | n/a | n/a | Proposed ([11](decision-records/DR-0001-target-spec.md#residual-11)) |
| `PVT` | PVT corner set | C-full: 60 device points. Where required, C-rc adds 72 grading points and 12 separate trim calibrations. High-duty `DT` adds 21 C-skew points (7 sections × 3 temperatures at VIN 3.0 V) and 7 separate C-skew trim calibrations. Repeat the applicable points for each of five post-layout extraction styles (§0.1). The ripple grades cover the 17 tuples in §0.1. Deterministic `LOOP`, `TRAN` and `TRAN-LINE` cover only the 145 fixtures in §0.2. | | | §0.1; every recorded result is graded on it unless its row names a narrower set | n/a | n/a | Ratified |
| `MC` | Statistical corner matrix | local mismatch N ≥ 300 in 9 cells at 3.3 V, with the same dies in 9 high-duty `DT` cells at 3.0 V plus 6 `sf_mm`/`fs_mm` skew cells (same die count and seed list) and 18 frequency cells across 3.0 and 5.5 V; global process N ≥ 300 and qualified joint process/mismatch N ≥ 300 per cell, including 6 joint frequency replays across 3.0 and 5.5 V. Grade sample mean ± 3s only for the sampled cohort in the units of §0.5, including reciprocal linear gain margin for `LOOP`. The statistical `VACC` grade covers the all-typical fixture at VIN 3.3 V only. C-full covers the VIN endpoints deterministically (§0.5). At high duty, `sf_mm`/`fs_mm` use nominal R/C. The timing grade for skewed R/C with local mismatch stays open pending a demonstrated bound. | | | §0.5 | n/a | n/a | Ratified |
| `SIGNOFF` | Signoff | DRC clean, LVS clean, EM-checked, post-layout re-verified | | | DRC with the full sky130 rule deck (density rules included); LVS match; EM against `EM` once 125 °C applicability and the li1/licon limits are established; every row above re-run on the RC-extracted netlist | n/a | n/a | Proposed ([6](decision-records/DR-0001-target-spec.md#residual-6), [19](decision-records/DR-0001-target-spec.md#residual-19)) |

## 2. Stretch tier

VIN 3.0–5.5 V, VOUT 1.8 V (divider-set 1.0–2.5 V, graded as in the target
tier), 0–500 mA, 4 MHz, external parts **P-S**, 4 wires per power net. Stretch
rows are not opened until the target tier closes (`CLAUDE.md`: do not let the
larger power stage drive the layout before the target closes).

| ID | Parameter | Min | Typ | Max | Grading condition | Corner set | External parts | Status |
|---|---|---|---|---|---|---|---|---|
| `VIN` | Input voltage (operating) | 3.0 V | 3.3 V, 5.0 V | 5.5 V | As target `VIN` | C-full | P-S | Proposed ([15](decision-records/DR-0001-target-spec.md#residual-15), [16](decision-records/DR-0001-target-spec.md#residual-16)) |
| `VABS` | Switch-node limits and signed device stress | −1.0 V (SW valley) | n/b | 6.5 V (SW peak) | Use the target SW probe and switching-edge test. Apply the signed device windows, reverse-channel and diode checks of §0.6 and the target gate-drive and core-domain limits | C-full, loads 0, 100 mA, 500 mA | P-S, §0.3 | Proposed ([7](decision-records/DR-0001-target-spec.md#residual-7), [12](decision-records/DR-0001-target-spec.md#residual-12)) |
| `DEV` | Power-stage and device flavors | as target `DEV` | — | — | Same device flavors, same VDDC rail, re-sized | n/a | control-rail capacitor, §0.2 | Proposed ([2](decision-records/DR-0001-target-spec.md#residual-2), [7](decision-records/DR-0001-target-spec.md#residual-7), [10](decision-records/DR-0001-target-spec.md#residual-10)) |
| `VOUT` | Regulated output voltage | 1.0 V | 1.800 V | 2.5 V | As target `VOUT` | C-full | P-S | Proposed ([15](decision-records/DR-0001-target-spec.md#residual-15), [16](decision-records/DR-0001-target-spec.md#residual-16)) |
| `VACC` | Output voltage accuracy (DC) | −2 % of the set value | 0 | +2 % of the set value | As target `VACC` over 0–500 mA, **with the reference trimmed** (reference ±0.5 % + divider ±0.4 % + amplifier ±0.3 % + loop ±0.3 % = ±1.5 %, decision record §5). Grade at the listed stretch loads. A pass is a pass on the tested VIN/temperature/load grid; the continuous-range grade stays open pending bounds between those points (§0.5). Apply the one-point 1.200 V bandgap calibration and frozen code of §0.5. Opening the sibling-derived stretch trim here needs its own record | C-full × load {0, 10, 50, 250, 500 mA}; MC §0.5 | P-S | Proposed ([1](decision-records/DR-0001-target-spec.md#residual-1), [16](decision-records/DR-0001-target-spec.md#residual-16), [20](decision-records/DR-0001-target-spec.md#residual-20)) |
| `IOUT` | Load current | 0 | 250 mA | 500 mA | DC. For load steps, use 2 A/µs for `TRAN` and 1 A/µs for `LOOP` | C-full | P-S | Proposed ([16](decision-records/DR-0001-target-spec.md#residual-16)) |
| `MODE` | Light-load behaviour | PFM with zero-current detection | ideal ΔIL/2 estimate: 38–250 mA over all VOUT setpoints, VIN and L, and 65–222 mA at VOUT 1.8 V | PWM above | As target `MODE`; sweep 0 → 500 mA → 0 | C-full | P-S | Proposed ([17](decision-records/DR-0001-target-spec.md#residual-17)) |
| `FSW` | Switching frequency | 3.4 MHz | 4.0 MHz | 4.6 MHz | As target `FSW` with fixed trim, using the stretch upper CCM bracket endpoint, 500 mA rated load and eligible stretch `VACC` loads. Coverage between tested loads stays open | C-full **and** C-rc, local mismatch, global process and joint MC §0.5 | P-S | Proposed ([5](decision-records/DR-0001-target-spec.md#residual-5), [15](decision-records/DR-0001-target-spec.md#residual-15), [20](decision-records/DR-0001-target-spec.md#residual-20)) |
| `TRIM-F` | Frequency trim | range ≥ ±30 % of 4.0 MHz; ≥ 31 steps | one-time, at 27 °C and VIN 3.3 V | largest adjacent frequency gap ≤ 2 % of tier nominal (§0.5) | As target `TRIM-F`, using the 4.0 MHz nominal frequency | MC §0.5 (local mismatch, global process and joint runs) | n/a | Proposed ([5](decision-records/DR-0001-target-spec.md#residual-5), [20](decision-records/DR-0001-target-spec.md#residual-20)) |
| `ILRIP` | Inductor ripple (derived) | 0.075 A p-p | 0.205 A p-p | 0.501 A p-p | ΔIL = VOUT(1 − VOUT/VIN)/(L·f) with P-S and 4 MHz: min at VOUT 2.5 V, VIN 3.0 V / 1.2 µH / 4.6 MHz (0.130 A p-p at VOUT 1.8 V); typ at VIN 3.3 V / 1.0 µH / 4.0 MHz; max at VOUT 2.5 V, VIN 5.5 V / 0.8 µH / 3.4 MHz (0.445 A p-p at VOUT 1.8 V) | C-ex | P-S | Proposed ([17](decision-records/DR-0001-target-spec.md#residual-17)) |
| `RON` | Power-stage on-resistance | n/b | exp: 0.11 Ω each (HS and LS) | n/b | As target `RON`; double the target-tier width for half the resistance | C-full (reported) | n/a | Proposed ([3](decision-records/DR-0001-target-spec.md#residual-3), [7](decision-records/DR-0001-target-spec.md#residual-7)) |
| `EFF` | Peak conversion efficiency | 90 % | n/b | n/b | At VIN 3.3 V → VOUT 1.8 V, 100 mA, P-S, the ideal nominal boundary estimate is 102 mA. For PFM, divide the integral of VOUT × Iload by the integral of VIN × Iin over the same ≥ 100 complete settled burst intervals (§0.4). Record pulse count, peak and RMS inductor current, and interval length. Use the target whole-cycle method if observed in PWM. The 90 % floor applies in the observed mode. External loss exclusions and extraction as target | C-typ | P-S, §0.3, C_in | Proposed ([3](decision-records/DR-0001-target-spec.md#residual-3)) |
| `EFF-LOAD` | Efficiency at full load, all corners | rep | rep | n/b | As target `EFF-LOAD` at 500 mA; reported at {50, 250, 500 mA} | C-full | P-S, §0.3, C_in | Proposed ([4](decision-records/DR-0001-target-spec.md#residual-4)) |
| `VRIP` | Output voltage ripple (CCM) | n/b | exp: 3.7 mV p-p (nominal 3.3 V → 1.8 V, 4 MHz, 1 µH, 8 µF, 3 mΩ, 1 nH, summed ideal triangular-current ripple through the 20 MHz filter) | 20 mV p-p | Grade the full-fixture waveform as in target `VRIP`. The bound for the three ideal triangular-current components (§0.2) at ΔIL 0.445 A, f 3.4 MHz, Ceff 5 µF and ESR 10 mΩ is 3.27 + 4.45 + 6.88 = 14.60 mV. At VOUT 2.5 V their bound is 3.68 + 5.01 + 6.88 = 15.57 mV. Report full-fixture ripple at 2.5 V | C-full × 17 §0.1 tuples at rated load (500 mA) and at 1.2 × the tuple’s measured boundary when within rating, with the same setpoint reporting as target | P-S | Proposed ([12](decision-records/DR-0001-target-spec.md#residual-12), [17](decision-records/DR-0001-target-spec.md#residual-17)) |
| `VRIP-PFM` | Output voltage ripple (PFM) | n/b | exp: 25 mV p-p | 27 mV p-p (1.5 % of VOUT) | As target `VRIP-PFM`, using each stretch fixture’s measured boundary | C-full × 17 §0.1 tuples × {0, 1, 10 mA, 0.90 × that tuple’s I_ZC}. Report mode and valley at I_ZC | P-S | Proposed ([12](decision-records/DR-0001-target-spec.md#residual-12), [17](decision-records/DR-0001-target-spec.md#residual-17)) |
| `IQ` | Quiescent current (no-load, PFM) | n/b | exp: 15 µA | 25 µA | As target `IQ` | Same graded and report-only C-full cells as target `IQ` | P-S | Proposed ([9](decision-records/DR-0001-target-spec.md#residual-9), [18](decision-records/DR-0001-target-spec.md#residual-18)) |
| `IQ-SD` | Shutdown current | n/b | exp: 0.2 µA | 0.5 µA at 27 °C; 5 µA at 125 °C | As target `IQ-SD` | Same graded and report-only C-full cells as target `IQ-SD` | P-S | Proposed ([18](decision-records/DR-0001-target-spec.md#residual-18)) |
| `TRAN` | Load-step transient | n/b | exp: 20 mV | 90 mV (5 % of VOUT) deviation; recovery to ±18 mV (1 %) in **25 µs** | At VOUT 1.8 V with the §0.2 EN-to-VIN pin tie. Step 50 → 450 mA (10 % → 90 %) and back, 2 A/µs; mode-crossing, with deviation and recovery as target `TRAN`. `exp` = 0.4/(2π × 400 kHz × 8 µF) at the top of the `LOOP` band | C-full. Only the §0.4 trigger phases are graded; arbitrary step phase awaits a bound | P-S, C_in | Proposed ([17](decision-records/DR-0001-target-spec.md#residual-17)) |
| `TRAN-LINE` | Line-step transient | n/b | n/b | 90 mV (5 % of VOUT) deviation; recovery to ±36 mV (2 %) in **100 µs** | As target `TRAN-LINE` at loads 250 mA and 500 mA | As target `TRAN-LINE`. Only the §0.4 trigger phases are graded; arbitrary step phase awaits a bound | P-S, C_in | Proposed ([17](decision-records/DR-0001-target-spec.md#residual-17)) |
| `LOOP` | Control architecture and stability | PM ≥ 45°, GM ≥ 10 dB | PM 60°, GM 15 dB | crossover fc 400 kHz (min 200 kHz) | With the §0.2 EN-to-VIN pin tie in both models, apply the §0.4 AC contact, closed-loop pole and switched-step criteria at 475 and 500 mA (95 % and 100 % of rated load), 1 A/µs, in both directions | C-full × tolerance corners × the VOUT set; C-rc; MC §0.5 | P-S, C_in | Proposed ([17](decision-records/DR-0001-target-spec.md#residual-17), [20](decision-records/DR-0001-target-spec.md#residual-20)) |
| `DT` | Dead time and shoot-through | 2 ns | 5 ns | 10 ns; shoot-through charge ≤ 0.25 nC per edge | Apply the target corner-Vth timing, zero overlap and independent charge tests, and the target joint duty/dead-time check at VIN 3.0 V, upper `VACC` edge (2.550 V) and 500 mA, over the same deterministic C-full, C-rc and C-skew corners and high-duty mismatch cells (`tt`, `ss`, `ff`, `sf`, `fs`). At 4.6 MHz and 90.458 % duty the off-time is 20.74 ns against two 10 ns dead times (20 ns), leaving 0.74 ns in the estimate. Grade the actual minimum low-side on-time per §0.5. A resolved cycle with zero on-time fails `DT`. Rated-load diode loss estimate at 10 ns is 0.75 V × 0.5 A × 2 × 10 ns × 4 MHz = 30 mW | C-full × load {0, 100 mA, 500 mA}; C-rc and C-skew at VIN 3.0 V for the joint check; MC §0.5 | P-S | Proposed ([8](decision-records/DR-0001-target-spec.md#residual-8), [15](decision-records/DR-0001-target-spec.md#residual-15), [20](decision-records/DR-0001-target-spec.md#residual-20)) |
| `SS` | Soft start | 50 µs | 250 µs | 500 µs | As target `SS`, with a maximum 27 mV drop from the running peak of filtered VOUT during the ramp (§0.4). Test at 0 load and with a resistive load rated 500 mA at the nominal setpoint (2.0 Ω at 1.0 V, 3.6 Ω at 1.8 V, 5.0 Ω at 2.5 V; 515 mA at the allowed 1.8 V peak). Peak overshoot on unfiltered VOUT ≤ 3 % (30, 54 and 75 mV at the three setpoints), graded under the §0.4 soft-start peak convergence rule | C-full **and** C-rc | P-S | Proposed ([18](decision-records/DR-0001-target-spec.md#residual-18)) |
| `OCP` | Cycle-by-cycle high-side trip threshold | 0.9 A | 1.4 A | 2.2 A | Apply the §0.4 ramp and named fault onsets with P-S loads and the §0.2 bias fixture for both ramp and short tests. Require no trip at 500 mA (worst predicted peak 0.75 A), start of retries below 0.9 A, end-to-end delay ≤ 50 ns and **first and every subsequent short-circuit peak ≤ 3.0 A** | C-full; MC §0.5 | P-S | Proposed ([14](decision-records/DR-0001-target-spec.md#residual-14), [20](decision-records/DR-0001-target-spec.md#residual-20)) |
| `UVLO` | Undervoltage lockout | 2.4 V rising; hysteresis ≥ 100 mV | 2.6 V rising, 2.4 V falling | 2.8 V rising | As target `UVLO` | C-full for rising and hysteresis limits, with falling voltage reported when observed. C-rc rising ramps for reference (§0.4) | P-S | Proposed ([18](decision-records/DR-0001-target-spec.md#residual-18)) |
| `TSD` | Thermal shutdown | 140 °C trip | 150 °C trip, 135 °C release | 160 °C trip; hysteresis 10–25 °C | Junction temperature at the power array. The trip sits above 125 °C so it cannot false-trip within the specified range | C-full, with the junction temperature swept **−40 … 175 °C up, then back down to 25 °C** in quasi-static steps ≤ 5 °C (≤ 1 °C near trip and release), with model validity shown to 175 °C (or the sweep ends at the model's stated limit and the row stays open); trip and release temperatures are read from the up and down legs, so a 160 °C trip and "never trips" are distinguishable | P-S | Proposed ([14](decision-records/DR-0001-target-spec.md#residual-14)) |
| `AREA` | Area | n/b | n/b | **0.40 mm²** | As target `AREA` | n/a | n/a | Proposed ([3](decision-records/DR-0001-target-spec.md#residual-3), [19](decision-records/DR-0001-target-spec.md#residual-19)) |
| `AREA-EFF` | Layout efficiency | utilization ≥ 0.50; dead margins ≤ 10 µm on any edge; largest empty region ≤ 8 % of the bbox | | bbox tightness = 1.0 | As target `AREA-EFF` with these bounds | n/a | n/a | Proposed ([19](decision-records/DR-0001-target-spec.md#residual-19)) |
| `EM` | Electromigration strap and via budget | as target `EM` limits (× 0.8) | | | As target `EM` with VIN → HS sized initially at 500 mA and the stretch budget in DR §5.4 | As target `EM` with stretch `VACC` and rated load | P-S, §0.3 | Proposed ([6](decision-records/DR-0001-target-spec.md#residual-6), [19](decision-records/DR-0001-target-spec.md#residual-19)) |
| `PKG` | Package model | as target `PKG` | | | §0.3, 4 wires per net | n/a | n/a | Proposed ([11](decision-records/DR-0001-target-spec.md#residual-11)) |
| `PVT` | PVT corner set | C-full: 60 device points. C-rc: 72 grading points and 12 separate trim calibrations. C-skew (high-duty `DT`): 21 points and 7 separate trim calibrations. Five post-layout extraction styles as in the target tier. The ripple grades cover the 17 tuples in §0.1. Deterministic `LOOP`, `TRAN` and `TRAN-LINE` cover only the 145 fixtures in §0.2. | | | §0.1 | n/a | n/a | Ratified |
| `MC` | Statistical corner matrix | as target `MC` | | | §0.5 | n/a | n/a | Ratified |
| `SIGNOFF` | Signoff | as target `SIGNOFF` | | | As target `SIGNOFF` | n/a | n/a | Proposed ([6](decision-records/DR-0001-target-spec.md#residual-6), [19](decision-records/DR-0001-target-spec.md#residual-19)) |

## 3. Evidence for the proposed rows

The converter targets are proposed requirements, reporting conditions or
arithmetic expectations. The current evidence comes from PDK documents,
public datasheets and the sibling repos' recorded numbers. Each proposed
row links to the evidence needed for subsequent ratification. Execution of
the `PVT` and `MC` matrices remains open under items
[16](decision-records/DR-0001-target-spec.md#residual-16) and
[20](decision-records/DR-0001-target-spec.md#residual-20) of DR-0001 §9.
