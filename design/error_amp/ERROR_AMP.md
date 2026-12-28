# Error amplifier: differences from the pinned sibling netlist

`error_amp.spice` is derived from `error_amp.sch` with the command in
[`../README.md`](../README.md). It starts from the sibling `sky130-opamp`'s
two-stage Miller amplifier ([`design/netlist/opamp_core.spice`](https://github.com/2AMLogic/sky130-opamp/blob/52f90413/design/netlist/opamp_core.spice)
at `52f90413`), which DR-0001 §8 adopts as the error amplifier's *starting
topology*, not as an instance: the sibling's input window is 0.72–1.17 V
against this block's 0.6 V tap, its 3σ offset is ≈ 25 mV against 1.8 mV, and
it draws 65 µA. This note lists every difference, so the characterization in
[`sim/error_amp/`](../../sim/error_amp/README.md) can be read against it.

| # | Sibling (`opamp_core`, `52f90413`) | Here (`error_amp`) | Why |
|---|---|---|---|
| 1 | NMOS input pair `XM1`/`XM2` (`nfet_01v8`, 6.03/1.2 µm), PMOS mirror load `XM3`/`XM4` (`pfet_01v8`, 4.635/0.3 µm) | **PMOS input pair** `XM1`/`XM2` (`pfet_01v8`, 480/1.5 µm, 2 µm fingers), **NMOS mirror load** `XM3`/`XM4` (`nfet_01v8`, 7/10 µm) | The input common-mode range must include 0.6 V (DR-0001 §5.1). An NMOS pair on this PDK cannot reach below about 0.7 V at 27 °C and about 0.8 V at `ss` / −40 °C (`VGS` + the tail's saturation voltage); a PMOS pair's lower limit is near 0 V. The flip is the topology change; everything else follows from it. |
| 2 | Input pair 6.03 × 1.2 = 7.2 µm² per device | 480 × 1.5 = **720 µm² per device** (100× the area) | The offset allocation: 3σ ≤ 1.8 mV (σ ≤ 0.6 mV). The pinned library's mismatch is `A/√(WL)` per device on Vth0, with A = 5.856 mV·µm for `pfet_01v8`; a pair of 720 µm² devices gives σ_ΔVth ≈ 0.31 mV before the mirror's contribution. The size also sets the input range's upper limit: a 240 µm pair left the tap outside it at `sf` / −40 °C / 1.71 V. |
| 3 | Mirror load 4.635 × 0.3 µm | 7 × 10 µm, one quarter the pair's `gm` | A long channel keeps the mirror's Early voltage high, so the Vds difference between the diode and the output side costs little systematic offset, and a lower `gm` than the pair's attenuates the mirror's own mismatch at the input. |
| 4 | Tail `XM5` and bias diode `XMB1` are NMOS; the bias current is pushed **into** `ibias` | Tail `XM5` and bias diode `XPB1` are PMOS; the bias current is drawn **out of** `IBIAS` | Follows from the PMOS pair: its tail is a PMOS current source from `VDD`. The pin changes from a current *sink* to a current *source* at the interface (an external sink pulls `i_bias` from the pin). |
| 5 | Second stage `XM6` PMOS common source (`d2` → `out`) with `XM7` NMOS sink | Second stage `XM6` **NMOS** common source (`d2` → `OUT`) with `XP7` PMOS current-source load | Keeps the first stage's output `d2` at the mirror's own `VGS` (≈ 0.6 V at both `d1` and `d2`): the mirror's two sides sit at nearly the same Vds, which with the pair flipped would otherwise cost a systematic offset through the pair's finite output resistance. The higher-`gm` device drives the type-III feedback arm described in row 8. The polarity is kept: `INP` is the non-inverting input (the sibling's `inp` → `d2` becomes `INN` → `d1`, since both the input pair and the second stage change sign). |
| 6 | One bias branch: the `ibias` diode feeds the tail (×2) and the second-stage sink (×10) directly | The same: `XPB1` feeds the tail (×4) and the second-stage source (×4); unit device 10/2 µm, `i_bias` = 1 µA | No extra branch is needed: the mirror load is self-biased (its diode is `d1`) and the second stage is a common source. The bias generator is outside this block ("Bias, UVLO, leakage", DR-0001 §5.2); the amplifier's supply current **includes** the `IBIAS` current, which flows from `VDD` through `XPB1`. |
| 7 | 65 µA: tail ≈ 12 µA, second stage ≈ 59 µA at `ibias` ≈ 6 µA | **9 µA**: tail 4 µA, second stage 4 µA, bias 1 µA (`i_bias` = 1 µA), all through the `VDD` pin | The error amplifier *and* its compensation buffer share 12 µA (DR-0001 §5.2); the record says what is left. |
| 8 | `Rz` = 9.765 µm of `res_high_po_1p41` (≈ 2.5 kΩ), `Cc` = 15.62 × 15.62 µm MIM (≈ 0.5 pF); load 2 pF | `Rz` = 20 µm (≈ 4.86 kΩ), `Cc` = 50 × 50 µm MIM (≈ 5.0 pF); load: the feedback arm of the representative type-III network (about 0.5 pF ‖ 14 MΩ near the 1 MHz crossover) | At the nominal operating point (`tt`, 27 °C, 1.80 V), ngspice gives `gm(XM6)` = 80.11 µS. The two-stage Miller model cancels the feedforward zero at `Rz = 1/gm(XM6)` ≈ 12.48 kΩ. The fitted 4.86 kΩ raises the zero frequency but leaves it in the right half-plane at nominal. For #26, the minimum measured phase margin with the trial load is 53.8° across the grid. |
| 9 | Ports `vdd vss inn inp out ibias` | Ports `VDD VSS INP INN OUT IBIAS` | The two input positions are swapped. For negative feedback, wire the reference to pin 3 (non-inverting) and the feedback network to pin 4 (inverting). The ground port is named `VSS` because ngspice maps `gnd` to global ground inside a subcircuit. |
| 10 | Every MOSFET card carries `ad`/`as`/`pd`/`ps`/`nrd`/`nrs`/`sa`/`sb`/`sd`/`mult`/`m` from the symbol's default format | `L`, `W`, `nf` and `m` only; the resistor `L` and `m`; the capacitor `W`, `L`, `MF` and `m` | As in [`half_bridge`](../README.md#instance-parameters): the pinned combined library's defaults apply to everything else, and extracted junction geometry belongs in the post-layout netlist. `harness/erroramp.py` refuses a card that carries any of them. |

## What did not change

The topology is the sibling's: a differential pair with a current-mirror load,
driving a common-source second stage through a Miller `Rz`–`Cc` network, with
one external bias pin. The compensation network's position (first-stage
output to output), the class-A second stage and the bias-pin interface are
the sibling's design; `INP` is non-inverting and `INN` inverting, as there.

## The input range, and its margin

With a PMOS pair on this PDK the input range is bounded from above by the
tail's headroom: `VCM_max ≈ VDD − Vdsat_tail − VSG_pair`, and the standard
`pfet_01v8` has |Vth| ≈ 1.06 V at this length (≈ 1.14 V at `ss` / −40 °C in
the pinned models). Widening the pair lowers its `VSG` in weak inversion. At
480/1.5 µm the tap is inside the range at all 45 points, by 7.5 mV at the
worst one (`sf` / −40 °C / 1.71 V), where the tail has about 82 mV of `VDS`.
That margin is small, and `sim/error_amp/README.md` states what it does not
include.
