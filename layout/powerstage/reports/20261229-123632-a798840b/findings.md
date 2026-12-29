# Power-switch tile and array -- 20261229-123632-a798840b

Status: **PASS**. Characterization only: no spec row is claimed and no limit is changed. klt 0.10.10 at `a798840becfaaf58afc60767ee10e6721539611d`, open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7, ngspice 47.

## Verdicts

| verdict | result | what was seen |
|---|---|---|
| pdk_version | pass | open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7 |
| drc_pdk_planted | pass | planted violation flagged as ['hvdifftap.14'] |
| hs_width | pass | 6000 fingers x 5 um = 30000 um, netlist 30000 um, L = 0.5 um |
| drc_curated_hs_tile | pass | clean_partial, 0 violations, 69 rules checked |
| drc_pdk_hs_tile | pass | coverage_unknown, 0 violations |
| extract_hs_tile | pass | 50 devices, 3 nets |
| lvs_hs_tile_match | pass | match, 0 errors |
| lvs_hs_tile_wrong_model | pass | mismatch, 5 errors |
| lvs_hs_tile_wrong_width | pass | mismatch, 4 errors |
| lvs_hs_tile_swapped_gate | pass | mismatch, 3 errors |
| lvs_hs_tile_wrong_body | pass | mismatch, 3 errors |
| drc_curated_hs_array | pass | clean_partial, 0 violations, 107 rules checked |
| drc_pdk_hs_array | pass | coverage_unknown, 0 violations |
| extract_hs_array | pass | 6000 devices, 3 nets |
| lvs_hs_array_match | pass | match, 0 errors |
| lvs_hs_array_wrong_model | pass | mismatch, 5 errors |
| lvs_hs_array_wrong_width | pass | mismatch, 4 errors |
| lvs_hs_array_swapped_gate | pass | mismatch, 3 errors |
| lvs_hs_array_wrong_body | pass | mismatch, 3 errors |
| ls_width | pass | 2000 fingers x 5 um = 10000 um, netlist 10000 um, L = 0.5 um |
| drc_curated_ls_tile | pass | clean_partial, 0 violations, 63 rules checked |
| drc_pdk_ls_tile | pass | coverage_unknown, 0 violations |
| extract_ls_tile | pass | 50 devices, 3 nets |
| lvs_ls_tile_match | pass | match, 0 errors |
| lvs_ls_tile_wrong_model | pass | mismatch, 5 errors |
| lvs_ls_tile_wrong_width | pass | mismatch, 4 errors |
| lvs_ls_tile_swapped_gate | pass | mismatch, 3 errors |
| lvs_ls_tile_wrong_body | pass | mismatch, 3 errors |
| drc_curated_ls_array | pass | clean_partial, 0 violations, 101 rules checked |
| drc_pdk_ls_array | pass | coverage_unknown, 0 violations |
| extract_ls_array | pass | 2000 devices, 3 nets |
| lvs_ls_array_match | pass | match, 0 errors |
| lvs_ls_array_wrong_model | pass | mismatch, 5 errors |
| lvs_ls_array_wrong_width | pass | mismatch, 4 errors |
| lvs_ls_array_swapped_gate | pass | mismatch, 3 errors |
| lvs_ls_array_wrong_body | pass | mismatch, 3 errors |
| solver_known_answers | pass | 3 closed-form cases, worst 3.9e-06 |

## R_on at tt / 27 C, 3.3 V gate drive

**Terminals.** Array: S = the bottom ends of the met5 source straps tied ideally together, D = the top ends of the met5 drain straps tied ideally together (VIN-SW for HS, SW-VGND for LS; LS source is S). Tile: S = left ends of its met2 source straps, D = right ends of its met2 drain straps. The bus that would tie the strap ends, pads and package are **not drawn and not included**.

**Metal part** = licon, li1, mcon, met1-met5, via1-via4 (contacts included). **Device part** = the ngspice channel plus the diffusion sheet (stripe and contact-to-gate). The split is each element's share of the solved power, so the parts add to the total. The device model's own series resistance may already include some contact resistance; licon is listed separately for that reason, and if so the total counts it twice.

