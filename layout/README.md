# layout

Physical verification (DRC/LVS) and its tooling, on sky130A through
[klayout-tools](https://github.com/2AMLogic/klayout-tools) (`klt`). Nothing
here is the buck's layout: no schematic exists yet, so nothing here is DRC or
LVS evidence for the block and no T1 item (#4) is claimed. What exists is the
toolchain, pinned and proven on the two 5 V devices the power stage must use.

| Path | What it is |
|---|---|
| `toolchain.json` | The klt / klayout pin: the exact `klt` build every layout/ runner verifies against, the subcommands they invoke, and the `klayout` floor. Its `_comment` is append-only (a new paragraph per pin bump, never an edit). |
| `toolchain_pin.py` | The one shared check every layout/ runner imports before it does anything (`require_pinned()`), and a CLI: `python3 layout/toolchain_pin.py [--json]`. |
| `smoke/run_smoke.py` | The device-recognition smoke: draws one `sky130_fd_pr__nfet_g5v0d10v5` and one `pfet_g5v0d10v5` with `klt gen`, composes them, and runs `klt drc` / `extract` / `lvs` with three planted LVS corruptions as negative controls. The DRC gate takes zero violations with either `clean` or a `clean_partial` whose unchecked rule families are all named in `DISCLOSED_UNCHECKED`. |
| `smoke/reports/<record-id>/` | Append-only evidence: one directory per run, `findings.md` and `record.json` beside every raw report, the stream, the references and the request documents. `smoke/reports/LATEST` names the newest. |
| `tests/` | Hermetic `unittest`: the pin against a stand-in `klt`, and the committed record re-derived from its raw reports. No `klt`, no PDK; CI runs them. |

## The pin

`layout/toolchain_pin.py` is checked, not merely recorded. It reads
`klt --help` for every `klt_required_commands` entry, `klt version --format
json` for the pinned commit and a clean checkout, and the `klayout` release
`klt` runs on against `klayout_package_min`. Exit 0 when every check holds; 1
when `klt` cannot run or lacks a required subcommand (a tooling error: the
runner needs it, and the message names the install command); 2 for a
malformed pin; 3 for drift, a build that is not the pinned one.

The pin names klayout-tools 0.10.10 on PyPI, whose `klt version --format
json` reports commit `a798840becfaaf58afc60767ee10e6721539611d`. The exact
build is enforced through that commit, never through the release label. A
fleet worker's `klt` moves forward on its own schedule, so a moved build is
refused (exit 3) until the smoke is re-run on it and the pin bumped with its
append-only paragraph. That is deliberate: a deck or report taken on a
different build is not comparable with the records under `smoke/reports/`.

## Running it

From the repository root, with a sky130A install resolvable (`~/.ciel/sky130A`,
the pin `sim/pdk.json` names). If the `klt` on `PATH` is not the pinned
build, leave it in place and pass the pinned release to any runner:

```
python3 layout/toolchain_pin.py --klt "uvx --from klayout-tools==0.10.10 klt"
python3 layout/smoke/run_smoke.py --klt "uvx --from klayout-tools==0.10.10 klt"
python3 -m unittest discover -s layout/tests -p 'test_*.py'    # hermetic
```

Each run writes a new record and never changes an earlier one. A run that
replaces an earlier record as the current evidence names it and says why, as
the evidence under `sim/` does:

```
python3 layout/smoke/run_smoke.py --supersedes <record-id> --because "why"
```

The tests need no `klt`: they re-derive every verdict of the newest record
from the raw report beside it, using the runner's own gates, and check those
gates against planted faults.

## What the smoke found

The record under `smoke/reports/LATEST` is the evidence; in short, on klt
`0.10.10` (`a798840becfa`), klayout 0.30.14 and open_pdks `f6eeac7dad`:

- **Device recognition works.** `klt extract --pdk sky130A` writes
  `sky130_fd_pr__nfet_g5v0d10v5` and `sky130_fd_pr__pfet_g5v0d10v5` for the
  two devices: the `hvi` (75/20) marker selects the 5 V FET. `klt lvs`
  matches that layout against a reference written in the PDK's simulation
  form (2 of 2 devices, 8 of 8 pins) and refuses a reference that substitutes
  a 1.8 V FET, miswires the PFET gate, or drops the PFET.
- **`compare_mos_flavour` is load-bearing.** The same 1.8 V reference
  *matches* the 5 V layout without it. Every LVS request this repo writes
  sets it (and `anchor_top_level_pins`).
- **Only `L` and `W` were compared** on each FET. The report's
  `device_parameter_coverage` lists `AS`, `AD`, `PS` and `PD` as
  `not_compared` (`"reason": "secondary"`).
- **`klt drc` is `clean_partial`, and that is not a sign-off.** See below.

### Which DRC rules cover the 5 V devices, and which do not

`klt drc --deck sky130` answered `"status": "clean_partial"` with
`"violation_count": 0`. The record keeps that status as it is: a partial
result is recorded as partial, never as clean, and the gate refuses a `clean`
status that comes with skipped rules. As the report states its own coverage
(`drc.json` in the record):

| Field | Value |
|---|---|
| `status` | `"clean_partial"` |
| `violation_count` | `0` |
| `coverage.checked` | 44 rule ids (the table below) |
| `coverage.skipped` | `[{"id": "drc.unmodeled_family:[\"hvi\"]", "reason": "unmodeled_rule_family", "count": 30, "missing": [...]}]` |
| `coverage.voltage_domain_warnings` | one entry, `"marker": "75/20"` (quoted below) |
| `coverage.unmodeled_rules` | 348 rule ids |
| `coverage.layers_in_stream_without_rules` | `["67/5"]` |
| `coverage.known` / `nothing_checked` / `unknown` / `unchecked_rules` | `true` / `false` / `[]` / `[]` |

The curated deck enforces 154 rules (`klt deck info`: `"enforced_rule_count":
154`, `"released": true`, content hash `293a797e…`); 44 of them applied to
this stream. **The rules that ran** (`coverage.checked`, by rule family):

| Family | Rules |
|---|---|
| `diff` | `angle.1`, `enclosing.licon.1`, `ongrid.1`, `space.1`, `width.1` |
| `tap` | `angle.1`, `enclosed.nwell.1`, `enclosing.licon.1`, `ongrid.1`, `space.1`, `width.1` |
| `nwell` | `angle.1`, `enclosed.hvi.1`, `ongrid.1`, `space.1`, `width.1` |
| `poly` | `angle.1`, `enclosing.licon.1`, `endcap.diff.1`, `ongrid.1`, `space.1`, `width.1` |
| `nsdm`, `psdm` | `angle.1`, `ongrid.1`, `space.1`, `width.1` each |
| `li1` | `angle.1`, `enclosing.licon1.1`, `ongrid.1`, `space.1`, `width.1` |
| `licon1` | `angle.1`, `ongrid.1`, `width.1` |
| `npc` | `angle.1`, `ongrid.1`, `space.1`, `width.1` |
| `hvi` | `angle.1`, `ongrid.1` (the marker's own geometry) |

Only three of those read the `hvi` marker: `hvi.angle.1`, `hvi.ongrid.1` and
`nwell.enclosed.hvi.1`. **The rules that did not run** are the thick-oxide
ones the 5 V devices are drawn for. `coverage.skipped[0].missing` says so
itself, and names them (30):

> Diffusion or tap inside hvi (75/20) is checked against the 1.8 V column
> only; the thick-oxide hvi, hvdifftap, hvpoly and hv.* rules are not
> transcribed by this deck. […] Not transcribed: hv.diff.1, hv.diff.2,
> hv.diff.3a, hv.nwell.1, hv.poly.2, hv.poly.3, hv.poly.4, hv.poly.6,
> hvdifftap.14, hvdifftap.14a, hvdifftap.15a, hvdifftap.15b, hvdifftap.16,
> hvdifftap.17, hvdifftap.18, hvdifftap.19, hvdifftap.20, hvdifftap.21,
> hvdifftap.22, hvdifftap.23, hvdifftap.24, hvdifftap.25, hvi.1, hvi.2,
> hvi.2a, hvi.4, hvnwel.9, hvnwell.8, hvpoly.13, hvpoly.14.

And the rules that did run still use the 1.8 V thresholds inside the 5 V
domain. `coverage.voltage_domain_warnings[0].description`:

> hvi (75/20) marks sky130's 5V-gate/10.5V-drain thick-oxide voltage domain
> (see sky130.lvs's ngate_high_voltage/pgate_high_voltage). This curated deck
> models it for MOS device recognition/model binding (issue #1369:
> sky130_fd_pr__nfet_g5v0d10v5/pfet_g5v0d10v5 under --pdk) and for one DRC
> rule (nwell.enclosed.hvi.1, nwell.9, issue #3031); no other DRC rule here
> reads hvi, so every rule still applies its general-case threshold to
> geometry drawn inside hvi (e.g. diff.width.1 checks difftap.1's 0.15 um
> where the real DRM's medium-voltage column, difftap.14, requires 0.29 um
> -- not transcribed in this deck yet).

So `clean_partial` establishes that the rules the deck did apply found no
violation. It does not establish that these devices meet their own design
rules. No DRC result from `klt` covers them yet: the gap was reported as
[klayout-tools#10032](https://github.com/2AMLogic/klayout-tools/issues/10032)
and this build discloses it, which is what `clean_partial` and
`coverage.skipped` are. The same entry points at the PDK's own decks
(`klt drc --engine klayout --pdk sky130A --deck-var feol=true`) as the route
that runs those rules; this repo has not run them.

The smoke's `drc` gate passes on this record only because the `hvi` family is
listed in `run_smoke.DISCLOSED_UNCHECKED`. Any other unchecked family, any
other skip reason, or any violation fails it, so a new gap has to be read
and written here before it can pass.
