# DR-0002 — Clarify the wording of two grading conventions

**Status: RATIFIED** on merge of the pull request that carries this record
(issue #8, PR #18), after the reviews below and operator ratification.

- **Date**: 2026-12-25
- **Issue**: #8
- **Scope**: wording of ratified grading conventions in spec §0.4 and §0.5
  ([DR-0001](DR-0001-target-spec.md)). DR-0001 is not edited.
- **Review class**: the edit touches a row of the §0.4 grading table and
  ratified grading text, so whether it is a process record is unclear.
  Under `CLAUDE.md` it gets both the EE review and the market review.

## Problem

- §0.5 stated the rule for coverage between tested points twice: once for
  VIN, temperature and load, and again for load alone. It used
  "continuous-range", "full-load-range" and "full-range" for the same claim.
- In the §0.4 "Load step" row, the ≥ 20 cycle / ≥ 20 burst interval
  confirmation followed the band-crossing counting sentence, although it
  qualifies final entry into the band.

## Decision

1. The term is **continuous-range**.
2. §0.5 states the rule once, for VIN, temperature and load. It keeps the
   reporting of tested loads and their grades, the prescribed conditions
   including both modes and their transitions, the preservation of a
   resolved failure, the exclusion of the ±5 % `MODE` sweep as evidence,
   and both worked examples (load, and line or temperature).
3. In the "Load step" row, the confirmation now qualifies final entry. The
   counts (≥ 20 consecutive switching cycles in PWM, ≥ 20 complete burst
   intervals in PFM) and the crossing counting rule are unchanged.

The single statement in item 2 applies the wording about prescribed
conditions, a resolved failure and the `MODE` sweep, previously written
under the load paragraph, to VIN and temperature as well. DR-0001 and the
earlier text already required bounds over all three before a
continuous-range claim, so this states the same requirement.

## Effect

No number, limit or grading outcome changes. No tier row changes.

DR-0001 keeps its own wording ("continuous-load claim", "full-range
grade"); read both as the continuous-range claim where they refer to
`VACC`. Its "continuous-load claim" for `FSW` concerns a different row and
is unaffected.
