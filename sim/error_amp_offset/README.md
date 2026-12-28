# error_amp_offset

The error amplifier's input-referred offset under local mismatch, at one
cell of spec §0.5: **N = 300 draws of the `tt_mm` section at 27 °C, VDDC
1.80 V and 0.6 V input common mode** (the DR-0001 §5.1 tap), seeds 1–300,
each a deck with its own `.option rndseed`, and **the same 300 seeds with
mismatch off** (the plain `tt` section) as the control. The figure is
compared with the DR-0001 §5.1 allocation for the error amplifier's input
offset, 3σ ≤ 1.8 mV (σ ≤ 0.6 mV). It is design-stage evidence for the
committed schematic ([`design/error_amp/`](../../design/error_amp/ERROR_AMP.md));
it does not grade `VACC`, which stays proposed, and it is one cell, not the
nine the spec's statistical matrix names.

| Path | What it is |
|---|---|
| `testbench/tb.json` | The manifest: `corners: ["tt_mm"]`, the operating point only, the same `measure` entries as the characterization bench's offset. |
| `testbench/offset.spice` | The bench fragment: the measured copy of [`../error_amp/testbench/erroramp.spice`](../error_amp/testbench/erroramp.spice) alone, on its own supply and bias sources. The characterization bench's two input-range copies are independent subcircuits on their own supplies and do not enter this operating point; they are left out so each of the 600 decks is the operating point alone. |
| `records/<record-id>.md` | The append-only record; `records/LATEST` names the newest. |
| `corners/<record-id>/` | The evidence bundle: every draw's deck and log (`mm_<seed>.*`, `ctrl_<seed>.*`), `samples.json` with both cohorts in seed order, the `klt sim` report, the frozen manifest and fragment and a copy of the design netlist. |

## Run it

From `sim/`:

```
python3 -m harness.cli erroramp-offset --n 300 --seed 1   # the committed record's cohort, on the fleet
python3 -m harness.cli erroramp-offset                    # the default cohort, N = 400 from seed 1
```

The cell is a grid of 2N decks and runs on the fleet only (a `klt sim`
`decks` request with `--wait-for-capacity 600`; the worker PDK stamp and
engine are checked against `sim/toolchain.json` before the record is
written). `--n` below 300 is refused: spec §0.5 asks N ≥ 300 per cell.
Exit status is the record's verdict: `0` when the cohort is complete, the
enabled draws differ, the control shows no spread and 3σ is within the
allocation; `1` otherwise.

## Method

- **Mismatch source.** The pinned library's `tt_mm` section sets
  `MC_MM_SWITCH = 1`, which enables the per-instance `AGAUSS` term in every
  MOSFET's `delvto` (`sw_mm_vth0 / √(WL)` with `sw_mm_vth0` = 3.356 mV·µm
  for `nfet_01v8` and 5.856 mV·µm for `pfet_01v8` in `models_global.spice`)
  and in the MIM capacitor's area. The mobility and oxide terms are
  commented out in the pinned models, so the draw is on Vth0 (and the
  capacitor) only: no current-factor mismatch is drawn.
- **One draw per deck.** ngspice evaluates the `AGAUSS` terms once per
  instance when it elaborates the circuit, so a draw is a deck: the
  harness composes the operating-point deck exactly as the
  characterization bench's and inserts `.option rndseed=<seed>` ahead of
  the circuit. Seeds 1–300 are the enabled cohort; the control repeats
  them at `tt`, where the term is multiplied by zero whatever the seed.
- **Measured.** v(OUT) − v(INP) of the unity-gain-feedback buffer at the
  tap: the input-referred offset, sign such that the output sits at the
  tap plus its value.
- **Statistics.** N, the sample mean, the sample standard deviation s
  (denominator N − 1, spec §0.5's σ), 3s and |mean| + 3s, in volts; min
  and max; and the control's spread (max − min), which must be exactly
  zero.

## Reading the record (`records/LATEST`)

Record `20261228-200334-9175576` (480/1.5 µm input pair):

| Quantity | Enabled (`tt_mm`) | Control (`tt`, same seeds) |
|---|---|---|
| N completed | 300 | 300 |
| Mean | −0.201 mV | −0.216 mV |
| s (N − 1) | 0.475 mV | 0 |
| 3s | **1.427 mV** | 0 |
| \|mean\| + 3s | 1.628 mV | 0.216 mV |
| Min / max | −1.67 / +1.29 mV | −0.216 mV |

- **3σ = 1.427 mV against 1.8 mV**: within the allocation by 21 %; the
  standard error of s at N = 300 is about 4 %.
- **|mean| + 3σ = 1.628 mV**, also inside it, including the topology's
  systematic offset (the control's value).
- **The control has zero spread** to the printed precision, and the 300
  enabled draws are all distinct.
- The pair's own Vth σ by the model's coefficient is √2 × 5.856 / √720 ≈
  0.31 mV. The measured 0.475 mV also carries the NMOS mirror's and the
  second stage's mismatch, so a larger pair now buys less than before.

It supersedes `20261228-184240-2e8455c` (240/1.5 µm pair, 3σ = 1.727 mV,
|mean| + 3σ = 1.927 mV) because the schematic changed.
