"""Power-stage (half bridge) characterization: the design/ half bridge on the
pinned combined library, measured for on-resistance, gate charge and terminal
stress over the buck's PVT grid.

BLOCK-SPECIFIC EXTENSION of the generic core (README.md, "Extension
points"), beside the smoke in :mod:`harness.buck`:

    design_geometry / design_include
                              the committed schematic netlist as the DUT:
                              geometry read from it, and the include line
                              the harness injects ahead of the bench fragment
    load_bench                 the experiment's manifest (sim/powerstage/testbench/)
    vdrv_at                    the gate-drive rail the bench applies at a VIN
    edge_windows / gate_charges
                              the commutation windows and the gate charge
                              integrated over each, from the driver current
    stress_rows / measure_point
                              every simulated device's terminal peaks, the
                              5.0 V drive cap, and the graded point
    compare_dr0001             signed differences from DR-0001 section 4.1
    run_powerstage             the run: local or fleet (``klt sim`` decks)
                              execution, the append-only characterization
                              record under sim/powerstage/records/

The bench is a characterization, not a spec claim (``RON``, ``VABS`` and
``DEV`` stay proposed): it writes a ``characterized`` record whose per-point
checks are the terminal model-validity thresholds of ``sim/limits.json`` as
``buck.terminal_rows`` wires them, the 5.0 V power-gate drive cap, and the
integrity of the waveform the gate charges come from.
"""

from __future__ import annotations

import datetime as _dt
import gzip
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import buck, buckmeas, stressmeas
from . import toolchain as toolchain_mod
from .corners import PvtPoint, check_unique_artifact_ids, resolve_corners
from .pdk import Pdk
from .report import (
    RECORDS_DIR,
    build_record,
    finalize_bundle,
    git_provenance,
    mark_incomplete,
    render_markdown,
    reserve_record_id,
)
from .runner import PointResult, absolute_path, compose_deck, parse_measurements, run_point
from .testbench import freeze, load

SIM_DIR = Path(__file__).resolve().parent.parent
EXPERIMENT = "powerstage"
TB_DIR = SIM_DIR / EXPERIMENT / "testbench"
DESIGN_NETLIST = SIM_DIR.parent / "design" / "half_bridge" / "half_bridge.spice"
WAVE_FILENAME = "wave.txt"
#: The switching instance's waveform, in the order the deck's wrdata writes it.
WAVE_VECTORS: tuple[tuple[str, str], ...] = (
    ("v(sw)", "v(sw)"),
    ("v(gh)", "v(gh)"),
    ("v(gl)", "v(gl)"),
    ("v(vin)", "v(vin_sw)"),
    ("i(gh)", "igh"),
    ("i(gl)", "igl"),
    ("i(vin)", "ihs"),
    ("v(vss)", "v(vss_sw)"),
    ("i(vss)", "ils"),
)
WAVE_NAMES: tuple[str, ...] = ("t",) + tuple(name for name, _ in WAVE_VECTORS)
#: Scalars the deck prints from the operating point, by the devices they bias.
OP_DC_HS = ("vin_dc_hs", "sw_dc_hs", "gh_dc_hs", "gl_dc_hs", "vss_dc_hs")
OP_DC_LS = ("vin_dc_ls", "sw_dc_ls", "gh_dc_ls", "gl_dc_ls", "vss_dc_ls")
#: The two commutation edges per switch and the gate-current polarity that
#: charges the switch on: the HS is charged by drawing charge out of its gate
#: (its gate falls), the LS by delivering charge into it.
EDGES: tuple[str, ...] = ("ls_on", "ls_off", "hs_on", "hs_off")
SWITCHES: dict[str, dict] = {
    "hs": {"gate": "v(gh)", "current": "i(gh)", "sign": 1.0, "source": "v(vin)", "drain": "v(sw)",
           "own": ("hs_on", "hs_off"), "other": ("ls_on", "ls_off")},
    "ls": {"gate": "v(gl)", "current": "i(gl)", "sign": -1.0, "source": "v(vss)", "drain": "v(sw)",
           "own": ("ls_on", "ls_off"), "other": ("hs_on", "hs_off")},
}
#: Spec DEV / VABS: the power-gate swing is capped at 5.0 V at every VIN.
DRIVE_CAP_V = 5.0
#: Simulation settings the bench needs beyond sim/spiceinit: the trapezoidal
#: rule rings step to step (+/-0.3 A on the LS gate current of a 30 mm class
#: device) while the multi-finger 5 V NMOS freewheels in reverse; gear does not.
NGSPICE_INIT = ("set ngbehavior=hsa", "set ng_nomodcheck", "option noinit", "option klu")
#: The bench's own quick subset: one point per DR-0001 comparison condition.
QUICK_SUBSET: tuple[tuple[str, float, float], ...] = (
    ("tt", 27.0, 3.3), ("ss", 125.0, 3.0), ("ff", -40.0, 5.5),
)
#: DR-0001 section 4.1: the sizing estimates, and the appendix screening the
#: estimates were scaled from (R_on*W at |VGS| = VDRV), for the comparison.
DR0001_ESTIMATE = {
    ("tt", 27.0, 3.3): {"ron_ohm": {"hs": 0.23, "ls": 0.22}, "qg_pc": {"hs": 200.0, "ls": 66.0},
                        "ronw_ohm_um": {"hs": 6930.0, "ls": 2170.0}},
    ("ss", 125.0, 3.0): {"ron_ohm": {"hs": 0.33, "ls": 0.33},
                         "ronw_ohm_um": {"hs": 9899.0, "ls": 3256.0}},
}
#: What the record says where the generic core's nominal +/-10 % supply check
#: sees a subset: the buck's mandated matrix is C-full (spec 0.1), not that.
MATRIX_JUSTIFICATION = (
    "the buck's mandated matrix is C-full (spec 0.1: tt, ss, ff, sf, fs x -40, 27, 125 C x 3.0, 3.3, 5.0, "
    "5.5 V), which this grid covers completely; the generic core also expects the nominal supply +/- 10 % "
    "(4.5 V), a point C-full does not contain"
)

#: Window half-widths around a gate edge: the integration window starts
#: ``t_margin`` before the edge and ends ``t_margin`` after it. The edge-to-edge
#: gap (15 ns in the committed bench) is twice that, so no window sees the
#: next edge of either gate.


