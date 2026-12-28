# error_amp

Characterization of the committed error amplifier
([`design/error_amp/`](../../design/error_amp/ERROR_AMP.md)) at the
DR-0001 §5.1 tap, on the pinned combined library: input-referred offset,
open-loop DC gain, unity-gain bandwidth, phase margin, output swing, input
common-mode range and supply current at every point of the `DEV` grid
(`tt`, `ss`, `ff`, `sf`, `fs` × −40, 27, 125 °C × VDDC 1.71, 1.80, 1.89 V,
45 points). It is design-stage evidence: two DR-0001 allocations are
compared (§5.1 the input range must include the 0.6 V tap; §5.2 the error
amplifier and its compensation buffer share 12 µA) and nothing else is
graded. Gain, bandwidth, phase margin and swing have no DR-0001 bound and
are reported without one; `VACC`, `IQ` and `LOOP` remain proposed.

| Path | What it is |
|---|---|
| `testbench/tb.json` | The manifest ([`harness/README.md`](../harness/README.md)): the bench parameters, the control-block commands and `evidence.record_kind: characterization`. |
| `testbench/erroramp.spice` | The bench fragment: three copies of the design netlist (the measured buffer and the two input-range copies) with their sources and the representative type-III feedback arm. |
| `records/<record-id>.md` | The append-only characterization record; `records/LATEST` names the newest. |
| `corners/<record-id>/` | The record's evidence bundle: per-point composed deck and log, the three `wrdata` tables (`ac-*.txt`, `swing-*.txt`, `icmr-*.txt`), the `klt sim` report, the frozen manifest and fragment and a copy of the design netlist. |

## Run it

From `sim/`, with the pinned PDK and ngspice installed ([`sim/README.md`](../README.md)):

```
python3 -m harness.cli erroramp                                     # all 45 points, on the fleet; writes a record
python3 -m harness.cli erroramp --quick --backend local --corners tt # one point on this host's ngspice; writes nothing
```

