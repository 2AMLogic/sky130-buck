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
on a bad bench or selection, `3` on toolchain drift. The committed record
is `fail`, by the data: see below.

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
common-mode-to-offset conversion, 1/(local DC CMRR). The input range is
the contiguous stretch around the tap over which **both** hold:

- the local DC CMRR is at least 40 dB (the sibling's criterion; 30 and
  50 dB are reported as a sensitivity band), and
- the tail current source delivers at least 90 % of its saturated current
  (its maximum over the sweep).

The second condition is added here, and the reason is in the record: a
PMOS pair this large sits in weak inversion, where I/gm is fixed by the
thermal voltage, so the tail's collapse moves the first stage's gain
without moving its offset and the common-mode-to-offset criterion alone
does not see it. At the tap the tail of the committed design has about
80 mV of VDS at `ss` / −40 °C / 1.71 V. The loop resistors are 10 MΩ
(the sibling's 100 kΩ draw more current than this 4 µA output stage
supplies as the common mode leaves mid-rail).

**Criteria are fixed in the bench before the record.** Range ends are
interpolated to half a sweep step; an end not reached within the sweep is
reported as the sweep limit, never as a found end.

## The representative type-III network

The amplifier's output drives the feedback arm of the issue #26 study's
trial network, from COMP to the inverting input, with that input at AC
ground as the converter's loop holds it: **rz = 14 MΩ in series with
C1 = 10 pF, in parallel with C2 = 0.5 pF** (the network's input arm,
r1 = 1.0 MΩ in parallel with r3 = 200 kΩ + C3 = 15 pF from the FB pad to
the inverting input, loads a node the bench drives with an ideal source
and does not enter the measurement; the study assumes a 1.0 V ramp). The
network is a stand-in stated with its values, not the compensation
selection: #26 owns that. At the frequencies that set the phase margin the
amplifier sees about 10.5 pF.

## Reading the record (`records/LATEST`)

- **Supply current**: 8.25–9.0 µA through the design's VDD pin over the
  grid: the tail (4 µA), the second stage (4 µA) and the bias diode (1 µA),
  which already carries the current drawn out of `IBIAS`, so nothing is
  added for it. Against the 12 µA of DR-0001 §5.2 this leaves **3.0 µA**
  for a compensation buffer, at every point and at the graded 27 and
  125 °C cells alike (the 8.25 µA point is the one whose tail is starved).
- **Offset, systematic**: −0.13 to −0.30 mV, sign the same at every point
  and the magnitude largest at 125 °C. The random part is the companion
  record below.
- **DC gain** 91.3–92.7 dB, **unity-gain bandwidth** 1.00–1.35 MHz (lowest
  at 125 °C, highest at −40 °C), **phase margin** 58.6–66.3° with the 10.5
  pF arm as the load. At 200 kHz the open-loop gain is 13.7–16.4 dB with
  −94° to −96° of phase: the compensation study has this much loop gain
  and this much lag to work with at the top of its crossover band.
- **Output swing**: from 5 mV above VSS to within 5–15 mV of VDDC at every
  point by the tracking-slope criterion (e.g. 0.005–1.795 V at `tt` / 27 °C
  / 1.80 V), the output devices saturated over nearly the same span.
- **Input range**: the lower limit is below the sweep's start (0.2 V) at
  every point, so the tap clears it by more than 0.4 V. The **upper limit
  is the finding**: it is set by the tail current source's headroom and it
  falls to **0.602 V at `ss` / −40 °C / 1.71 V** (the tap inside by 2 mV)
  and to **below the tap at `sf` / −40 °C / 1.71 V**, where the tail
  delivers 84 % of its saturated current at 0.6 V and the point fails. At
  27 °C the upper limit is 0.71–0.90 V, at 125 °C 0.88–1.14 V. The
  common-mode-to-offset criterion alone passes at every point of the grid
  (48–90 dB at the tap): the miss is the tail's, and it is the standard
  `pfet_01v8`'s threshold, 1.06 V at this length and 1.14 V at `ss` /
  −40 °C in the pinned models, against a 1.11 V rail-to-tap span.

The record's status is therefore `fail`: 44 of 45 points meet both graded
rows, and `sf` / −40 °C / 1.71 V does not include the tap.

## The trade, and what was sized and not committed

The input range cannot be met by sizing alone with a PMOS pair on
`pfet_01v8`: the upper limit is VDDC − Vdsat(tail) − VSG(pair), and a pair
large enough for the offset allocation sits in weak inversion with
VSG ≈ |Vth| − 0.1 V whatever its size. The alternatives measured on the
same bench (not committed records; the local single-point probe):

- **`pfet_01v8_lvt` pair** (|Vth| ≈ 0.47 V): the upper limit moves to
  about 1.1 V at the cold corner, but the lower limit, VGS(mirror) +
  Vdsat(pair) − VSG(pair), rises to the tap itself at `ff` / 125 °C
  (the pair's VSG is too small to lift its drain above the mirror's gate
  voltage), the open-loop gain falls to 76 dB (the low-Vth device's output
  resistance), and its mismatch coefficient is 1.86× the standard device's,
  so the pair needs 2.5× the area for the same σ. Meets neither edge with
  margin.
- **NMOS pair with `nfet_01v8_lvt`**: the lower limit is VGS + Vdsat(tail)
  ≈ 0.78 V at `ss` / −40 °C (its threshold skew over corners is ±90 mV).
- **NMOS pair with the native-threshold device** (`nfet_01v8_nat`, |Vth| ≈ 0,
  mismatch coefficient 6 mV·µm): the only single-pair answer the PDK's
  models offer, and it has no xschem symbol in the pinned PDK.

What the committed design buys and costs: 720 µm² of input pair (2 × 240 ×
1.5 µm²) buys a 3σ offset within 4 % of the allocation (next section);
against that, the tap sits 2 mV inside the input range at the cold
`ss` corner and outside it at the cold `sf` corner. The decision between accepting
that at the `DEV` row's lower rail, a topology change (a level-shifted or
complementary input stage), or a different device belongs to a decision
record; none is made here.

## Offset mismatch (`../error_amp_offset/`)

The DR-0001 §5.1 offset allocation is graded in the companion record,
[`sim/error_amp_offset/records/`](../error_amp_offset/README.md): N = 300
draws of the `tt_mm` section at 27 °C, 1.80 V and 0.6 V common mode with a
same-seed mismatch-off control give **s = 0.576 mV, 3σ = 1.727 mV** against
the 1.8 mV allocation (met by 4 %, no more than the standard error of s),
**|mean| + 3σ = 1.927 mV** (above it: the −0.2 mV systematic offset points
the same way), and a control with exactly zero spread. Its reading is kept
there.

## Simulator setting

`.options reltol=1e-5 vntol=1e-7 abstol=1e-13`: with ngspice's default
`reltol` the DC sweeps' closed-loop error scatters by more than 10 mV from
point to point, which is the width of the swing criterion's own
regulation test; the figure above pins it to about 1 mV. The device
quantities (VDS, VGS, VTH) are kept as swept vectors only because they are
named on the fragment's netlist-level `.save` card, which must say `all`
as well to keep the node voltages.
