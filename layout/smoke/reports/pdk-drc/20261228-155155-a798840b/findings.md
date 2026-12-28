# PDK-deck DRC on the smoke layout -- 20261228-155155-a798840b

Status: **PASS**. Run 2026-12-28T15:51:55+00:00 with klt 0.10.10 at `a798840becfaaf58afc60767ee10e6721539611d` (klayout module 0.30.14) on sky130A `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` (resolved via search root: ~/.ciel). The native decks ran under the standalone klayout 0.30.12 application; klt warns it was tested against klayout 0.30.14, so rule counts may differ from a run on that engine.

The layout under test is `smoke_devices.gds` of smoke record `20261225-183020-a798840b` (`bfff058d11ca7b738435415454b58acdd17ee02fd4afdcd5eba7f0d69ec25c93`): the two 5 V devices the curated deck answered `clean_partial` for. Not the buck's layout; no T1 item is claimed.

## Verdicts

| verdict | result | gated | what was seen |
|---|---|---|---|
| pdk_version | pass | yes | klt pdk find --pdk sky130A reports 'open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7' |
| smoke_layout | pass | yes | smoke_devices.gds is the stream of smoke record 20261225-183020-a798840b (bfff058d11ca), whose curated deck leaves 30 thick-oxide rules untranscribed; planted_hvdifftap14.gds is a lone 0.2 um x 2.0 um diff (65/20) rectangle enclosed in hvi (75/20), below the 0.29 um hvdifftap.14 minimum |
| pdk_decks | pass | yes | klt pdk decks --pdk sky130A: sky130A.lydrc (default, reads no global) and sky130A_mr.drc (reads beol, feol, floating_met, offgrid, seal, sram_exclude, thr) resolved and hashed |
| deck_switches | pass | yes | sky130A.feol.lydrc is sky130A.lydrc with line 46 set to true: FEOL = true, BEOL = true, OFFGRID = true; declares 28 of the 30 thick-oxide rules, has 1 commented out |
| drc_pdk_feol | pass | yes | klt drc drc_pdk_feol.request.json (sky130A.lydrc, FEOL = true on smoke_devices.gds): status 'coverage_unknown', 0 violation(s), thick-oxide rules flagged none |
| drc_pdk_feol_planted | pass | yes | klt drc drc_pdk_feol_planted.request.json (sky130A.lydrc, FEOL = true on planted_hvdifftap14.gds): status 'violations', 1 violation(s), thick-oxide rules flagged ['hvdifftap.14'] |
| drc_curated_planted | pass | yes | klt drc drc_curated_planted.request.json (curated sky130 on planted_hvdifftap14.gds): status 'clean_partial', 0 violation(s), thick-oxide rules flagged none |
| drc_pdk_shipped_planted | pass | yes | klt drc drc_pdk_shipped_planted.request.json (sky130A.lydrc as shipped on planted_hvdifftap14.gds): status 'coverage_unknown', 0 violation(s), thick-oxide rules flagged none |
| drc_pdk_mr_planted | pass | yes | klt drc drc_pdk_mr_planted.request.json (sky130A_mr.drc on planted_hvdifftap14.gds): status 'coverage_unknown', 0 violation(s), thick-oxide rules flagged none |
| no_host_paths | pass | yes | no report carries an absolute host path |

## The deck as run

| role | name | where / what | sha256 |
|---|---|---|---|
| source deck | `sky130A.lydrc` | `$PDK_ROOT/sky130A/libs.tech/klayout/drc/sky130A.lydrc` | `81cf4f998fc6fb6925ccc8618afba3dc8530058db1d0e31dc1f6ad5299e52372` |
| deck as run | `sky130A.feol.lydrc` | a copy of the source with one line changed | `efa5c6c99d43d7311219f4ca62e8ae27d726f816aa967941eac5dffe4d0b7f30` |

The change, exactly (line 46 of the source):

```diff
--- sky130A.lydrc
+++ sky130A.feol.lydrc
@@ -46 +46 @@
-FEOL    = false # front-end-of-line checks
+FEOL    = true # front-end-of-line checks
```

The switches are Ruby constants the deck assigns; it reads no script global, so `--deck-var` cannot reach them. As the deck as run sets them: `FEOL = true`, `BEOL = true`, `OFFGRID = true`.

## The smoke layout on that deck

`sky130A.feol.lydrc` answered `coverage_unknown` with 0 violation(s). `coverage_unknown` is the native engine's word for a zero-finding run whose rule execution it cannot measure: klt does not know which rules an external deck ran, so this is recorded as `coverage_unknown`, not as `clean`. The deck declared 28 of the 30 thick-oxide rule ids the curated deck leaves untranscribed.

## The planted thick-oxide violation

`planted_hvdifftap14.gds` is a lone 0.2 um x 2.0 um diff (65/20) rectangle enclosed in hvi (75/20), below the 0.29 um hvdifftap.14 minimum. What each deck answered on it:

| deck | switches | status | violations | thick-oxide rules flagged | of the thick-oxide rules declared |
|---|---|---|---|---|---|
| `sky130A.lydrc, FEOL = true` | FEOL = true, BEOL = true, OFFGRID = true (constants in the deck as run) | `violations` | 1 | `hvdifftap.14` | 28 |
| `curated sky130` | n/a (curated deck) | `clean_partial` | 0 | none | 0 |
| `sky130A.lydrc as shipped` | --deck-var feol, beol, offgrid = true, which this deck does not read; klt recorded options {"beol": "true", "feol": "true", "offgrid": "true"} | `coverage_unknown` | 0 | none | 0 |
| `sky130A_mr.drc` | --deck-var feol = true, which selects this deck; klt adds beol and offgrid = true; klt recorded options {"beol": "true", "feol": "true", "offgrid": "true"} | `coverage_unknown` | 0 | none | 2 |

Proven to execute, by the planted violation: `hvdifftap.14`. A rule id a deck declares is not proof the rule is faithful to the DRM. For example, `sky130A.lydrc` line 730 declares `hvpoly.13` with a 0.35 um space check while its message says a 0.5 um gate length:

    diff.not(poly).edges.and(gate.and(hvi).edges).space(0.35, euclidian).output("hvpoly.13", "hvpoly.13: min. hvi gate length : 0.5um").

klt warned on `sky130A_mr.drc`: (deck_globals_not_supplied) deck sky130A_mr.drc reads -rd global(s) [seal, thr] and no --deck-var supplied any of them; rule groups gated on them may silently not run (coverage can be reported as unknown, as in issue #1302). Run `klt pdk decks` to see each deck's globals and defaults. Static heuristic scan: a listed global may be harmless.

## Which deck checks each untranscribed rule

| rule | declared by | sky130A.lydrc line | note |
|---|---|---|---|
| `hv.diff.1` | `sky130A.lydrc, FEOL = true` | 795 | -- |
| `hv.diff.2` | `sky130A.lydrc, FEOL = true` | 796 | -- |
| `hv.diff.3a` | `sky130A.lydrc, FEOL = true` | 797 | -- |
| `hv.nwell.1` | `sky130A.lydrc, FEOL = true` | 794 | -- |
| `hv.poly.2` | `sky130A.lydrc, FEOL = true` | 799 | -- |
| `hv.poly.3` | `sky130A.lydrc, FEOL = true` | 800 | -- |
| `hv.poly.4` | `sky130A.lydrc, FEOL = true` | 801 | -- |
| `hv.poly.6` | none | -- | commented out in sky130A.lydrc at line 802 |
| `hvdifftap.14` | `sky130A.lydrc, FEOL = true` | 715 | -- |
| `hvdifftap.14a` | `sky130A.lydrc, FEOL = true` | 716 | -- |
| `hvdifftap.15a` | `sky130A.lydrc, FEOL = true` | 717 | -- |
| `hvdifftap.15b` | `sky130A.lydrc, FEOL = true` | 718 | -- |
| `hvdifftap.16` | `sky130A.lydrc, FEOL = true` | 719 | -- |
| `hvdifftap.17` | `sky130A.lydrc, FEOL = true` | 720 | -- |
| `hvdifftap.18` | `sky130A.lydrc, FEOL = true` | 721 | -- |
| `hvdifftap.19` | `sky130A.lydrc, FEOL = true` | 722 | -- |
| `hvdifftap.20` | `sky130A.lydrc, FEOL = true` | 723 | -- |
| `hvdifftap.21` | `sky130A.lydrc, FEOL = true` | 724 | -- |
| `hvdifftap.22` | `sky130A.lydrc, FEOL = true` | 726 | -- |
| `hvdifftap.23` | `sky130A.lydrc, FEOL = true` | 727 | -- |
| `hvdifftap.24` | `sky130A.lydrc, FEOL = true` | 728 | -- |
| `hvdifftap.25` | `sky130A.lydrc, FEOL = true` | 729 | -- |
| `hvi.1` | `sky130A.lydrc, FEOL = true`, `sky130A_mr.drc` | 709 | -- |
| `hvi.2` | `sky130A.lydrc, FEOL = true` | 710 | -- |
| `hvi.2a` | `sky130A_mr.drc` | -- | not in sky130A.lydrc; only sky130A_mr.drc declares it |
| `hvi.4` | `sky130A.lydrc, FEOL = true` | 711 | -- |
| `hvnwel.9` | `sky130A.lydrc, FEOL = true` | 713 | -- |
| `hvnwell.8` | `sky130A.lydrc, FEOL = true` | 712 | -- |
| `hvpoly.13` | `sky130A.lydrc, FEOL = true` | 730 | -- |
| `hvpoly.14` | `sky130A.lydrc, FEOL = true` | 731 | -- |

Checked by no deck here: `hv.poly.6`. Only in `sky130A_mr.drc`: `hvi.2a`. The curated `sky130` deck lists all 30 as unmodeled, so it checks none of them.

## Reading the record

Every file beside this one is the run's own: `*.json` are verbatim `klt --format json` reports, `*.request.json` the request documents, `smoke_devices.gds` the smoke layout copied from its own record, `planted_hvdifftap14.gds` the planted violation and `record.json` the digests and verdicts. The deck copies the requests name (`sky130A.feol.lydrc`, `sky130A.lydrc`) are the PDK's bytes and are not committed; their digests and the one-line diff above say exactly what ran. Re-running writes a new record beside this one and never changes this one.