class BenchError(ValueError):
    """The committed bench or design netlist cannot be used as written."""


# ---------------------------------------------------------------- design ---

_GEOM_RE = re.compile(r"^(?P<name>\S+)\s+(?P<d>\S+)\s+(?P<g>\S+)\s+(?P<s>\S+)\s+(?P<b>\S+)\s+"
                      r"(?P<model>sky130_fd_pr__\S+?)(?=\s|$)(?P<params>.*)$")
_FORBIDDEN_PARAMS = ("ad", "as", "pd", "ps", "nrd", "nrs", "sa", "sb", "sd", "mult")
_MODELS = {"hs": "sky130_fd_pr__pfet_g5v0d10v5", "ls": "sky130_fd_pr__nfet_g5v0d10v5"}


def _instance_params(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for token in text.split():
        key, sep, value = token.partition("=")
        if not sep:
            raise BenchError(f"device parameter {token!r} is not name=value")
        out[key.lower()] = value
    return out


def design_geometry(text: str | None = None) -> dict[str, dict]:
    """Geometry and connectivity of the committed half bridge, by switch.

    Reads the ``XHS`` / ``XLS`` cards of the design netlist (``text``, or the
    committed file) and returns, per switch, the model, the nodes, ``L_um``,
    ``W_um`` (the instance width, all fingers), ``nf``, ``m``,
    ``finger_um`` (= W / nf) and ``w_total_um`` (= finger * nf * m). Any of
    ``ad``/``as``/``pd``/``ps``/``nrd``/``nrs`` (or the ``mult`` alias) on a
    card is a :class:`BenchError`: the screening geometry of DR-0001's
    appendix leaves them to the library defaults, and ``nrd``/``nrs`` in
    particular would add a series resistance that dominates the channel.
    """
    text = DESIGN_NETLIST.read_text() if text is None else text
    switches: dict[str, dict] = {}
    subckt = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("*") or not line:
            continue
        if line.lower().startswith(".subckt"):
            subckt = line.split()[1:]
            continue
        if subckt is None or line.startswith("."):
            continue
        match = _GEOM_RE.match(line)
        if not match:
            raise BenchError(f"cannot read device card {line!r}")
        params = _instance_params(match.group("params"))
        bad = [k for k in params if k in _FORBIDDEN_PARAMS]
        if bad:
            raise BenchError(
                f"{match.group('name')}: instance parameter(s) {', '.join(bad)} must be omitted "
                "so the library defaults apply (DR-0001 appendix, screening geometry)"
            )
        missing = [k for k in ("l", "w", "nf", "m") if k not in params]
        if missing:
            raise BenchError(f"{match.group('name')}: missing L/W/nf/m ({', '.join(missing)})")
        tag = next((t for t, model in _MODELS.items() if model == match.group("model").lower()), None)
        if tag is None or tag in switches:
            raise BenchError(f"{match.group('name')}: model {match.group('model')} is not one of "
                             f"{sorted(_MODELS.values())}, or duplicates a switch")
        finger = float(params["w"]) / float(params["nf"])
        switches[tag] = {
            "instance": match.group("name"), "model": match.group("model").lower(),
            "nodes": {k: match.group(k) for k in "dgsb"}, "subckt_ports": subckt[1:],
            "l_um": float(params["l"]), "w_um": float(params["w"]), "nf": int(float(params["nf"])),
            "m": int(float(params["m"])), "finger_um": finger,
            "w_total_um": finger * float(params["nf"]) * float(params["m"]),
        }
    if set(switches) != {"hs", "ls"}:
        raise BenchError(f"the design netlist defines switches {sorted(switches)}, expected hs and ls")
    for tag, sw in switches.items():
        if sw["nodes"]["s"] != sw["nodes"]["b"]:
            raise BenchError(f"{sw['instance']}: bulk {sw['nodes']['b']} is not tied to source "
                             f"{sw['nodes']['s']}; the bench compares against a source-tied screen")
    return switches


def design_include(pdk: Pdk | None = None) -> list[str]:
    """``extra_subckts`` hook: the design netlist ahead of the bench fragment."""
    path = DESIGN_NETLIST
    if not path.is_file():
        raise FileNotFoundError(f"design netlist {path} does not exist")
    return [f'.include "{path.resolve()}"']


# ----------------------------------------------------------------- bench ---

def load_bench(plant_v: float | None = None):
    """The power-stage testbench from its manifest. ``plant_v`` overrides the
    bench's ``plant_v`` (the circuit-level negative control: the LS gate sits
    that much above VDRV while on); it is recorded in the params it changes."""
    tb = load(TB_DIR)
    if plant_v is not None:
        tb.params = dict(tb.params, plant_v=float(plant_v))
    return tb


def vdrv_at(vin: float, params: dict) -> float:
    """The gate-drive rail the bench applies at ``vin``: ``min(VIN, vdrv_max)``,
    so |VGS| of every power gate is at most ``vdrv_max`` (5.0 V) at every VIN
    and never below what VIN itself allows. Independent of the clamp design."""
    return min(float(vin), float(params["vdrv_max"]))


def edge_windows(params: dict) -> list[dict]:
    """One integration window per gate edge and period: ``[t_e - t_margin,
    t_e + t_edge + t_margin]`` where ``t_e`` is the edge start (repeated every
    ``tper``). The bench's PWL runs two periods."""
    n_periods = int(params["t_stop"] // params["tper"])
    windows = []
    for period in range(n_periods):
        for edge in EDGES:
            start = params[f"t_{edge}"] + period * params["tper"]
            windows.append({
                "edge": edge, "switch": edge.split("_")[0], "period": period,
                "t_start_s": start - params["t_margin"],
                "t_end_s": start + params["t_edge"] + params["t_margin"],
            })
    return windows


def window_integral(t: list[float], y: list[float], t0: float, t1: float) -> float:
    """Trapezoidal integral of ``y`` over ``[t0, t1]`` (the piecewise-linear
    signal :func:`buckmeas.window` interpolates)."""
    return buckmeas.window_mean(t, y, t0, t1) * (t1 - t0)


def gate_charges(data: dict[str, list[float]], params: dict) -> dict:
    """Gate charge through each driver over every commutation window, in
    coulombs, in the switch's on-polarity (positive: charge that turns the
    switch on, negative: charge that turns it off).

    ``i_g = sign * i(Vg)`` where ``Vg`` is the gate driver source and sign is
    +1 for the HS (its driver ``Vgh gh vin`` draws charge out of the gate to
    turn it on) and -1 for the LS (``Vgl gl 0`` delivers charge into it).
    ``by_window[edge][period][switch]`` holds every window; the charge through
    a switch's gate during the *other* switch's edge is the Miller-coupled
    charge the driver sources or sinks without its own gate moving.
    """
    out: dict = {"by_window": {}, "period_gate_residual_pc": {}}
    t = data["t"]
    for w in edge_windows(params):
        row = {}
        for tag, sw in SWITCHES.items():
            row[tag] = sw["sign"] * window_integral(t, data[sw["current"]], w["t_start_s"], w["t_end_s"])
        out["by_window"].setdefault(w["edge"], {})[w["period"]] = row
    for period in sorted({w["period"] for w in edge_windows(params)}):
        t0, t1 = period * params["tper"], (period + 1) * params["tper"]
        out["period_gate_residual_pc"][period] = {
            tag: window_integral(t, data[sw["current"]], t0, t1) * 1e12 for tag, sw in SWITCHES.items()
        }
    return out


def _worst(values: list[float | None]) -> float | None:
    """The value of largest magnitude (the worse result), None if any is None."""
    if not values or any(v is None for v in values):
        return None
    return max(values, key=abs)


def _peaks(source: list[float], drain: list[float], gate: list[float]) -> dict[str, float]:
    return {k: v["abs_v"] for k, v in stressmeas.terminal_peaks([0.0], source, drain, gate).items()}


def stress_rows(limits: dict) -> dict[str, dict[str, float]]:
    """Everything the stress of a point is graded against: the model-validity
    peaks of all six simulated devices (limits.json as ``buck.terminal_rows``
    wires it) and, separately, the 5.0 V drive cap on every power gate."""
    rows: dict[str, dict[str, float]] = {}
    for tag, model in (("hs", _MODELS["hs"]), ("ls", _MODELS["ls"])):
        rows.update(buck.terminal_rows(model, tag, limits))
        for instance in ("dchs", "dcls"):
            rows.update(buck.terminal_rows(model, f"{instance}_{tag}", limits))
        rows[f"{tag}_gate_swing_v"] = {"max": DRIVE_CAP_V}
        for instance in ("dchs", "dcls"):
            rows[f"{instance}_{tag}_gate_swing_v"] = {"max": DRIVE_CAP_V}
    rows["waveform_vsw_mean_err_v"] = {"max": 1e-6}
    rows["period_gate_residual_pc"] = {"max": 1.0}
    return rows


def measure_point(
    point: PvtPoint,
    op: dict[str, float],
    data: dict[str, list[float]] | None,
    params: dict,
    limits: dict[str, dict[str, float]],
) -> dict:
    """Grade one point: on-resistance from the operating point, gate charges
    and terminal peaks from the switching waveform, each against its limit row.

    A missing or unreadable waveform leaves the gate charges and the switching
    device peaks without a value, so the point fails rather than passing on
    the operating point alone. ``detail`` carries the per-window charges and
    the peaks with sign and time, for the record.
    """
    geo = design_geometry()
    vds = float(params["vds_meas"])
    m: dict[str, float | None] = {k: v for k, v in op.items()
                                   if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)}
    detail: dict = {"vdrv_v": vdrv_at(point.vdd, params), "windows": []}
    status, reason = "ok", None
    for tag in ("hs", "ls"):
        current = op.get(f"id_{tag}_a")
        m[f"id_{tag}_a"] = current
        ron = vds / current if current is not None and math.isfinite(current) and current > 0 else None
        m[f"ron_{tag}_ohm"] = ron
        m[f"ronw_{tag}_ohm_um"] = ron * geo[tag]["w_total_um"] if ron is not None else None
    # Static devices: their terminals never move, so the operating point is the peak.
    for instance in ("dchs", "dcls"):
        nodes = OP_DC_HS if instance == "dchs" else OP_DC_LS
        v = {n: op.get(f"v_{n}") for n in nodes}
        if any(x is None for x in v.values()):
            for tag in SWITCHES:
                for term in stressmeas.TERMINALS:
                    m[f"{instance}_{tag}_{term}_max_v"] = None
                m[f"{instance}_{tag}_gate_swing_v"] = None
            continue
        for tag, sw in SWITCHES.items():
            source = v[f"vin_dc_{instance[-2:]}"] if tag == "hs" else v[f"vss_dc_{instance[-2:]}"]
            peaks = _peaks([source], [v[f"sw_dc_{instance[-2:]}"]], [v[f"g{'h' if tag == 'hs' else 'l'}_dc_{instance[-2:]}"]])
            for term, value in peaks.items():
                m[f"{instance}_{tag}_{term}_max_v"] = value
            m[f"{instance}_{tag}_gate_swing_v"] = peaks["vgs"]
            detail[f"{instance}_{tag}_peaks"] = peaks
        on = "hs" if instance == "dchs" else "ls"
        detail[f"{instance}_measured_vds_on_v"] = abs(v[f"sw_dc_{instance[-2:]}"] - (
            v[f"vin_dc_{instance[-2:]}"] if on == "hs" else v[f"vss_dc_{instance[-2:]}"]))
    if data is None:
        for tag in SWITCHES:
            for term in stressmeas.TERMINALS:
                m[f"{tag}_{term}_max_v"] = None
            m[f"{tag}_gate_swing_v"] = None
            m[f"q_{tag}_on_pc"] = m[f"q_{tag}_off_pc"] = None
            m[f"q_{tag}_coupled_pc"] = m[f"q_{tag}_cycle_pc"] = None
        m["waveform_vsw_mean_err_v"] = m["period_gate_residual_pc"] = None
        return buck._result(point, m, limits, detail, status="error",
                            reason="no switching waveform: the gate charges and switching-device "
                                   "peaks have no value")
    t = data["t"]
    vin = [x for x in data["v(vin)"]]
    vss = [x for x in data["v(vss)"]]
    sw_node, gh, gl = data["v(sw)"], data["v(gh)"], data["v(gl)"]
    detail["switch_node_v"] = {"min": min(sw_node), "max": max(sw_node)}
    for tag, sw in SWITCHES.items():
        gate = gh if tag == "hs" else gl
        peaks = stressmeas.terminal_peaks(t, vin if tag == "hs" else vss, sw_node, gate)
        for term, peak in peaks.items():
            m[f"{tag}_{term}_max_v"] = peak["abs_v"]
        m[f"{tag}_gate_swing_v"] = peaks["vgs"]["abs_v"]
        detail[f"{tag}_peaks"] = peaks
    charges = gate_charges(data, params)
    for tag, sw in SWITCHES.items():
        for kind, edges in (("on", (f"{tag}_on",)), ("off", (f"{tag}_off",)),
                            ("coupled", sw["other"])):
            per_edge = []
            for edge in edges:
                per_edge += [charges["by_window"][edge][p][tag] for p in sorted(charges["by_window"][edge])]
            m[f"q_{tag}_{kind}_pc"] = abs(_worst(per_edge)) * 1e12
        periods = sorted({p for edge in EDGES for p in charges["by_window"][edge]})
        delivered = [sum(max(0.0, charges["by_window"][edge][p][tag]) for edge in EDGES) for p in periods]
        m[f"q_{tag}_cycle_pc"] = max(delivered) * 1e12
    detail["gate_charge_c_by_window"] = charges["by_window"]
    m["period_gate_residual_pc"] = abs(_worst(
        [v for row in charges["period_gate_residual_pc"].values() for v in row.values()]))
    ng = op.get("vsw_ngspice_mean_v")
    mean = sum(sw_node) / len(sw_node)
    m["vsw_mean_v"] = mean
    m["waveform_vsw_mean_err_v"] = abs(mean - ng) if ng is not None else None
    for w in edge_windows(params):
        detail["windows"].append({**w, "t_start_s": w["t_start_s"], "t_end_s": w["t_end_s"]})
    return buck._result(point, m, limits, detail, status=status, reason=reason)


def compare_dr0001(results: list[dict]) -> list[dict]:
    """Signed differences ``100 * (measured - estimate) / estimate`` from
    DR-0001 section 4.1 at its two sizing points and the gate-charge point."""
    by_key = {(r["point"]["corner"], r["point"]["temp_c"], r["point"]["vdd"]): r for r in results}
    out = []
    for key, est in DR0001_ESTIMATE.items():
        res = by_key.get(key)
        for kind, names in (("ron_ohm", {"hs": "ron_hs_ohm", "ls": "ron_ls_ohm"}),
                            ("ronw_ohm_um", {"hs": "ronw_hs_ohm_um", "ls": "ronw_ls_ohm_um"}),
                            ("qg_pc", {"hs": "q_hs_on_pc", "ls": "q_ls_on_pc"})):
            for tag in ("hs", "ls"):
                if kind not in est:
                    continue
                names_all = [names[tag]] if kind != "qg_pc" else [f"q_{tag}_on_pc", f"q_{tag}_off_pc"]
                measured = [res["measurements"].get(n) for n in names_all] if res and res["status"] == "ok" else [None]
                value = _worst(measured)
                estimate = est[kind][tag]
                out.append({
                    "corner": key[0], "temp_c": key[1], "vin_v": key[2], "switch": tag, "quantity": kind,
                    "measurements": names_all, "measured": value, "estimate": estimate,
                    "pct_diff": None if value is None else 100.0 * (value - estimate) / estimate,
                })
    return out


# ------------------------------------------------------------- execution ---

def _spiceinit_lines() -> list[str]:
    lines = []
    path = SIM_DIR / "spiceinit"
    if path.is_file():
        for raw in path.read_text().splitlines():
            line = raw.strip()
            if line and not line.startswith("*"):
                lines.append(line)
    return lines


def _batch_deck(deck: str, pdk: Pdk, names: dict[str, str]) -> str:
    """The composed deck as the fleet runs it: the model library through the
    worker's ``$PDK_ROOT`` (an absolute path under the submitting host's PDK
    root is refused before launch), the design netlist and the bench fragment
    by the names they are copied under beside the deck."""
    lib = absolute_path(pdk.model_lib)
    out = []
    for line in deck.splitlines():
        if line.startswith(f'.lib "{lib}"'):
            line = line.replace(f'"{lib}"', f'"$PDK_ROOT/{pdk.variant}/{pdk.model_lib_rel}"')
        for path, name in names.items():
            if line.startswith(f'.include "{path}"'):
                line = f'.include "{name}"'
        out.append(line)
    return "\n".join(out) + "\n"


def submit_klt_sim(decks: list[dict], variant: str, request_path: Path, outdir: Path, report_path: Path,
                   capacity_wait_s: int, error: type[Exception], on_stderr=None) -> dict:
    """The fleet submission every batch-deck bench shares: write the ``decks``
    request, run ``klt sim`` and return the report it prints. Exits 3 and 4
    still carry a report, which the caller collects unit by unit; any other
    nonzero exit raises ``error`` with the tail of the transcript."""
    request = {
        "backend": "batch",
        "models": {"pdk": variant},
        "decks": decks,
        "options": {"ngspice_init": list(NGSPICE_INIT), "require_pdk_match": True},
        "batch": {"capacity_wait_s": int(capacity_wait_s)},
    }
    request_path.write_text(json.dumps(request, indent=2) + "\n")
    argv = ["klt", "sim", str(request_path), "--backend", "batch", "--format", "json",
            "--wait-for-capacity", str(capacity_wait_s), "-o", str(outdir), "--report-out", str(report_path)]
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    transcript = proc.stdout + "\n" + proc.stderr
    if on_stderr is not None:
        on_stderr(transcript)
    if proc.returncode not in (0, 3, 4):
        raise error(f"klt sim exited {proc.returncode} without a report:\n{transcript.strip()[-4000:]}")
    return json.loads(proc.stdout)


def submit_batch(tb, pdk, points, bundle: Path, workspace: Path, capacity_wait_s: int,
                 on_stderr=None) -> tuple[list[PointResult], dict]:
    """Run every point's deck on the fleet through ``klt sim`` (a ``decks``
    request: the harness composes, klt transports) and collect the logs,
    waveforms and report. Raises :class:`BenchError` with the transcript when
    klt exits without a report."""
    deck_dir = workspace / "decks"
    deck_dir.mkdir(parents=True, exist_ok=True)
    design_name = "design_half_bridge.spice"
    fragment_name = tb.include_path.name
    shutil.copyfile(DESIGN_NETLIST, deck_dir / design_name)
    if absolute_path(tb.include_path) != absolute_path(deck_dir / fragment_name):
        shutil.copyfile(tb.include_path, deck_dir / fragment_name)
    names = {str(absolute_path(DESIGN_NETLIST)): design_name, str(absolute_path(tb.include_path)): fragment_name}
    decks = []
    decks_by_id = {}
    for point in points:
        text = _batch_deck(compose_deck(tb, pdk, point, num_threads=1, extra_subckts=design_include),
                           pdk, names)
        name = f"{point.corner_id}.spice"
        (deck_dir / name).write_text(text)
        decks.append({"id": point.corner_id, "deck": f"decks/{name}", "outputs": [WAVE_FILENAME],
                      "timeout_s": max(1, 3480 // len(points))})
        decks_by_id[point.corner_id] = text
    outdir = workspace / "klt-sim"
    report = submit_klt_sim(decks, pdk.variant, workspace / "powerstage.request.json", outdir,
                            bundle / "klt-sim-report.json", capacity_wait_s, BenchError, on_stderr)
    results = []
    for unit in report.get("units", []):
        point = next(p for p in points if p.corner_id == unit["id"])
        unit_dir = outdir / unit["id"]
        log = ""
        for stream in ("stdout", "stderr"):
            if unit.get(stream) and (unit_dir / Path(unit[stream]).name).is_file():
                log += (unit_dir / Path(unit[stream]).name).read_text(errors="replace") + "\n"
        log_path = bundle / f"{point.corner_id}.log"
        log_path.write_text(log or f"klt sim unit {unit['id']}: {unit['status']} {unit.get('diagnostics')}\n")
        deck_path = bundle / f"{point.corner_id}.spice"
        deck_path.write_text(decks_by_id[unit["id"]])
        measurements = parse_measurements(log)
        wave = unit_dir / WAVE_FILENAME
        if unit["status"] != "pass":
            if wave.is_file():
                wave.unlink()
            status = "timeout" if unit["status"] == "timeout" else "failed"
            message = f"klt sim unit {unit['status']} exit {unit.get('exit_code')}: " + \
                      "; ".join(d.get("message", d.get("code", "")) if isinstance(d, dict) else str(d)
                                for d in unit.get("diagnostics", []))
        elif WAVE_FILENAME not in unit.get("outputs", []):
            status, message = "failed", f"klt sim unit did not produce {WAVE_FILENAME}"
        else:
            status, message = "ok", ""
            shutil.move(str(wave), str(workspace / f"{point.corner_id}-{WAVE_FILENAME}"))
        results.append(PointResult(
            point=point, status=status, measurements=measurements,
            seconds=unit.get("duration_s") or 0.0, deck=deck_path.name, log=log_path.name,
            deck_path=deck_path, log_path=log_path, message=message,
        ))
    return results, report


def batch_environment(report: dict, pins: dict) -> tuple[dict, str, list[toolchain_mod.Drift]]:
    """Read and check the worker versions used for simulation and provenance."""
    remote = (report.get("environment") or {}).get("remote") or {}
    worker = remote.get("worker_environment") or {}
    pdk = worker.get("pdk")
    if not isinstance(pdk, dict):
        pdk = {}
    version = pdk.get("stamp_text") or "unknown"
    comparison = worker.get("pdk_stamp_comparison") or {}
    checked_version = version
    if comparison.get("status") == "mismatch":
        checked_version = f"{version} (worker reports mismatch)"
    provenance = {
        "name": "sky130", "variant": pdk.get("variant", "unknown"),
        "version": version, "discovered_via": "klt sim worker",
    }
    engines = set()
    for unit in report.get("units", []):
        engine = str(unit.get("engine_version") or "unknown")
        if engine != "unknown" and "ngspice-" not in engine:
            engine = f"ngspice-{engine}"
        engines.add(engine)
    ngspice = ", ".join(sorted(engines)) or "unknown"
    drifts = toolchain_mod.check(checked_version, ngspice, sys.version.split()[0], pins)
    if len(engines) > 1:
        drifts.append(toolchain_mod.Drift(
            tool="ngspice", pinned="one worker version", found=ngspice,
            detail="fleet units report different engine versions"))
    return provenance, ngspice, drifts


def batch_toolchain(report: dict, pins) -> list[toolchain_mod.Drift]:
    """Return the fleet drift checks for the power-stage run."""
    _, _, drifts = batch_environment(report, pins)
    return drifts


def _excerpt(data: dict[str, list[float]], params: dict) -> str:
    """wrdata-style text of the rows inside every integration window."""
    t = data["t"]
    lines = []
    for w in edge_windows(params):
        tt, cols = buckmeas.window(t, [data[n] for n in WAVE_NAMES[1:]], w["t_start_s"], w["t_end_s"])
        lines.append(f"* window {w['edge']} period {w['period']} t_start={w['t_start_s']!r} "
                     f"t_end={w['t_end_s']!r}")
        lines.append("".join(f"{name:>16s}" for name in WAVE_NAMES))
        for k in range(len(tt)):
            lines.append("".join(f"{v:16.7e}" for v in [tt[k]] + [c[k] for c in cols]))
    return "\n".join(lines) + "\n"


def run_powerstage(
    *,
    backend: str = "batch",
    quick: bool = False,
    corners: tuple[str, ...] | list[str] = buck.PROCESS_CORNERS,
    workdir: str | Path | None = None,
    allow_toolchain_drift: bool = False,
    require_pdk: bool = False,
    plant_v: float | None = None,
    capacity_wait_s: int = 600,
    jobs: int = 1,
    out=None,
) -> int:
    """Characterize the half bridge over the PVT grid and write the record.

    ``backend`` is ``batch`` (``klt sim`` on the fleet, the recorded run) or
    ``local`` (the harness's own ``ngspice -b``, for a single-point probe).
    ``quick`` runs the three DR-0001 comparison points instead of all 60 and
    writes nothing; ``plant_v`` (the negative control) writes nothing either.
    Exit 0: the record is ``characterized`` (or the run skipped, printed, with
    ``require_pdk`` off). Exit 1: a check failed or a point did not complete;
    2: a bad selection or bench; 3: toolchain drift.
    """
    out = out if out is not None else sys.stdout
    if backend not in ("batch", "local"):
        print(f"error: unknown backend {backend!r}; expected batch or local", file=sys.stderr)
        return 2
    try:
        tb = load_bench(plant_v)
        resolved = resolve_corners(list(corners))
        subset = QUICK_SUBSET if quick else None
        points = buck._grid(resolved, subset)
        check_unique_artifact_ids(points)
        geo = design_geometry()
        design_include(None)
    except (KeyError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        pdk, ngspice, toolchain = buck.resolve_environment(allow_toolchain_drift)
    except buck.SmokeSkip as exc:
        verdict = "FAIL" if require_pdk else "SKIP"
        print(f"{verdict}: simulation stage -- {exc}", file=out)
        return 1 if require_pdk else 0
    except buck.SmokeRefused as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code

    sections = [c.name for c in resolved]
    missing = buck.missing_corner_sections(pdk.model_lib.read_text(), sections)
    if missing:
        print(f"error: {pdk.model_lib} declares no .lib section(s) {', '.join(missing)}; nothing simulated.",
              file=sys.stderr)
        return 1
    try:
        limits = stress_rows(buck.load_limits())
    except buck.LimitsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    tb.checks = dict(limits)
    from .testbench import validate_netlist
    validate_netlist(tb)

    started = _dt.datetime.now(_dt.timezone.utc)
    git = git_provenance(SIM_DIR.parent)
    record_it = plant_v is None and not quick
    parent = Path(workdir) if workdir else tb.experiment_dir / "_build"
    parent.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp(prefix="powerstage-", dir=parent))
    bundle = None
    record_id = None
    if record_it:
        record_id, bundle = reserve_record_id(SIM_DIR.parent, tb.experiment_dir, started, git)
        freeze(tb, bundle / "frozen")
        design_copy = bundle / "design_half_bridge.spice"
        design_copy.write_bytes(DESIGN_NETLIST.read_bytes())
    else:
        freeze(tb, workspace / "frozen")
    print(f"PDK: {pdk.variant} ({pdk.version}) via {pdk.source}; models {pdk.model_lib}", file=out)
    print(f"ngspice: {ngspice}; toolchain pins {'conform' if toolchain['conforms'] else 'DRIFTED (allowed)'}",
          file=out)
    print(f"grid: {len(points)} point(s) of {', '.join(sections)} x "
          f"{', '.join(f'{t:g}' for t in buck.TEMPERATURES_C)}C x "
          f"{', '.join(f'{v:g}' for v in buck.VIN_POINTS_V)}V"
          f"{' (quick subset)' if subset is not None else ''} on backend {backend}", file=out)
    print(f"design: {DESIGN_NETLIST.relative_to(SIM_DIR.parent)} "
          f"sha256 {hashlib.sha256(DESIGN_NETLIST.read_bytes()).hexdigest()[:16]}...: "
          + ", ".join(f"{tag} {g['finger_um']:g} um x {g['nf']} x {g['m']} = {g['w_total_um'] / 1000:g} mm"
                      for tag, g in geo.items()), file=out)
    print(f"scratch workspace: {workspace}; evidence bundle: {bundle or '(none: not recorded)'}", file=out)

    if backend == "local":
        if (SIM_DIR / "spiceinit").is_file():
            shutil.copyfile(SIM_DIR / "spiceinit", workspace / ".spiceinit")
        raw = []
        for point in points:
            res = run_point(tb, pdk, point, workspace, timeout_s=1800, log_dir=bundle, num_threads=1,
                            extra_subckts=design_include)
            if res.status == "ok":
                shutil.move(str(workspace / WAVE_FILENAME), str(workspace / f"{point.corner_id}-{WAVE_FILENAME}"))
            raw.append(res)
    else:
        try:
            scratch_bundle = workspace / "bundle"
            scratch_bundle.mkdir(parents=True, exist_ok=True)
            raw, report = submit_batch(tb, pdk, points, bundle or scratch_bundle, workspace,
                                       capacity_wait_s, on_stderr=None)
        except BenchError as exc:
            if bundle is not None:
                mark_incomplete(bundle, f"batch submit failed: {exc}")
            print(f"error: {exc}", file=sys.stderr)
            return 1
        drifts = batch_toolchain(report, toolchain_mod.load_pins(SIM_DIR))
        if drifts and not allow_toolchain_drift:
            if bundle is not None:
                mark_incomplete(bundle, "fleet toolchain drift: " + toolchain_mod.format_drifts(drifts))
            print(toolchain_mod.format_drifts(drifts), file=sys.stderr)
            return 3
        remote = (report.get("environment") or {}).get("remote") or {}
        print(f"fleet: job {remote.get('job_id')} on {remote.get('instance_type')}; "
              f"report status {report.get('status')}", file=out)
        worker = remote.get("worker_environment") or {}
        tb.evidence.extra["fleet_job"] = (
            f"klt sim decks job {remote.get('job_id')} on {remote.get('instance_type')}; worker PDK stamp "
            f"{(worker.get('pdk') or {}).get('stamp_text')} ({(worker.get('pdk_stamp_comparison') or {}).get('status')}, "
            f"required), report klt-sim-report.json in the bundle")

    results: list[dict] = []
    for res in raw:
        if res.status != "ok":
            results.append(buck._result(res.point, dict(res.measurements), limits, {"run": res.message},
                                        status=res.status, reason=res.message))
            print(_format_point(results[-1]), file=out)
            continue
        op = {k: v for k, v in res.measurements.items() if not k.startswith("q_")}
        wave_path = workspace / f"{res.point.corner_id}-{WAVE_FILENAME}"
        data = None
        try:
            data = buckmeas.read_wrdata(wave_path, WAVE_NAMES)
            buckmeas.validate_columns(data, WAVE_NAMES)
        except ValueError as exc:
            results.append(buck._result(res.point, op, limits, {"waveform": str(exc)}, status="error",
                                        reason=f"waveform unreadable: {exc}"))
            continue
        results.append(measure_point(res.point, op, data, tb.params, limits))
        if bundle is not None:
            with gzip.open(bundle / f"wave-{res.point.corner_id}.txt.gz", "wt") as fh:
                fh.write(_excerpt(data, tb.params))
        print(_format_point(results[-1]), file=out)

    if not record_it:
        ok = sum(1 for r in results if r["pass"])
        print(f"{ok}/{len(results)} points passed; nothing recorded ({'plant_v=' + str(plant_v) if plant_v else 'quick'})",
              file=out)
        return 0 if ok == len(results) else 1

    wall = (_dt.datetime.now(_dt.timezone.utc) - started).total_seconds()
    # The generic core's matrix check expects the nominal supply +/- 10 % (4.5 V
    # here); the buck's mandated matrix is C-full (spec 0.1), which this grid
    # covers completely, so the subset line carries that as its justification.
    record = build_record(tb, pdk, points, _as_point_results(results, raw), ngspice, SIM_DIR.parent,
                          record_id, started.isoformat(), wall, claim=tb.claim, supersedes="",
                          subset_reason=MATRIX_JUSTIFICATION, git=git, toolchain=toolchain,
                          evidence_dir=bundle)
    record["characterization"] = {
        "design_netlist": str(DESIGN_NETLIST.relative_to(SIM_DIR.parent)),
        "design_sha256": hashlib.sha256(DESIGN_NETLIST.read_bytes()).hexdigest(),
        "geometry": geo, "params": tb.params,
        "vdrv_by_vin_v": {f"{v:g}": vdrv_at(v, tb.params) for v in buck.VIN_POINTS_V},
        "sign_convention": ("i_g = sign * i(Vg) with sign +1 for the HS driver (Vgh gh vin: charge drawn out of "
                            "the gate turns it on) and -1 for the LS driver (Vgl gl 0: charge delivered into the "
                            "gate turns it on); q_<sw>_on_pc and q_<sw>_off_pc are the magnitudes over the "
                            "switch's own turn-on and turn-off windows, q_<sw>_coupled_pc the magnitude through "
                            "the same gate during the other switch's edges (Miller-coupled), q_<sw>_cycle_pc the "
                            "largest on-polarity charge the driver moves per period."),
        "dr0001_comparison": compare_dr0001(results),
        "ngspice_options": list(tb.options),
        "points": {r["point"]["corner_id"]: {"detail": r["detail"], "checks": r["checks"]} for r in results},
    }
    record["_evidence_lines"] = tb.evidence.render_lines() + [
        f"- **Design netlist**: `{DESIGN_NETLIST.relative_to(SIM_DIR.parent)}` "
        f"sha256 `{record['characterization']['design_sha256'][:16]}…`",
        f"- **Backend**: {backend}",
    ]
    rc = _write_record(record, tb.experiment_dir, bundle)
    if rc is None:
        return 1
    finalize_bundle(bundle)
    return rc


def _as_point_results(results: list[dict], raw: list[PointResult]) -> list[PointResult]:
    """The graded measurements back on the PointResults build_record reads."""
    by_id = {r.point.corner_id: r for r in raw}
    out = []
    for r in results:
        base = by_id.get(r["point"]["corner_id"])
        if base is None:
            continue
        out.append(PointResult(point=base.point, status=r["status"], measurements=dict(r["measurements"]),
                               seconds=base.seconds, deck=base.deck, log=base.log,
                               deck_path=base.deck_path, log_path=base.log_path, message=r["reason"] or ""))
    return out


def _write_record(record: dict, experiment_dir: Path, bundle: Path | None):
    """Append-only write with this block's layout; the record's status is the
    exit code (characterized 0, fail/error 1)."""
    path = experiment_dir / RECORDS_DIR / f"{record['record_id']}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = render_powerstage(record)
    try:
        with open(path, "x", encoding="utf-8") as fh:
            fh.write(text)
    except FileExistsError as exc:
        raise buck.LimitsError(f"{path} already exists; append-only evidence is never rewritten") from exc
    print(f"wrote {path}", file=sys.stderr)
    print(f"raw logs and decks: {bundle}", file=sys.stderr)
    if record["status"] not in ("characterized", "pass"):
        return 1
    return 0


def _fmt(value) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        if value != 0 and (abs(value) < 1e-3 or abs(value) >= 1e5):
            return f"{value:.4e}"
        return f"{value:.4g}"
    return str(value)


def _format_point(res: dict) -> str:
    p = res["point"]
    head = f"{p['corner']:2s} {p['temp_c']:g}C {p['vdd']:g}V".ljust(20)
    if res["status"] != "ok":
        return f"{head} FAIL  {res['status']}: {res['reason']}"
    m = res["measurements"]
    line = (f"{head} {'PASS' if res['pass'] else 'FAIL'}  vdrv={_fmt(res['detail']['vdrv_v'])}V"
            f"  ron(hs/ls)={_fmt(m.get('ron_hs_ohm'))}/{_fmt(m.get('ron_ls_ohm'))} ohm"
            f"  q_on(hs/ls)={_fmt(m.get('q_hs_on_pc'))}/{_fmt(m.get('q_ls_on_pc'))} pC"
            f"  q_off={_fmt(m.get('q_hs_off_pc'))}/{_fmt(m.get('q_ls_off_pc'))} pC"
            f"  |vgd|(hs/ls)={_fmt(m.get('hs_vgd_max_v'))}/{_fmt(m.get('ls_vgd_max_v'))} V")
    for name, check in res["checks"].items():
        if not check["pass"]:
            line += f"\n{' ' * 20}  FAIL {name} = {_fmt(check['value'])} ({check['reason']})"
    return line


def render_powerstage(record: dict) -> str:
    """The characterization record: the harness's plain record, then the
    bias, the grid, the DR-0001 comparison and the stress verdicts."""
    char = record.get("characterization") or {}
    lines = [render_markdown(record).rstrip(), ""]
    if not char:
        return "\n".join(lines) + "\n"
    params = char["params"]
    lines += ["## Characterization", "", "### Bias and stimulus", ""]
    lines += [f"- **Design netlist**: `{char['design_netlist']}` (sha256 `{char['design_sha256']}`), "
              "the half bridge as derived from the xschem schematic; source-tied bulk; "
              "W, L, nf and m only, so the library defaults apply to everything else.",
              "- **Geometry**: " + "; ".join(
                  f"{tag.upper()} {g['model']} finger {g['finger_um']:g} µm × {g['nf']} × m = {g['m']} = "
                  f"{g['w_total_um'] / 1000:g} mm at L = {g['l_um']:g} µm" for tag, g in char["geometry"].items()),
              f"- **On-resistance**: |VDS| = {params['vds_meas'] * 1e3:g} mV with the switch on, the other off, "
              "read at the operating point of a statically biased instance; R_on = |VDS| / |I_D| with I_D the "
              "source-side rail current. Source-tied bulk, as in the DR-0001 appendix screen.",
              f"- **Gate drive (bench, independent of the VDRV clamp design)**: VDRV = min(VIN, {params['vdrv_max']:g} V); "
              "the HS gate swings VIN ↔ VIN − VDRV, the LS gate 0 ↔ VDRV. Applied VDRV by VIN: "
              + ", ".join(f"{k} V → {v:g} V" for k, v in char["vdrv_by_vin_v"].items()) + ".",
              f"- **Switching stimulus**: an ideal {params['i_load']:g} A current sink at SW (the inductor's "
              f"constant current through a commutation); trapezoid gate edges of {params['t_edge'] * 1e9:g} ns; "
              f"an edge ends {(params['t_hs_on'] - params['t_ls_off'] - params['t_edge']) * 1e9:g} ns before the next "
              f"starts; period {params['tper'] * 1e9:g} ns, two periods, {params['t_stop'] * 1e9:g} ns simulated "
              f"at a {params['t_step'] * 1e9:g} ns maximum step with "
              f"{', '.join(char.get('ngspice_options') or ('default',))} integration. "
              "An ideal diode across the LS stands in for the body diode during the dead time (the screening "
              "geometry gives the model junctions zero area).",
              f"- **Integration windows**: [t_edge − {params['t_margin'] * 1e9:g} ns, t_edge + {params['t_edge'] * 1e9:g} ns + "
              f"{params['t_margin'] * 1e9:g} ns] per edge and period, both periods reported in the bundle's "
              "`wave-*.txt.gz` excerpts at full resolution; each summary charge is the larger magnitude of the two.",
              f"- **Sign convention**: {char['sign_convention']}",
              f"- **Drive cap**: every power gate's |VGS| ≤ {DRIVE_CAP_V:g} V (spec ``VABS``/``DEV``), graded "
              "separately from the model-validity peaks of `sim/limits.json`.", ""]
    lines += ["### DR-0001 §4.1 comparison", "",
              "Signed difference `100 × (measured − estimate) / estimate`. The estimate is feasibility sizing, "
              "not a result; a positive difference is a worse result and is the one retained.", "",
              "| Condition | Switch | Quantity | Estimate | Measured | Difference |", "|---|---|---|---|---|---|"]
    for row in char["dr0001_comparison"]:
        cond = f"{row['corner']} / {row['temp_c']:g} °C / {row['vin_v']:g} V"
        lines.append(f"| {cond} | {row['switch'].upper()} | {row['quantity']} | {_fmt(row['estimate'])} | "
                     f"{_fmt(row['measured'])} | {('n/a' if row['pct_diff'] is None else format(row['pct_diff'], '+.1f') + ' %')} |")
    lines += ["", "### Grid", "",
              "| Point | VDRV (V) | R_on HS (Ω) | R_on LS (Ω) | Q_on HS (pC) | Q_off HS (pC) | Q_on LS (pC) | Q_off LS (pC) | "
              "|VGS| HS (V) | |VGD| HS (V) | |VDS| HS (V) | |VGS| LS (V) | |VGD| LS (V) | |VDS| LS (V) | Verdict |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in record["points"]:
        m = r["measurements"]
        cond = f"{r['corner']} {r['temp_c']:g} °C {r['vdd']:g} V"
        checks = char["points"].get(r["corner_id"], {}).get("checks", {})
        verdict = ("pass" if all(c["pass"] for c in checks.values()) else "fail") if r["status"] == "ok" else r["status"]
        lines.append(f"| {cond} | {_fmt(char['points'].get(r['corner_id'], {}).get('detail', {}).get('vdrv_v'))} | "
                     + " | ".join(_fmt(m.get(k)) for k in ("ron_hs_ohm", "ron_ls_ohm", "q_hs_on_pc", "q_hs_off_pc",
                                                          "q_ls_on_pc", "q_ls_off_pc", "hs_vgs_max_v", "hs_vgd_max_v",
                                                          "hs_vds_max_v", "ls_vgs_max_v", "ls_vgd_max_v", "ls_vds_max_v"))
                     + f" | {verdict} |")
    lines += ["", "### Reading the verdicts", "",
              "A point fails when any graded quantity is outside its limit; the graded quantities are the "
              "peak |VGS|, |VGD| and |VDS| of all six simulated devices against `sim/limits.json` "
              "(`terminal_model_validity_v`, the model-validity screening thresholds), every power gate's "
              "|VGS| against the 5.0 V drive cap, the agreement of the waveform Python read with the "
              "simulator's own mean of V(SW), and the net charge through each gate per period (a periodic "
              "run moves no net charge). Spec §0.6 grades `VABS` on the signed VDS, VGS and VBS ranges, "
              "which these peaks bound (VBS is 0: the bulk is tied to the source in the netlist); the VGD "
              "threshold is a screening threshold. During the dead time SW sits a diode drop below ground, "
              "so the HS gate-drain voltage is VIN plus that drop whenever the HS is off: above the 5.5 V "
              "screening threshold for VIN of 5.0 V and 5.5 V, the finding the smoke bench's capped probe "
              "rail was set aside for. It is a property of a PMOS high side at those inputs, not of the "
              "gate drive, which never exceeds 5.0 V.", ""]
    lines += ["### Findings", ""]
    fails = [f"{cid}: " + ", ".join(f"{n} = {_fmt(c['value'])} ({c['reason']})"
                                    for n, c in pt["checks"].items() if not c["pass"])
             for cid, pt in char["points"].items() if any(not c["pass"] for c in pt["checks"].values())]
    lines += [f"- {f}" for f in fails] or ["- Every graded quantity is within its limit at every point."]
    lines.append("")
    return "\n".join(lines)