| switch | level | total ohm | device ohm | metal ohm | of which licon | metal without licon | total at half mesh pitch |
|---|---|---|---|---|---|---|---|
| HS | tile | 33.51 | 28.31 | 5.195 | 3.319 | 1.875 | +0.32 % |
| HS | array | 0.2833 | 0.2359 | 0.04741 | 0.02767 | 0.01975 | +0.28 % |
| LS | tile | 11.71 | 8.791 | 2.921 | 1.052 | 1.87 | +0.82 % |
| LS | array | 0.2659 | 0.2197 | 0.04625 | 0.02629 | 0.01996 | +0.76 % |

Device alone (no layout): HS 7039 ohm.um as drawn (W = 5 um finger) against 6882 ohm.um on the netlist card (nf = 10, 10 um fingers); LS 2175 ohm.um as drawn (W = 5 um finger) against 2156 ohm.um on the netlist card (nf = 10, 10 um fingers).

### Split by element, array (ohm; `channel` and `diffusion` are the device part)

| element | HS | LS |
|---|---|---|
| channel | 0.2347 | 0.2176 |
| diffusion | 0.001237 | 0.002099 |
| licon | 0.02767 | 0.02629 |
| li | 3.825e-07 | 1.335e-06 |
| mcon | 0.0004395 | 0.00132 |
| m1 | 5.129e-05 | 0.0001236 |
| via1 | 0.0007546 | 0.002219 |
| m2 | 4.655e-05 | 0.0001261 |
| via2 | 0.0003647 | 0.001068 |
| m3 | 0.005045 | 0.003183 |
| via3 | 0.0005782 | 0.0008399 |
| m4 | 0.0002299 | 0.0003498 |
| via4 | 0.000952 | 0.001559 |
| m5 | 0.01129 | 0.009166 |

### Feed from one edge

With both ports on the bottom edge of the met5 straps instead: HS 0.2841 ohm total; LS 0.2676 ohm total.

## Against the DR-0001 4.1 strap estimate

The estimate is 0.2 ohm for one 200 um x 46 um met3 strap. HS array metal is 0.04741 ohm (0.24 of it), 0.01975 ohm without licon; LS array metal is 0.04625 ohm (0.23 of it), 0.01996 ohm without licon. The estimate is for a single routed strap; the arrays use parallel straps on every metal level over the devices, and the undrawn bus and pad routing is extra.

## Current density

DC current: HS 0.250 A and LS 0.2125 A at array level (DR-0001 5.4 sizing currents); a tile carries its 1/N share, fed through its own met2 ends. Peak over the mesh, the larger of the two mesh pitches.

### HS tile at 2.083 mA

| layer | peak | unit | PDK DC limit | x 0.8 | verdict |
|---|---|---|---|---|---|
| licon | 0.006935 | mA/cut | not shipped | - | unchecked (no shipped limit) |
| li1 | 0.03722 | mA/um | not shipped | - | unchecked (no shipped limit) |
| mcon | 0.008684 | mA/cut | 0.36 | 0.288 | within |
| met1 | 0.6189 | mA/um | 2.8 | 2.24 | within |
| via | 0.0678 | mA/cut | 0.29 | 0.232 | within |
| met2 | 1.138 | mA/um | 2.8 | 2.24 | within |

### HS array at 250 mA

| layer | peak | unit | PDK DC limit | x 0.8 | verdict |
|---|---|---|---|---|---|
| licon | 0.006907 | mA/cut | not shipped | - | unchecked (no shipped limit) |
| li1 | 0.03719 | mA/um | not shipped | - | unchecked (no shipped limit) |
| mcon | 0.008649 | mA/cut | 0.36 | 0.288 | within |
| met1 | 0.113 | mA/um | 2.8 | 2.24 | within |
| via | 0.02811 | mA/cut | 0.29 | 0.232 | within |
| met2 | 0.1498 | mA/um | 2.8 | 2.24 | within |
| via2 | 0.02525 | mA/cut | 0.48 | 0.384 | within |
| met3 | 0.8022 | mA/um | 6.8 | 5.44 | within |
| via3 | 0.04495 | mA/cut | 0.48 | 0.384 | within |
| met4 | 0.7823 | mA/um | 6.8 | 5.44 | within |
| via4 | 0.9345 | mA/cut | 2.49 | 1.992 | within |
| met5 | 2.678 | mA/um | 10.17 | 8.136 | within |

### LS tile at 5.312 mA