The default backend composes each point's deck as the harness always does
and transports it to the fleet through `klt sim` (a `decks` request with
`--wait-for-capacity 600`, `options.require_pdk_match`, and the lines of
`sim/spiceinit` as the worker's `ngspice_init`); the report's worker PDK
stamp and engine version are checked against `sim/toolchain.json` before a
record is written. `--backend local` runs the same deck with the harness's
own `ngspice -b` (both backends gave the same figures to the printed
precision on the three axis extremes).

Exit status is the record's verdict: `0` when every graded row passes at
every point, `1` when a graded row fails or a point did not complete, `2`
on a bad bench or selection, `3` on toolchain drift. `--quick` gives every
selected corner at least one point (the nominal condition for a corner with
no predefined extreme) and writes nothing.

A point is graded only if its three sweeps cover what the testbench
commands; a short or gapped table is an error. Every deck includes the copy
of the design netlist retained in the bundle, which is also what the record
digests. The supply-current row is graded at 27 and 125 °C; −40 °C is
report-only (DR-0001 §5.2).

## What the bench does

**Configuration.** The measured copy is a unity-gain buffer: its output
returns to the inverting input through a 1e9 Ω resistor (no DC current) and
a level-shift source, and both inputs sit at vcm = 0.6 V, the tap. The
offset is v(OUT) − v(INP) at that operating point. The supply current is
−i(VDD) of the amplifier plus the bias current drawn out of its `IBIAS`
pin (1 µA from an ideal sink): the design's bias input is a PMOS diode, so
that current flows from VDDC through the design and is part of its supply
current; the external bias source's own overhead is not included. The
bias current is mirrored ×4 to the tail (4 µA) and ×4 to the second stage
(4 µA).

**AC.** The AC drive is a series source at the non-inverting input and the
inverting input is held at AC ground (1 F), so v(OUT)/v(ac) is the
open-loop gain with the operating point intact (50 points per decade,
1 Hz to 100 MHz). DC gain is |A| at 1 Hz, on the plateau; unity-gain
bandwidth is the first crossing of |A| = 1 and the phase margin the phase
there, which is the margin of the unity-gain buffer the type-III feedback
arm closes around the amplifier. The gain and phase at 200 kHz (the top of
DR-0001 §6's crossover band) are reported for the compensation study.

**Swing.** The output is commanded through the level-shift source, 0 to
1.9 V in 10 mV steps, the inputs held at the tap. The reported swing is
the contiguous span over which the buffer's local tracking slope
dVout/dVin stays within 1 ± 0.2: the sky130-opamp unity-buffer criterion
(its DR-003), which this topology is adopted from. The spans over which
both output devices are in saturation (|VDS| ≥ |VGS − VTH|) and over which
the output reaches the commanded level within 10 mV are reported alongside.

**Input range.** Two further copies of the amplifier, the sky130-opamp
ICMR bench (its DR-003 criterion): each copy's output is held at mid-rail
by an inverting unity-gain loop (`Bsrc` forces v(src) = 2·v(inp) − VDDC/2
and inn = (src + out)/2, so out − VDDC/2 = 2·vid with vid the
input-referred offset shift caused by the common mode) while both its
inputs sit at the swept common mode. The second copy's common mode is the
first's plus 10 mV, so k = |vid2 − vid1| / dv is the local
common-mode-to-offset conversion, 1/(local DC CMRR). The following
criteria determine the contiguous input range around the tap.

- Both probe outputs regulate within 10 mV of VDDC/2 at each sweep row.
  Two outputs clipped at the same voltage can otherwise mimic high CMRR.
- The local DC CMRR is at least 40 dB (the sibling's criterion). The 30
  and 50 dB sensitivity bands use the same regulation check.
- The tail current source delivers at least 90 % of its saturated current
  (its maximum over the sweep).

The tail-current check matters because a PMOS pair this large sits in
weak inversion, where the thermal voltage fixes I/gm. The tail's
collapse moves the first stage's gain
without moving its offset and the common-mode-to-offset criterion alone
does not see it. At the tap the tail of the committed design has about
80 mV of VDS at `ss` / −40 °C / 1.71 V. The loop resistors are 10 MΩ
(the sibling's 100 kΩ draw more current than this 4 µA output stage
supplies as the common mode leaves mid-rail).

The range ends lie midway between adjacent passing and failing samples.
An interval that reaches the first or last sample is open at that sweep limit.

## The representative type-III network

The amplifier's output drives the feedback arm of the issue #26 study's
trial network, from COMP to the inverting input, with that input at AC
ground as the converter's loop holds it: **rz = 14 MΩ in series with
C1 = 10 pF, in parallel with C2 = 0.5 pF** (the network's input arm,
r1 = 1.0 MΩ in parallel with r3 = 200 kΩ + C3 = 15 pF from the FB pad to
the inverting input, loads a node the bench drives with an ideal source
and does not enter the measurement; the study assumes a 1.0 V ramp). The
network is a stand-in stated with its values, not the compensation
selection: #26 owns that. The load depends on frequency. C1 is in series
with rz, so at 1 MHz, near the unity-gain frequency, the arm is equivalent to
about **0.5 pF in parallel with 14 MΩ**, not to C1 + C2 = 10.5 pF. The
bandwidth and phase margin below are against that load and do not show the
margin into a 10.5 pF capacitor.

## Reading the record (`records/LATEST`)

Record `20261228-200332-9175576` has status `characterized`. The tap passes
at all 45 points and the current fits its allocation at both graded temperatures.
This record predates the explicit mid-rail check. Across the 6,223 sweep rows
that met the original CMRR and tail-current criteria, the largest recorded
deviation of either probe from mid-rail was 0.837 mV, within the 10 mV tolerance.

- **Supply current**: 8.58–9.00 µA through the design's VDD pin over the
  grid: the tail (4 µA), the second stage (4 µA) and the bias diode (1 µA),
  which already carries the current drawn out of `IBIAS`, so nothing is
  added for it. The worst graded point (27 and 125 °C) is 9.003 µA, leaving
  **3.0 µA** of the 12 µA of DR-0001 §5.2 for a compensation buffer. At
  −40 °C (report-only) it draws up to 8.91 µA.
- **Offset, systematic**: −0.15 to −0.28 mV, the same sign at every point
  and the magnitude largest at 125 °C. The random part is the companion
  record below.
- **DC gain** 91.7–92.5 dB, **unity-gain bandwidth** 1.08–1.33 MHz (lowest
  at 125 °C, highest at −40 °C), **phase margin** 53.8–60.8° (lowest at
  125 °C) with the feedback arm as the load. At 200 kHz (the top of DR-0001
  §6's crossover band) the open-loop gain is 14.3–16.3 dB with −95° to −97°
  of phase.
- **Output swing**: from 5 mV above VSS to within 5 mV of VDDC by the
  tracking-slope criterion (0.005–1.795 V at `tt` / 27 °C / 1.80 V).
- **Input range**: the lower limit is below the sweep's start (0.2 V) at
  every point. The **upper limit is the tight side**: it is set by the tail
  current source's headroom and its lowest value is **0.6075 V at `sf` /
  −40 °C / 1.71 V**, 7.5 mV above the tap. There the tail delivers 91.8 % of
  its saturated current at 0.6 V, against the 90 % criterion, with 82 mV of
  VDS. At 27 °C the upper limit is 0.75–1.00 V, at 125 °C 0.93–1.18 V.

**The tap is inside the range at every point, with little margin.** The
7.5 mV is a schematic typical-device figure: it carries no local mismatch,
no layout parasitics and no IR drop on VDDC.

## Superseded record

Record `20261228-184414-2e8455c` (status `fail`, a 240/1.5 µm pair) is
superseded by `20261228-200332-9175576`: the pair is now 480/1.5 µm per
device. The old record stays as evidence of the first cut. Its grid summary
overstates the worst upper limit: the harness dropped the limits of a point
whose tap failed. From its retained `icmr-sf_-40c_1.71v.txt` the limit is
0.5775 V, 22.5 mV below the tap, not the 0.6025 V (2 mV above) it reports.
It also cites a dirty tree at a commit that predates the amplifier.

## The trade

The pair was widened from 240 to 480 µm per device. A larger pair runs
deeper in weak inversion, which lowers its VSG and gives the tail more
headroom: the worst upper limit moves from 0.5775 V to 0.6075 V and 3σ
offset from 1.727 to 1.427 mV. The costs are twice the input-pair gate area
(1440 µm²) and a minimum phase margin of 53.8° where the first cut had 58.6°.

Alternatives sized on the same bench against the first cut and not committed
(local single-point probes, not records, not re-measured at the new size):

- **`pfet_01v8_lvt` pair** (|Vth| ≈ 0.47 V): the upper limit moves to
  about 1.1 V at the cold corner, but the lower limit rises to the tap itself
  at `ff` / 125 °C, the open-loop gain falls to 76 dB, and its mismatch
  coefficient is 1.86× the standard device's.
- **NMOS pair with `nfet_01v8_lvt`**: the lower limit is about 0.78 V at
  `ss` / −40 °C, above the tap.
- **NMOS pair with the native-threshold device** (`nfet_01v8_nat`, |Vth| ≈ 0):
  it has no xschem symbol in the pinned PDK.

A topology change or a different device would buy more input-range margin;
that belongs to a decision record, and none is made here.

## Offset mismatch (`../error_amp_offset/`)

The DR-0001 §5.1 offset allocation is graded in the companion record,
[`sim/error_amp_offset/records/`](../error_amp_offset/README.md): N = 300
draws of `tt_mm` at 27 °C, 1.80 V and 0.6 V common mode with a same-seed
mismatch-off control give **3σ = 1.427 mV** against the 1.8 mV allocation and
**|mean| + 3σ = 1.628 mV**, also inside it.

## Simulator setting

`.options reltol=1e-5 vntol=1e-7 abstol=1e-13`: with ngspice's default
`reltol` the DC sweeps' closed-loop error scatters by more than 10 mV from
point to point, which is the width of the swing criterion's own
regulation test; the figure above pins it to about 1 mV. The device
quantities (VDS, VGS, VTH) are kept as swept vectors only because they are
named on the fragment's netlist-level `.save` card, which must say `all`
as well to keep the node voltages.
