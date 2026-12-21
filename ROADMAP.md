# Roadmap

`sky130-buck` is an open-source canary block: a single-phase synchronous buck
DC-DC converter on the sky130 open PDK, designed and verified by AI agents with
xschem, ngspice and klayout-tools ([README](README.md), [CLAUDE.md](CLAUDE.md)).
It is driving toward T1 (sim-validated) evidence: all 11 items of the
klayout-tools design-evidence checklist met against a ratified target spec, as
graded by `klt signoff --manifest signoff/block-manifest.json`
([signoff/README.md](signoff/README.md), #4). Its second job is the friction
protocol: every klayout-tools gap met on the way is filed, generically, against
the tool ([CLAUDE.md](CLAUDE.md)).

Status as of 2026-12-21, `main` @ `79c7540`. This file orders the work. It is
not evidence and not the spec: the evidence of record is the status fence in
[README.md](README.md), [`signoff/block-manifest.json`](signoff/block-manifest.json)
and the append-only records under `sim/<slug>/records/`; the spec of record is
`spec/` once #1 closes. `WORK_PLAN.md` is a generated snapshot of the tracker.

## Where it stands

- **Design stage: `spec`. Area: not yet measured.** Nothing is designed,
  nothing is taped out, nothing is measured ([README §Status](README.md#status)).
- **No ratified spec on `main`.** The README target table is marked DRAFT and
  [`spec/`](spec/README.md) is empty until #1 closes.
- **No T1 item is evidenced.** `signoff/block-manifest.json` has an empty
  `evidence` map, so the grader's honest result is `unmet` on every item
  ([signoff/README.md](signoff/README.md)).
- **Done on `main`:**
  - Signoff manifest, CI workflow and repo-hygiene checks (#2, PR #5).
  - Simulation harness with this block's extensions: buck measurement helpers,
    the external LC parasitic fixture, an ideal-switch smoke bench, and the
    5-corner x 3-temperature x 4-VIN (60-point) corner wiring against a pinned
    PDK and ngspice (#3, PR #7; [sim/README.md](sim/README.md)). The smoke
    bench checks the toolchain and measurement pipeline; it writes no evidence
    and claims no spec row.
- [`sim/limits.json`](sim/limits.json) holds provisional thresholds only;
  nothing in it is a spec limit ([sim/README.md](sim/README.md)).
- `design/`, `layout/` (beyond its toolchain pin) and `measurements/` are empty.

The T1 tracker (#4) still lists items 9 and 10 as "in intake" at #3 and #2.
Both issues have since closed, but no manifest pointer claims either item, so
the grader still renders them `unmet`.

## Now

- **Ratify the target spec (#1, PR #6).** The one `loom:very-important` item.
  PR #6 adds `spec/target-spec.md`, `spec/decision-records/DR-0001-target-spec.md`
  and a row-for-row README table. It is approved and held for ratification:
  per [CLAUDE.md](CLAUDE.md), a spec change needs an EE review and a market
  review by distinct non-authors against the current head, then the operator
  ratifies and `2am/ratification` turns green. Nothing else in the repository
  can proceed to a spec claim until this merges.

## Next

- **Sharpen the ratified grading conventions (#8).** Three conservative or
  editorial fixes (gain-margin proof threshold, `VACC` coverage wording, the
  load-step confirmation clause). Build after PR #6 merges; it is a spec change
  and needs its own decision record and both reviews.
- **Move the design stage from `spec` to `schematic-sim`.** The ladder is
  `spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon`
  ([README §Status](README.md#status)). The first step after ratification is
  design sources (T1 item 1) and spec-claiming testbenches with full-PVT
  results (T1 items 5 and 9), which land in `design/` and `sim/` once the spec
  is ratified ([sim/README.md](sim/README.md), #4). No issue exists for this
  work yet; see the open questions.
- **Replace the provisional `sim/limits.json` thresholds with the ratified
  limits** once #1 closes ([sim/README.md](sim/README.md)).

## Later

In T1 checklist order (#4), each blocked on the step before it:

- Monte Carlo statistical evidence (item 6).
- Reproducible layout, DRC clean and LVS clean through `klt` (items 2, 3, 4),
  taking the stage to `layout-DRC-LVS-clean` and giving the README its first
  measured area.
- Structural power delivery: PDN, power connectivity, `klt erc` (item 11).
- Post-layout RC-extracted verification (item 7), stage `extracted-verified`.
  Power-stage `R_on` and efficiency claims must include extracted metal
  routing resistance ([CLAUDE.md](CLAUDE.md)).
- Characterization report (item 8), then a manifest pointer for every item so
  `klt signoff` exits 0 and #4 closes.

Standing constraints on all of the above ([CLAUDE.md](CLAUDE.md)): no claim
without a testbench; results are append-only; agents do not relax the ratified
spec to make a result pass; every switch-node, gate-drive and high-voltage
sense transistor uses 5 V-rated devices with explicit overvoltage assertions
in `sim/`.

## Blocked and waiting

| Item | Blocker |
|---|---|
| PR #6 (closes #1) | Ratification hold: EE and market reviews on the current head, then operator ratification (#9 digest) |
| #8 grading-convention fixes | PR #6 merging; the text it edits exists only on that branch |
| #4 T1 tracker, items 1 to 8 and 11 | #1 (ratified spec) |
| `measurements/` | Tape-out ([measurements/README.md](measurements/README.md)) |

## Not planned

From [README §Status](README.md#status), "Not being built yet":

- **On-die power inductor.** The inductor and output capacitor are off-chip
  and explicitly modeled, with ESR/ESL in every loop and efficiency testbench.
- **Multi-phase current sharing.** Single-phase converter macro only.
- **Digital PMBus/I2C telemetry wrapper**, until analog closed-loop line/load
  transient, ripple and efficiency sign-off close across PVT.

## Open direction questions

1. PR #6 ratifies the grading conventions, corner sets, fixtures and PVT/MC
   matrices but leaves the other 30 spec row IDs "proposed". After it merges,
   may schematic and testbench work start against proposed rows, or must the
   rows themselves be ratified first?
2. No issue exists for anything after the spec. Once #1 closes, should the T1
   items in #4 be filed as one epic in checklist order, or opened one stage at
   a time as each stage's evidence lands?
3. Is T1 (sim-validated) the end state for this block, or is a tape-out
   intended? The stage ladder ends at `silicon` and `measurements/` waits on
   tape-out, but nothing in the repository commits to one.
4. The digital PMBus/I2C telemetry wrapper is deferred "until" analog sign-off
   closes. Is it planned after that point, or simply out of scope?
5. CLAUDE.md's harness bootstrap asks for the sibling switching-converter
   testbench suite (ripple, efficiency, line/load step, dead-time
   shoot-through) to be copied in; #3 delivered measurement helpers, the LC
   fixture and a smoke bench. Should the remaining benches be ported now, ahead
   of the schematic, or written against the design once it exists?