| layer | peak | unit | PDK DC limit | x 0.8 | verdict |
|---|---|---|---|---|---|
| licon | 0.01895 | mA/cut | not shipped | - | unchecked (no shipped limit) |
| li1 | 0.09866 | mA/um | not shipped | - | unchecked (no shipped limit) |
| mcon | 0.02299 | mA/cut | 0.36 | 0.288 | within |
| met1 | 1.574 | mA/um | 2.8 | 2.24 | within |
| via | 0.1733 | mA/cut | 0.29 | 0.232 | within |
| met2 | 2.902 | mA/um | 2.8 | 2.24 | EXCEEDS |

### LS array at 212.5 mA

| layer | peak | unit | PDK DC limit | x 0.8 | verdict |
|---|---|---|---|---|---|
| licon | 0.01815 | mA/cut | not shipped | - | unchecked (no shipped limit) |
| li1 | 0.09467 | mA/um | not shipped | - | unchecked (no shipped limit) |
| mcon | 0.02204 | mA/cut | 0.36 | 0.288 | within |
| met1 | 0.2445 | mA/um | 2.8 | 2.24 | within |
| via | 0.06066 | mA/cut | 0.29 | 0.232 | within |
| met2 | 0.2756 | mA/um | 2.8 | 2.24 | within |
| via2 | 0.05123 | mA/cut | 0.48 | 0.384 | within |
| met3 | 0.973 | mA/um | 6.8 | 5.44 | within |
| via3 | 0.06183 | mA/cut | 0.48 | 0.384 | within |
| met4 | 1.007 | mA/um | 6.8 | 5.44 | within |
| via4 | 1.181 | mA/cut | 2.49 | 1.992 | within |
| met5 | 3.471 | mA/um | 10.17 | 8.136 | within |

**Over the 0.8x budget:** LS tile met2 (2.9 mA/um against 2.24). Current density is reported, not gated, so the record status above does not cover it. A tile figure is for the tile fed through its own two met2 strap ends; in the array met3 taps every met2 strap along its length.

## Layout choices that differ from the netlist card

Fingers are 5 um, not the card's 10 um (W = 100, nf = 10): the PDK deck's `licon.12` flags a gated diffusion more than 5.7 um across in both directions. Total width, L and model match the card. A tile is 50 fingers; the arrays are HS 6 x 20 tiles, LS 4 x 10 tiles. Each tile has its own tap ring tied to source.

## Area (bounding box)

| layout | width x height um | mm2 |
|---|---|---|
| hs_tile | 42.74 x 7.84 | 0.00033508 |
| hs_array | 258.64 x 156.8 | 0.040555 |
| ls_tile | 42.74 x 7.84 | 0.00033508 |
| ls_array | 173.16 x 78.4 | 0.013576 |

## What was not checked

- Curated `sky130` deck: `coverage.skipped` (the `hvi` family, 30 rule ids, listed in each `drc.*.json`) and `coverage.unmodeled_rules`; its thresholds inside `hvi` are the 1.8 V ones.
- PDK `sky130A.lydrc` (FEOL on): `hv.poly.6` is commented out; `hvi.2a` is absent; the result is `coverage_unknown` (klt cannot prove which rules an external deck ran); only `hvdifftap.14` is proven by the planted violation. Density, antenna and latch-up rules are not established.
- li1 and licon current limits are not shipped by the PDK: **unchecked**, not passing.
- LVS compares L and W only (AS/AD/PS/PD are secondary).
- R_on: tt / 27 C only; typical sheet and cut resistances, no process or temperature spread on metal; no electrothermal, self-heating or AC effect.

## Method and its check

`network.py` (module docstring) solves a resistor network built on the same rectangles the GDS is written from; LVS independently confirms that the drawn metal connects S, D and G as that network assumes. Known answers:

| case | expected ohm | solved ohm | relative error |
|---|---|---|---|
| uniform strap, 200 um x 46 um at 0.047 ohm/sq | 0.204348 | 0.204348 | 2.4e-14 |
| 64 parallel cuts of 4.5 ohm between near-ideal plates | 0.0703125 | 0.0703126 | 1.1e-06 |
| distributed ladder, two rails and a gate, opposite-end feed | 115.653 | 115.654 | 3.9e-06 |

Resistances used (ohm/sq; ohm/cut): `record.json` `resistances`.
