# Layout device-recognition smoke -- 20261225-183020-a798840b

Status: **PASS**. Run 2026-12-25T18:30:20+00:00 with klt 0.10.10 at `a798840becfaaf58afc60767ee10e6721539611d` (klayout 0.30.14) on sky130A `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` (resolved via search root: ~/.ciel). Curated deck `sky130`: `sha256:293a797ec83ffe99843aefb706a2af006bb4a99ebb918687cc7f4ada0c7fa257`, a released deck (a release label, not a DRC sign-off of these devices).

This is the layout harness's gating proof on sky130A -- one `sky130_fd_pr__nfet_g5v0d10v5` and one `sky130_fd_pr__pfet_g5v0d10v5` drawn with `klt gen` and composed with `klt gen-compose` -- not the buck's layout. No T1 item is claimed.

## Verdicts

| verdict | result | gated | what was seen |
|---|---|---|---|
| deck_info | pass | yes | klt deck info --deck sky130: 154 rule(s) enforced, 348 not modelled, released True |
| pdk_version | pass | yes | klt pdk find --pdk sky130A reports 'open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7' |
| gen_nfet5v | pass | yes | klt gen mos_array drew one nfet as smoke_nfet5v.gds with the hvi marker (sky130_fd_pr__nfet_g5v0d10v5) |
| gen_pfet5v | pass | yes | klt gen mos_array drew one pfet as smoke_pfet5v.gds with the hvi marker (sky130_fd_pr__pfet_g5v0d10v5) |
| compose | pass | yes | klt gen-compose placed the two blocks in a row and labelled 8 top-level nets as smoke_devices.gds |
| drc | pass | yes | klt drc --deck sky130: status 'clean_partial' (PARTIAL: drc.unmodeled_family:["hvi"], 30 rule(s) not modelled), 0 violation(s), 44 rule(s) checked |
| extract_devices | pass | yes | klt extract --pdk names nfet -> sky130_fd_pr__nfet_g5v0d10v5, pfet -> sky130_fd_pr__pfet_g5v0d10v5 |
| lvs_match | pass | yes | klt lvs against reference.spice (the reference names the two drawn devices): status 'match', 0 error(s), devices matched 2 |
| lvs_wrong_flavour | pass | yes | klt lvs against reference.wrong_flavour.spice (the NFET is a 1.8 V core device (sky130_fd_pr__nfet_01v8) where the layout drew the 5 V thick-oxide one): status 'mismatch', 6 error(s), devices matched 1 |
| lvs_wrong_connection | pass | yes | klt lvs against reference.wrong_connection.spice (the PFET gate is wired to the NFET drain net (ND) instead of PG): status 'mismatch', 3 error(s), devices matched 1 |
| lvs_missing_device | pass | yes | klt lvs against reference.missing_device.spice (the PFET is absent from the reference): status 'mismatch', 6 error(s), devices matched 1 |
| lvs_wrong_flavour_unchecked | pass | no | the same 1.8 V reference without compare_mos_flavour: status 'match' |
| no_host_paths | pass | yes | no report carries an absolute host path |

## What `klt extract --pdk` recognized

| deck class | model written | D G S B |
|---|---|---|
| nfet | `sky130_fd_pr__nfet_g5v0d10v5` | ND NG NS NB |
| pfet | `sky130_fd_pr__pfet_g5v0d10v5` | PD PG PS PB |

The `hvi` (75/20) marker is what selects the 5 V device: a layout without the marker binds the deck's default 1.8 V flavour.

`compare_mos_flavour` is what makes `klt lvs` refuse the wrong-flavour control: the same 1.8 V reference compares `match` without the flag and `mismatch` with it. Every LVS request this repo writes sets it.

## How far `klt drc` reaches on these devices

`klt drc --deck sky130` answered `clean_partial` with 0 violation(s): PARTIAL, not clean. The curated deck models 154 rules (44 of them applied to this stream) and lists 348 it does not model. Of those, 8 `hv.*`, 4 `hvi.*`, 14 `hvdifftap.*`, 2 `hvpoly.*`, 1 `hvnwel.*`, 1 `hvnwell.*` concern the 5 V devices' own rule families.

