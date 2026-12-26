# signoff

`block-manifest.json` is this block's `klt signoff` manifest: what
[`klt signoff --manifest`](https://github.com/2AMLogic/klayout-tools/blob/main/docs/design-evidence-tiers.md)
grades the T1 evidence-tier checklist against.

## Grade it

From the repository root, with `klt` installed:

```
klt signoff --manifest signoff/block-manifest.json
```

Exit 0 is `tier: T1` (every T1 item met); exit 3 is a successful run with at
least one item `unmet`, which is the honest result until the design and
verification PRs land (today only item 10 is `met`); anything else is a malformed manifest. An item with no
pointer renders `unmet` / `no_evidence`, never `met`.

## Shape

| Key | Meaning |
|---|---|
| `block`, `kind` | The block and its kind (`analog`), which selects the analog column of the per-kind items. Both are read by the grader. |
| `pdk` | Declared for readers, since tiers are graded per block per PDK; the grader does not read it. |
| `evidence` | The per-item pointers. Item 10 only at the `spec` stage: nothing is asserted that the repository has not produced. Item 9 stays unmet, since the only bench is an ideal-switch smoke that claims no spec row. |

Add a pointer when an artifact lands: `"3": "layout/<record>/drc.json"`, or
`{"file": ..., "content_hash": "sha256:..."}` to pin the check to an input
revision. Keys are `"<item>"`, or `"<item>.analog"` for the per-kind items
(1, 2, 5, 7, 11). Paths resolve from the working directory, so run the
grader from the repository root.

## Repo hygiene

`repo_hygiene.py` checks Python and JSON syntax, unfilled scaffold `FILL:`
placeholders in tracked repo-owned files, the `README.md` status fence and
reproduction section, and that no `package.json` script is a stub. CI runs it
and the unit tests through one command:

```
npm run check:ci
```

## Item 10 and the committed report

| File | What it is |
|---|---|
| `item10-inventory.json` | What item 10 attests: `README.md` (presence), `LICENSE` and `package.json` (bytes), `.github/workflows/ci.yml` (parsed YAML) and the `npm run check:ci` check. |
| `item10.json` | The envelope `klt signoff --attest 10` minted from the inventory. |
| `signoff-report.json` | The graded report for `block-manifest.json`. |

CI re-checks both with klayout-tools 0.10.10 and fails on drift. A change to
`LICENSE` or `package.json`, to the meaning of `ci.yml` (comments and layout do not count) or to
the inventory needs a new envelope, pin and report, in a PR whose stated
subject is that change. Do not re-mint only to clear a red check.

```
KLT="uvx --from klayout-tools==0.10.10 klt"
$KLT signoff --attest 10 --inventory signoff/item10-inventory.json -o signoff/item10.json
# set evidence."10".content_hash in block-manifest.json to the inventory's sha256sum
$KLT signoff --manifest signoff/block-manifest.json --format json -o signoff/signoff-report.json
```

To change the klayout-tools release, update it here, in `README.md` and in
`ci.yml`, then re-run the commands above.
