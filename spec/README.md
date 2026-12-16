# spec

Target specification and decision records.

- [Target specification](target-spec.md) — the grading conventions, fixtures
  and `PVT` and `MC` matrices are ratified through issue #1 and
  [DR-0001](decision-records/DR-0001-target-spec.md). The converter targets
  remain proposed. The repository README summarizes each row and its status.
- `decision-records/` — one record per decision (`DR-NNNN-<slug>.md`),
  append-only: a later record supersedes, never edits, an earlier one.

Changing a number in `target-spec.md` needs a new decision record. Agents do
not relax the ratified spec to make a result pass (`CLAUDE.md`).
