"""Draw the power-switch tiles and arrays, check them, and measure their R_on.

For each switch of ``design/half_bridge/half_bridge.spice`` (``XHS`` PMOS,
``XLS`` NMOS) this draws one tile and the full-width array (``geometry.py``),
then:

- runs the curated ``sky130`` deck and the PDK's ``sky130A.lydrc`` with
  ``FEOL`` on (derived as ``layout/smoke/run_pdk_drc.py`` derives it, with its
  planted ``hvdifftap.14`` violation as the negative control);
- runs ``klt lvs`` against a reference derived from the netlist's own line,
  plus four planted faults that must be refused;
- takes the device on-resistance from one local ngspice operating point, and
  solves the drawn metal (``network.py``) for the effective R_on and the
  current densities.

Characterization only: no spec row is claimed. Each run writes a new,
append-only record under ``layout/powerstage/reports/<record-id>/``.

    uvx --from klayout-tools==0.10.10 --with numpy --with scipy \\
        python layout/powerstage/run_powerstage.py \\
        --klt "uvx --from klayout-tools==0.10.10 klt"

Exit 0 when every gated verdict holds, 1 otherwise.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAYOUT_DIR = HERE.parent
ROOT = LAYOUT_DIR.parent
sys.path[:0] = [str(HERE), str(LAYOUT_DIR), str(LAYOUT_DIR / "smoke")]

import geometry as geo
import run_pdk_drc as pdk_drc
import run_smoke as smoke
import toolchain_pin

REPORTS_DIR = HERE / "reports"
LATEST = REPORTS_DIR / "LATEST"
NETLIST = ROOT / "design" / "half_bridge" / "half_bridge.spice"
PDK_VARIANT = "sky130A"
TEMP_C, VIN, VDS = 27, 3.3, 0.05
EM_MARGIN = 0.8
STRAP_ESTIMATE_OHM = 0.2          # DR-0001 4.1: one 200 um x 46 um met3 strap
COMPRESS_OVER = 60_000            # bytes; larger text artifacts are gzipped

# Ohm per square. li1 and the metals: tech LEF (nom). Diffusion: magic
# sky130A.tech typical, the medium-voltage (hvi) rows.
SHEET = {"li": 12.8, "m1": 0.125, "m2": 0.125, "m3": 0.047, "m4": 0.047, "m5": 0.0285}
DIFF_SHEET = {"pfet": 191.0, "nfet": 114.0}
# Ohm per cut. mcon..via4: tech LEF (nom); licon: magic typical mvpdc / mvndc.
CUT_OHM = {"mcon": 9.3, "via1": 4.5, "via2": 3.41, "via3": 3.41, "via4": 0.38}
LICON_OHM = {"pfet": 585.0, "nfet": 185.0}
EM_NAMES = {"licon": "licon", "li": "li1", "mcon": "mcon", "m1": "met1", "via1": "via",
            "m2": "met2", "via2": "via2", "m3": "met3", "via3": "via3", "m4": "met4",
            "via4": "via4", "m5": "met5"}

CARD = re.compile(
    r"(?m)^(XHS|XLS)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(sky130_fd_pr__\w+)\s+(.*)$")


def netlist_cards(text: str) -> dict:
    """``{"XHS": {model, l, total_w_um, finger_w_um}, "XLS": ...}``."""
    out = {}
    for name, d, g, s, b, model, params in CARD.findall(text):
        p = dict(kv.split("=") for kv in params.split())
        out[name] = {
            "model": model, "l": float(p["L"]), "nets": [d, g, s, b],
            "card_w": float(p["W"]), "nf": int(p["nf"]), "m": int(p["m"]),
            "total_w_um": float(p["W"]) * int(p["m"]),
        }
    return out


def reference_text(top: str, model: str, l_um: float, w_um: float, nets: str = "D G S S") -> str:
    return (f"* derived from design/half_bridge/half_bridge.spice (body tied to source)\n"
            f".subckt {top} D G S\nX1 {nets} {model} w={w_um:g} l={l_um:g}\n.ends {top}\n")


def references(top: str, card: dict, fingers: int) -> dict:
    """``name -> (expected lvs status, reference text)``: the match and four faults."""
    model, l_um = card["model"], card["l"]
    # A tile is its fingers' share of the card's total width.
    width = fingers * geo.W_FINGER / 1000
    core = model.replace("g5v0d10v5", "01v8")
    return {
        "match": ("match", reference_text(top, model, l_um, width)),
        "wrong_model": ("mismatch", reference_text(top, core, l_um, width)),
        "wrong_width": ("mismatch", reference_text(top, model, l_um, width - geo.W_FINGER / 1000)),
        "swapped_gate": ("mismatch", reference_text(top, model, l_um, width, "G D S S")),
        "wrong_body": ("mismatch", reference_text(top, model, l_um, width, "D G S D")),
    }


def lvs_request(top: str, reference: str) -> dict:
    return {
        "schema": "klt.lvs.request/1", "engine": "klayout", "portable_paths": True,
        "layout": {"file": f"{top}.gds", "deck": "sky130", "top": top},
        "reference": {"netlist": reference, "top": top, "form": "subckt-call", "deck": "sky130"},
        "options": {"anchor_top_level_pins": True, "compare_mos_flavour": True,
                    "combine_devices": True},
    }


def curated_problems(report: dict, top: str) -> list[str]:
    """Zero violations; a partial result only with disclosed unchecked families."""
    problems = []
    if report.get("status") not in ("clean", "clean_partial"):
        problems.append(f"status {report.get('status')!r}")
    if report.get("violation_count") != 0 or report.get("top") != top:
        problems.append(f"violation_count {report.get('violation_count')!r} on {report.get('top')!r}")
    coverage = report.get("coverage") or {}
    if not coverage.get("checked") or coverage.get("nothing_checked") is not False:
        problems.append("coverage does not establish what was checked")
    for entry in coverage.get("skipped") or []:
        if entry.get("id") not in smoke.DISCLOSED_UNCHECKED:
            problems.append(f"undisclosed unchecked family {entry.get('id')!r}")
    return problems


def pdk_problems(report: dict) -> list[str]:
    if report.get("status") not in ("clean", "coverage_unknown") or report.get("violation_count") != 0:
        return [f"status {report.get('status')!r}, violations {report.get('violation_count')!r}"]
    return []


def lvs_gate(report: dict, expected: str) -> list[str]:
    problems = []
    if report.get("status") != expected:
        problems.append(f"status {report.get('status')!r}, expected {expected!r}")
    options = report.get("options") or {}
    if not (options.get("compare_mos_flavour") and options.get("anchor_top_level_pins")):
        problems.append("flavour compare or pin anchoring was off")
    if expected == "mismatch" and not report.get("error_count"):
        problems.append("no error reported for the planted fault")
    return problems


def em_table(layers: dict, result: dict) -> list[dict]:
    """One row per layer of a solve: peak current against the LEF limit x 0.8."""
    rows = []
    for name in geo_order(result):
        cut = name in result["max_per_cut"]
        value = (result["max_per_cut"][name]["max_ma_per_cut"] if cut
                 else result["max_density_ma_per_um"][name])
        limit = layers.get(EM_NAMES[name])
        budget = None if limit is None else limit * EM_MARGIN
        rows.append({
            "layer": EM_NAMES[name], "unit": "mA/cut" if cut else "mA/um", "peak": value,
            "pdk_dc_limit": limit, "budget_0p8": budget,
            "verdict": "unchecked (no shipped limit)" if limit is None
            else ("within" if value <= budget else "EXCEEDS"),
        })
    return rows


def geo_order(result: dict) -> list[str]:
    present = set(result["max_per_cut"]) | set(result["max_density_ma_per_um"])
    return [name for name in EM_NAMES if name in present]


# --- running -------------------------------------------------------------------


def sh(cmd: list[str], cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False, env=env)


class Run:
    def __init__(self, klt: tuple, work: Path):
        self.klt, self.work, self.verdicts = klt, work, []

    def report(self, name: str, args: list[str]) -> dict:
        proc = sh([*self.klt, *args, "--format", "json"], self.work)
        (self.work / f"{name}.json").write_text(proc.stdout, encoding="utf-8")
        try:
            return json.loads(proc.stdout)
        except ValueError:
            raise SystemExit(f"{name}: klt exit {proc.returncode}: {proc.stderr[-2000:]}")

    def gate(self, name: str, problems: list[str], detail: str) -> None:
        self.verdicts.append({"name": name, "status": "fail" if problems else "pass",
                              "detail": detail + ("; " + "; ".join(problems) if problems else "")})
        print(f"{self.verdicts[-1]['status']}  {name}: {self.verdicts[-1]['detail']}", flush=True)


def device_ron(work: Path, pdk_root: Path, cards: dict) -> dict:
    """R_on.W of the drawn finger and of the schematic card, one operating point."""
    finger = geo.W_FINGER / 1000
    lines = ["* device R_on at tt, 27 C, 3.3 V gate drive, |VDS| = 50 mV, source and body tied",
             f'.lib "$PDK_ROOT/{PDK_VARIANT}/libs.tech/combined/sky130.lib.spice" tt',
             f".temp {TEMP_C}", f"Vin vin 0 {VIN}"]
    sweep = []
    for key, device in geo.DEVICES.items():
        card = cards[device["reference_card"]]
        pfet = device["flavor"] == "pfet"
        for kind, w, nf in (("drawn", finger, 1), ("card", card["card_w"], card["nf"])):
            node, n = f"d_{key}_{kind}", f"{key}_{kind}"
            lines.append(f"V{n} {node} 0 {VIN - VDS if pfet else VDS}")
            terminals = f"{node} 0 vin vin" if pfet else f"{node} vin 0 0"
            lines.append(f"X{n} {terminals} {card['model']} L={card['l']:g} W={w:g} nf={nf} m=1")
            sweep.append((key, kind, w, nf, f"v{n}"))
    lines += [".control", "op", *[f"print i({s[-1]})" for s in sweep], ".endc", ".end"]
    deck = "\n".join(lines) + "\n"
    (work / "device_ron.spice").write_text(deck, encoding="utf-8")

    out: dict = {"conditions": {"corner": "tt", "temp_c": TEMP_C, "gate_drive_v": VIN, "vds_v": VDS}}
    with tempfile.TemporaryDirectory() as scratch:
        Path(scratch, "d.spice").write_text(deck.replace("$PDK_ROOT", str(pdk_root)), encoding="utf-8")
        shutil.copy(ROOT / "sim" / "spiceinit", Path(scratch, ".spiceinit"))
        proc = sh(["ngspice", "-b", "d.spice"], Path(scratch), {**os.environ, "HOME": scratch})
    text = proc.stdout + proc.stderr
    (work / "device_ron.log").write_text(text.replace(str(pdk_root), "$PDK_ROOT").replace(scratch, "."),
                                         encoding="utf-8")
    version = re.search(r"ngspice-(\d+)", sh(["ngspice", "--version"], work).stdout)
    out["ngspice"] = version.group(1) if version else None
    for key, kind, w, nf, source in sweep:
        match = re.search(rf"i\({source}\)\s*=\s*(\S+)", text)
        if not match:
            raise SystemExit(f"ngspice gave no i({source}):\n{text[-2000:]}")
        ohm = VDS / abs(float(match.group(1)))
        out.setdefault(key, {})[kind] = {"w_um": w, "nf": nf, "ron_ohm": ohm, "ron_w_ohm_um": ohm * w}
    return out


def solve_all(network, device: dict) -> dict:
    out = {}
    for key, spec in geo.DEVICES.items():
        flavor = spec["flavor"]
        sheet = {**SHEET, "sd": DIFF_SHEET[flavor]}
        cut = {**CUT_OHM, "licon": LICON_OHM[flavor]}
        ron_w = device[key]["drawn"]["ron_w_ohm_um"]
        tile = geo.Tile(flavor, geo.NF_TILE)
        tile_cell, tile_ports = geo.tile_top(tile)
        array = geo.array(tile, spec["cols"], spec["rows"])
        flat = array.flat()
        current = spec["rated_a"]
        share = current / (spec["cols"] * spec["rows"])
        same_edge = {"S": array.ports["S"], "D": [(a, "bottom", r) for a, _, r in array.ports["D"]]}
        out[key] = {}
        for name, cell, ports, amps in (("tile", tile_cell, tile_ports, share),
                                        ("array", flat, array.ports, current)):
            entry = {str(int(ref)): network.solve(cell, ports, sheet, cut, ron_w, amps, ref)
                     for ref in (1, 2)}
            out[key][name] = entry
            print(f"solved {key} {name}: {entry['1']['total_ohm']:.6g} ohm", flush=True)
        out[key]["array_same_edge"] = {"1": network.solve(flat, same_edge, sheet, cut, ron_w, current)}
    return out


def layout_facts(path: Path) -> dict:
    import klayout.db as db

    layout = db.Layout()
    layout.read(str(path))
    box = layout.top_cell().bbox()
    w, h = box.width() * layout.dbu, box.height() * layout.dbu
    return {"bbox_um": [round(w, 3), round(h, 3)], "area_mm2": w * h * 1e-6}


def render(record: dict) -> str:
    r, dev = record["results"], record["device"]
    f = lambda x: f"{x:.4g}"

    def table(header, rows):
        return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
                          *["| " + " | ".join(str(c) for c in row) + " |" for row in rows]])

    out = [f"# Power-switch tile and array -- {record['record_id']}", "",
           f"Status: **{record['status'].upper()}**. Characterization only: no spec row is claimed "
           f"and no limit is changed. klt {record['klt']['version']} at `{record['klt']['git_commit']}`, "
           f"{record['pdk']['version']}, ngspice {dev['ngspice']}.", "",
           "## Verdicts", "",
           table(["verdict", "result", "what was seen"],
                 [[v["name"], v["status"], v["detail"]] for v in record["verdicts"]]), "",
           "## R_on at tt / 27 C, 3.3 V gate drive", "",
           "**Terminals.** Array: S = the bottom ends of the met5 source straps tied ideally "
           "together, D = the top ends of the met5 drain straps tied ideally together (VIN-SW for HS, "
           "SW-VGND for LS; LS source is S). Tile: S = left ends of its met2 source straps, D = right "
           "ends of its met2 drain straps. The bus that would tie the strap ends, pads and package are "
           "**not drawn and not included**.", "",
           "**Metal part** = licon, li1, mcon, met1-met5, via1-via4 (contacts included). "
           "**Device part** = the ngspice channel plus the diffusion sheet (stripe and contact-to-gate). "
           "The split is each element's share of the solved power, so the parts add to the total. "
           "The device model's own series resistance may already include some contact resistance; "
           "licon is listed separately for that reason, and if so the total counts it twice.", ""]
    rows = []
    for key in r:
        for level in ("tile", "array"):
            s = r[key][level]["1"]
            fine = r[key][level]["2"]
            rows.append([key.upper(), level, f(s["total_ohm"]), f(s["device_ohm"]), f(s["metal_ohm"]),
                         f(s["parts_ohm"]["licon"]), f(s["metal_ohm"] - s["parts_ohm"]["licon"]),
                         f"{100 * (fine['total_ohm'] / s['total_ohm'] - 1):+.2f} %"])
    out += [table(["switch", "level", "total ohm", "device ohm", "metal ohm", "of which licon",
                   "metal without licon", "total at half mesh pitch"], rows), "",
            "Device alone (no layout): "
            + "; ".join(
                f"{k.upper()} {dev[k]['drawn']['ron_w_ohm_um']:.0f} ohm.um as drawn (W = "
                f"{dev[k]['drawn']['w_um']:g} um finger) against {dev[k]['card']['ron_w_ohm_um']:.0f} "
                f"ohm.um on the netlist card (nf = {dev[k]['card']['nf']}, 10 um fingers)" for k in r)
            + ".", "",
            "### Split by element, array (ohm; `channel` and `diffusion` are the device part)", ""]
    names = sorted({n for k in r for n in r[k]["array"]["1"]["parts_ohm"]},
                   key=lambda n: (["channel", "diffusion", *EM_NAMES].index(n)))
    out += [table(["element", *[k.upper() for k in r]],
                  [[n, *[f(r[k]["array"]["1"]["parts_ohm"].get(n, 0.0)) for k in r]] for n in names]), "",
            "### Feed from one edge", "",
            "With both ports on the bottom edge of the met5 straps instead: "
            + "; ".join(f"{k.upper()} {f(r[k]['array_same_edge']['1']['total_ohm'])} ohm total"
                        for k in r) + ".", "",
            "## Against the DR-0001 4.1 strap estimate", "",
            f"The estimate is {STRAP_ESTIMATE_OHM} ohm for one 200 um x 46 um met3 strap. "
            + "; ".join(
                f"{k.upper()} array metal is {f(r[k]['array']['1']['metal_ohm'])} ohm "
                f"({r[k]['array']['1']['metal_ohm'] / STRAP_ESTIMATE_OHM:.2f} of it), "
                f"{f(r[k]['array']['1']['metal_ohm'] - r[k]['array']['1']['parts_ohm']['licon'])} ohm "
                "without licon" for k in r)
            + ". The estimate is for a single routed strap; the arrays use parallel straps on every "
              "metal level over the devices, and the undrawn bus and pad routing is extra.", "",
            "## Current density", "",
            "DC current: HS 0.250 A and LS 0.2125 A at array level (DR-0001 5.4 sizing currents); a "
            "tile carries its 1/N share, fed through its own met2 ends. Peak over the mesh, the larger "
            "of the two mesh pitches.", ""]
    for key in r:
        for level in ("tile", "array"):
            out += [f"### {key.upper()} {level} at {f(r[key][level]['1']['current_a'] * 1000)} mA", "",
                    table(["layer", "peak", "unit", "PDK DC limit", "x 0.8", "verdict"],
                          [[e["layer"], f(e["peak"]), e["unit"],
                            "not shipped" if e["pdk_dc_limit"] is None else f(e["pdk_dc_limit"]),
                            "-" if e["budget_0p8"] is None else f(e["budget_0p8"]), e["verdict"]]
                           for e in record["em"][key][level]]), ""]
    over = [f"{k.upper()} {level} {e['layer']} ({e['peak']:.3g} {e['unit']} against {e['budget_0p8']:.3g})"
            for k in r for level in ("tile", "array") for e in record["em"][k][level] if e["verdict"] == "EXCEEDS"]
    out += [("**Over the 0.8x budget:** " + "; ".join(over) + ". Current density is reported, not gated, "
             "so the record status above does not cover it. A tile figure is for the tile fed through its "
             "own two met2 strap ends; in the array met3 taps every met2 strap along its length."
             if over else "No layer with a shipped limit exceeds the 0.8x budget."), "",
            "## Layout choices that differ from the netlist card", "",
            f"Fingers are {geo.W_FINGER / 1000:g} um, not the card's 10 um (W = 100, nf = 10): the PDK "
            "deck's `licon.12` flags a gated diffusion more than 5.7 um across in both directions. Total "
            "width, L and model match the card. A tile is "
            f"{geo.NF_TILE} fingers; the arrays are "
            + ", ".join(f"{k.upper()} {d['cols']} x {d['rows']} tiles" for k, d in geo.DEVICES.items())
            + ". Each tile has its own tap ring tied to source.", "",
            "## Area (bounding box)", "",
            table(["layout", "width x height um", "mm2"],
                  [[n, f"{a['bbox_um'][0]} x {a['bbox_um'][1]}", f"{a['area_mm2']:.5g}"]
                   for n, a in record["area"].items()]), "",
            "## What was not checked", "",
            "- Curated `sky130` deck: `coverage.skipped` (the `hvi` family, 30 rule ids, listed in "
            "each `drc.*.json`) and `coverage.unmodeled_rules`; its thresholds inside `hvi` are the "
            "1.8 V ones.",
            "- PDK `sky130A.lydrc` (FEOL on): `hv.poly.6` is commented out; `hvi.2a` is absent; the "
            "result is `coverage_unknown` (klt cannot prove which rules an external deck ran); only "
            "`hvdifftap.14` is proven by the planted violation. Density, antenna and latch-up rules "
            "are not established.",
            "- li1 and licon current limits are not shipped by the PDK: **unchecked**, not passing.",
            "- LVS compares L and W only (AS/AD/PS/PD are secondary).",
            "- R_on: tt / 27 C only; typical sheet and cut resistances, no process or temperature "
            "spread on metal; no electrothermal, self-heating or AC effect.", "",
            "## Method and its check", "",
            "`network.py` (module docstring) solves a resistor network built on the same rectangles "
            "the GDS is written from; LVS independently confirms that the drawn metal connects S, D "
            "and G as that network assumes. Known answers:", "",
            table(["case", "expected ohm", "solved ohm", "relative error"],
                  [[c["name"], f"{c['expected_ohm']:.6g}", f"{c['solved_ohm']:.6g}",
                    f"{c['relative_error']:.1e}"] for c in record["self_checks"]]), "",
            "Resistances used (ohm/sq; ohm/cut): `record.json` `resistances`.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--klt", default="klt", help="klt command prefix")
    parser.add_argument("--out", type=Path, help="record directory (must not exist)")
    parser.add_argument("--supersedes", help="record id this run replaces")
    parser.add_argument("--because", help="why (required with --supersedes)")
    args = parser.parse_args(argv)
    if bool(args.supersedes) != bool(args.because):
        parser.error("--supersedes and --because go together")

    import network
    import numpy
    import scipy

    klt = tuple(shlex.split(args.klt))
    _, state = toolchain_pin.require_pinned(klt)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    record_id = f"{stamp}-{state.git_commit[:8]}"
    work = args.out or REPORTS_DIR / record_id
    work.mkdir(parents=True, exist_ok=False)
    run = Run(klt, work)

    found = json.loads(sh([*klt, "pdk", "find", "--pdk", PDK_VARIANT, "--format", "json"], work).stdout)
    expected = json.loads(smoke.SIM_PINS.read_text(encoding="utf-8"))["pdk_version"]
    run.gate("pdk_version", [] if found["version"] == expected else [f"expected {expected!r}"],
             found["version"])
    pdk_root = Path(found["root"])

    em = json.loads(sh([*klt, "pdk", "em-limits", "--pdk", PDK_VARIANT, "--format", "json"], work).stdout)
    em_limits = {layer["name"]: layer["dc_current_density"]["conservative"] for layer in em["layers"]}
    (work / "em_limits.json").write_text(json.dumps(em_limits, indent=2) + "\n", encoding="utf-8")

    netlist = NETLIST.read_text(encoding="utf-8")
    cards = netlist_cards(netlist)

    source = pdk_root / PDK_VARIANT / "libs.tech" / "klayout" / "drc" / pdk_drc.SOURCE_DECK
    derived, change = pdk_drc.derive_deck(source.read_text(encoding="utf-8"))
    deck = work / pdk_drc.DERIVED_NAME
    deck.write_text(derived, encoding="utf-8")
    pdk_deck = {"source": pdk_drc.SOURCE_DECK, "source_sha256": smoke.sha256(source),
                "derived_sha256": smoke.sha256(deck), "change": change["diff"]}

    def pdk_run(name: str, top: str) -> dict:
        request = {"schema": "klt.drc.request/1", "file": f"{top}.gds", "engine": "klayout", "top": top,
                   "deck_file": pdk_drc.DERIVED_NAME, "timeout_s": pdk_drc.TIMEOUT_S,
                   "portable_paths": True}
        (work / f"{name}.request.json").write_text(json.dumps(request, indent=2) + "\n", encoding="utf-8")
        return run.report(name, ["drc", f"{name}.request.json"])

    (work / pdk_drc.PLANTED_LAYOUT).write_bytes(pdk_drc.planted_bytes())
    planted = pdk_run("drc.pdk.planted", pdk_drc.PLANTED_CELL)
    rules = [v.get("rule") for v in planted.get("violations", [])]
    run.gate("drc_pdk_planted", [] if rules == [pdk_drc.PLANTED_RULE] else [f"flagged {rules}"],
             f"planted violation flagged as {rules}")

    area, drc_summary = {}, {}
    for key, spec in geo.DEVICES.items():
        card = cards[spec["reference_card"]]
        tile = geo.Tile(spec["flavor"], geo.NF_TILE)
        array = geo.array(tile, spec["cols"], spec["rows"])
        total = array.fingers * geo.W_FINGER / 1000
        run.gate(f"{key}_width", [] if total == card["total_w_um"] and card["l"] * 1000 == geo.L_GATE
                 else ["drawn width or length differs from the netlist"],
                 f"{array.fingers} fingers x {geo.W_FINGER / 1000:g} um = {total:g} um, "
                 f"netlist {card['total_w_um']:g} um, L = {card['l']:g} um")
        for level, obj, fingers in (("tile", geo.tile_top(tile)[0], geo.NF_TILE),
                                    ("array", array, array.fingers)):
            top = f"{key}_{level}"
            geo.write_gds(work / f"{top}.gds", top, obj)
            area[top] = layout_facts(work / f"{top}.gds")

            curated = run.report(f"drc.{top}", ["drc", f"{top}.gds", "--deck", "sky130", "--pdk",
                                                PDK_VARIANT, "--top", top, "--portable-paths"])
            run.gate(f"drc_curated_{top}", curated_problems(curated, top),
                     f"{curated.get('status')}, {curated.get('violation_count')} violations, "
                     f"{len((curated.get('coverage') or {}).get('checked') or [])} rules checked")
            native = pdk_run(f"drc.pdk.{top}", top)
            run.gate(f"drc_pdk_{top}", pdk_problems(native),
                     f"{native.get('status')}, {native.get('violation_count')} violations")
            drc_summary[top] = {"curated": curated.get("status"), "pdk": native.get("status")}

            extract = run.report(f"extract.{top}", ["extract", f"{top}.gds", "--deck", "sky130", "--pdk",
                                                    PDK_VARIANT, "--top", top, "-o", f"{top}.spice"])
            run.gate(f"extract_{top}",
                     [] if extract.get("device_count") == fingers else ["unexpected device count"],
                     f"{extract.get('device_count')} devices, {extract.get('net_count')} nets")
            for name, (status, text) in references(top, card, fingers).items():
                stem = f"lvs.{top}.{name}"
                (work / f"{stem}.reference.spice").write_text(text, encoding="utf-8")
                (work / f"{stem}.request.json").write_text(
                    json.dumps(lvs_request(top, f"{stem}.reference.spice"), indent=2) + "\n",
                    encoding="utf-8")
                report = run.report(stem, ["lvs", f"{stem}.request.json"])
                run.gate(f"lvs_{top}_{name}", lvs_gate(report, status),
                         f"{report.get('status')}, {report.get('error_count')} errors")
    deck.unlink()    # the PDK's own text; its hash and one-line change are recorded

    checks = network.self_checks()
    run.gate("solver_known_answers",
             [c["name"] for c in checks if c["relative_error"] > 1e-4],
             f"{len(checks)} closed-form cases, worst {max(c['relative_error'] for c in checks):.1e}")
    device = device_ron(work, pdk_root, cards)
    results = solve_all(network, device)

    em_rows = {}
    for key in results:
        em_rows[key] = {}
        for level in ("tile", "array"):
            coarse, fine = results[key][level]["1"], results[key][level]["2"]
            worst = {
                "max_density_ma_per_um": {n: max(v, fine["max_density_ma_per_um"][n])
                                          for n, v in coarse["max_density_ma_per_um"].items()},
                "max_per_cut": {n: {"max_ma_per_cut": max(v["max_ma_per_cut"],
                                                          fine["max_per_cut"][n]["max_ma_per_cut"])}
                                for n, v in coarse["max_per_cut"].items()},
            }
            em_rows[key][level] = em_table(em_limits, worst)

    record = {
        "schema_version": 1, "kind": "powerstage-tile-array-characterization", "record_id": record_id,
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "klt": state.as_dict(), "pdk": {"variant": found["variant"], "version": found["version"]},
        "numpy": numpy.__version__, "scipy": scipy.__version__,
        "netlist_sha256": hashlib.sha256(netlist.encode()).hexdigest(), "netlist_cards": cards,
        "pdk_deck": pdk_deck,
        "resistances": {"sheet_ohm_sq": SHEET, "diffusion_ohm_sq": DIFF_SHEET,
                        "cut_ohm": CUT_OHM, "licon_ohm": LICON_OHM},
        "self_checks": checks, "device": device, "results": results, "em": em_rows, "area": area,
        "drc": drc_summary, "verdicts": run.verdicts,
    }
    if args.supersedes:
        record["supersedes"] = {"record_id": args.supersedes, "reason": args.because}
    record["status"] = "pass" if all(v["status"] == "pass" for v in run.verdicts) else "fail"
    (work / "findings.md").write_text(render(record), encoding="utf-8")

    for path in sorted(work.iterdir()):
        if path.name != "findings.md" and path.stat().st_size > COMPRESS_OVER:
            Path(f"{path}.gz").write_bytes(gzip.compress(path.read_bytes(), 9, mtime=0))
            path.unlink()
    (work / "record.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    if work.parent == REPORTS_DIR:
        LATEST.write_text(record_id + "\n", encoding="utf-8")
    print(record["status"], work)
    return 0 if record["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