A `clean_partial` verdict does **not** establish that the thick-oxide devices meet their own design rules; it establishes that the rules the deck did apply found no more than the violation count above. No DRC sign-off for this block's devices exists.

As `klt drc` reported it (`drc.json`), verbatim:

- `status`: `clean_partial`
- `violation_count`: `0`
- `coverage.checked`: 44 rule ids
- `coverage.skipped`: `[{"id": "drc.unmodeled_family:[\"hvi\"]", "reason": "unmodeled_rule_family", "count": 30, "missing": ["Diffusion or tap inside hvi (75/20) is checked against the 1.8 V column only; the thick-oxide hvi, hvdifftap, hvpoly and hv.* rules are not transcribed by this deck. Check them with the PDK's own decks: klt drc --engine klayout --pdk sky130A --deck-var feol=true runs sky130A_mr.drc. The other listed checks and deck-qualified variants sit in sky130A.lydrc's FEOL block, which ships disabled (docs/cli/drc.md, 'Geometry-scoped unmodeled rule families'). Not transcribed: hv.diff.1, hv.diff.2, hv.diff.3a, hv.nwell.1, hv.poly.2, hv.poly.3, hv.poly.4, hv.poly.6, hvdifftap.14, hvdifftap.14a, hvdifftap.15a, hvdifftap.15b, hvdifftap.16, hvdifftap.17, hvdifftap.18, hvdifftap.19, hvdifftap.20, hvdifftap.21, hvdifftap.22, hvdifftap.23, hvdifftap.24, hvdifftap.25, hvi.1, hvi.2, hvi.2a, hvi.4, hvnwel.9, hvnwell.8, hvpoly.13, hvpoly.14."]}]`
- `coverage.voltage_domain_warnings`: `[{"marker": "75/20", "description": "hvi (75/20) marks sky130's 5V-gate/10.5V-drain thick-oxide voltage domain (see sky130.lvs's ngate_high_voltage/pgate_high_voltage). This curated deck models it for MOS device recognition/model binding (issue #1369: sky130_fd_pr__nfet_g5v0d10v5/pfet_g5v0d10v5 under --pdk) and for one DRC rule (nwell.enclosed.hvi.1, nwell.9, issue #3031); no other DRC rule here reads hvi, so every rule still applies its general-case threshold to geometry drawn inside hvi (e.g. diff.width.1 checks difftap.1's 0.15 um where the real DRM's medium-voltage column, difftap.14, requires 0.29 um -- not transcribed in this deck yet)."}]`
- `coverage.layers_in_stream_without_rules`: `["67/5"]`

Not transcribed by this deck (30 rules): `hv.diff.1`, `hv.diff.2`, `hv.diff.3a`, `hv.nwell.1`, `hv.poly.2`, `hv.poly.3`, `hv.poly.4`, `hv.poly.6`, `hvdifftap.14`, `hvdifftap.14a`, `hvdifftap.15a`, `hvdifftap.15b`, `hvdifftap.16`, `hvdifftap.17`, `hvdifftap.18`, `hvdifftap.19`, `hvdifftap.20`, `hvdifftap.21`, `hvdifftap.22`, `hvdifftap.23`, `hvdifftap.24`, `hvdifftap.25`, `hvi.1`, `hvi.2`, `hvi.2a`, `hvi.4`, `hvnwel.9`, `hvnwell.8`, `hvpoly.13`, `hvpoly.14`

## Reading the record

Every file beside this one is the run's own: `*.json` are verbatim `klt --format json` reports, `*.request.json` the request documents, `reference*.spice` the LVS references, `smoke_devices.gds` the composed stream and `record.json` the digests and verdicts (`provenance.klt` is the build; the pin it was checked against is layout/toolchain.json). Re-running the smoke writes a new record beside this one and never changes this one.
