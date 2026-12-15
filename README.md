# sky130-buck

A Synchronous buck DC-DC converter on the [sky130](https://github.com/google/skywater-pdk) open PDK,
designed by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the open-source
flow — xschem + ngspice, with layout, DRC, and LVS through klayout-tools.

It steps a 3.3 V–5.0 V input rail down to a regulated low-voltage core supply using integrated high-side/low-side power FETs, dead-time gate drive, and feedback control with an off-chip inductor and output capacitor.

## Status

```
Area (measured, post-layout): not yet measured
Design stage: spec
```

<!-- The two fields above are correct as they stand for a repo where nothing is
     built yet, so there is nothing to fill in here — only to keep current. They
     are a fixed-location summary a chip-level integrator reads without parsing
     the prose below, so the keys, their spelling, and their order do not change.

     Area (measured, post-layout): the as-built area of a DRC-clean,
     LVS-matched layout, as a number with units (e.g. 1.059 mm²), taken from
     this repo's own committed measurement. Never a target, a plan, or an
     estimate — the ratified bound is the AREA row of the target-specification
     table below. Until a layout exists, the literal "not yet measured".

     Design stage: exactly one token, from this ladder, in order —
     spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon
     — describing what this repo has produced and recorded evidence for, never
     what it is aiming at. One token; not a range, not a hedge, not prose. -->

**Just opened, specification phase.** Nothing is designed yet, nothing has been
taped out, and nothing has been measured.

**Not being built yet:**
- **On-die power inductor.** Uses an explicitly modeled off-chip SMD inductor and output capacitor (ESR/ESL included in every loop and efficiency testbench).
- **Multi-phase current sharing.** Single-phase converter macro only.
- **Digital PMBus/I2C telemetry wrapper** until analog closed-loop line/load transient, ripple, and efficiency sign-off close across PVT.

## Built agent-native

Every specification, decision record, testbench, and line of documentation in
this repo is produced by AI agents working from a ratified spec and an
append-only evidence trail — not human-authored work that agents merely
assisted with. Verification is the product: every claim traces to a recorded
result. Where the agents hit friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) — that friction gets
filed as a public issue against the tool itself, so the fix benefits everyone
using sky130, not just this repo.

## Target specification (DRAFT — engineering to ratify, see issue #1)

| Parameter | Target | Stretch |
|---|---|---|
| Input voltage (`VIN`) | 3.0 V – 5.5 V (using `sky130` 5 V I/O devices in the power stage and level shifters) | — |
| Regulated output (`VOUT`) | 1.8 V nominal (programmable / divider-set 1.0 V – 2.5 V) | — |
| Continuous load current | 0 – 250 mA | 500 mA |
| Switching frequency | 2.0 MHz ± 15% across PVT | 4.0 MHz |
| Peak conversion efficiency | ≥ 86% at 3.3 V → 1.8 V, 100 mA (with specified external L/C ESR) | ≥ 90% |
| Output voltage ripple (CCM) | ≤ 20 mVpp steady-state | ≤ 10 mVpp |
| Quiescent current (no-load / PFM) | ≤ 60 µA | ≤ 25 µA |
| Area (macro incl. power switches) | ≤ 0.65 mm² | ≤ 0.40 mm² |

Issue #1 takes this target spec through review. A separate EE reviewer and a
separate market reviewer, neither the author of the PR or of the design, read centrally pinned
instructions and record their reviews against the PR's current head; the
operator then ratifies, and the `2am/ratification` status turns green. The
review instructions are not stored in this repo, and a new push to the PR
starts the reviews over.

## Repo layout

```
design/        schematics (xschem)
layout/        physical verification (DRC/LVS) + its tooling; artifact locations set by the adopted flow
measurements/  silicon characterization (empty until tape-out)
sim/           analog testbenches + PVT corner results
spec/          ratified spec + decision records
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
