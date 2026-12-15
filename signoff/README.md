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
verification PRs land; anything else is a malformed manifest. An item with no
pointer renders `unmet` / `no_evidence`, never `met`.

## Shape

| Key | Meaning |
|---|---|
| `block`, `kind` | The block and its kind (`analog`), which selects the analog column of the per-kind items. Both are read by the grader. |
| `pdk` | Declared for readers, since tiers are graded per block per PDK; the grader does not read it. |
| `evidence` | The per-item pointers. Empty at the `spec` stage: nothing is asserted that the repository has not produced. |

Add a pointer when an artifact lands: `"3": "layout/<record>/drc.json"`, or
`{"file": ..., "content_hash": "sha256:..."}` to pin the check to an input
revision. Keys are `"<item>"`, or `"<item>.analog"` for the per-kind items
(1, 2, 5, 7, 11). Paths resolve from the working directory, so run the
grader from the repository root.

## Repo hygiene

`repo_hygiene.py` is what CI (`.github/workflows/ci.yml`) runs on every
change: Python and JSON syntax, unfilled scaffold `FILL:` placeholders in
tracked repo-owned files, and the `README.md` status fence.

```
python3 signoff/repo_hygiene.py
python3 -m unittest discover -s sim/tests -p 'test_*.py'
```
