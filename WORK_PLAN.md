# Work Plan

Backlog snapshot from GitHub issue and pull request labels, maintained by the Guide role.

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T01:12:55Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#42**: Characterize the 2 MHz oscillator and PWM ramp across C-full
- **#45**: Revise the gate-drive rail clamp to remove the DC overshoot and cut its ripple *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

- **#44**: Design the high-side current-limit sense and comparator — open PR #50 (held)

## In Progress

Issues currently being built (`loom:building`).

- **#42**: Characterize the 2 MHz oscillator and PWM ramp across C-full

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#50**: Add high-side current-limit sense and comparator (partial characterization, #44) *(held)*
- **#51**: Record the #42 oscillator and PWM ramp characterization across C-full

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

_None._

## Proposed

Issues carrying `loom:curated`.

- **#42**: Characterize the 2 MHz oscillator and PWM ramp across C-full *(curated)*
- **#44**: Design the high-side current-limit sense and comparator *(curated)*
- **#45**: Revise the gate-drive rail clamp to remove the DC overshoot and cut its ripple *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#38**: Share the graded point conversion for power-stage and error-amplifier records *(hermit)*
- **#52**: Reuse the shared wrdata reader for oscillator waveforms *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 1 |
| Held, no other bucket | 2 |
| PRs awaiting review | 2 |
| Approved PRs awaiting merge | 0 |
| Curated | 3 |
| Architect / Hermit proposals | 2 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
