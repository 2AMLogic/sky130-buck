# Work Plan

Backlog snapshot from GitHub issue and pull request labels, maintained by the Guide role.

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T08:15:02Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#44**: Complete high-side current-limit characterization
- **#56**: Resolve the VDRV clamp start-up time against the SS row *(held)*
- **#59**: Collect the paired VDRV readiness records on a batch-capable worker *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

_None._

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

_None._

## Proposed

Issues carrying `loom:curated`.

- **#44**: Complete high-side current-limit characterization *(curated)*
- **#56**: Resolve the VDRV clamp start-up time against the SS row *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#38**: Share the graded point conversion for power-stage and error-amplifier records *(hermit)*
- **#52**: Reuse the shared wrdata reader for oscillator waveforms *(hermit)*
- **#57**: Share klt fleet submission across the half bridge and amplifier benches *(hermit)*
- **#58**: Use one PVT subset validator for the VIN and VDDC grids *(hermit)*
- **#61**: Share device parameter parsing and MOS override checks across the half bridge and error amplifier *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 3 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 0 |
| Held, no other bucket | 2 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 0 |
| Curated | 2 |
| Architect / Hermit proposals | 5 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
