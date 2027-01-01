"""sky130A corner, voltage-domain and terminal-stress wiring for the buck,
the config-driven grader, and the smoke run that proves the pipeline.

BLOCK-SPECIFIC EXTENSION of the generic core (README.md, "Extension points").
Everything generic (PDK discovery, the five-corner sweep, deck composition,
execution, the pin preflight) is used from the core as is; this module adds
what the core cannot know:

    VIN_POINTS_V / VOLTAGE_DOMAINS   the two-rail PVT wiring: VIN (the
                                     ``vdd_val`` the harness sweeps, 3.0 V to
                                     5.5 V on 5 V-rated devices) and the
                                     1.8 V core rail
    lib_sections / missing_corner_sections
                                     does the resolved sky130.lib.spice
                                     declare the .lib sections a run asks for
    build_pvt_grid / smoke_selection process x temperature x VIN factorial;
                                      the smoke's corners, resolved once for
                                      its grid and its library check
    lc_fixture                       extra_subckts hook injecting
                                     sim/common/lc_parasitics.spice
    load_limits / grade              thresholds read from sim/limits.json;
                                     a missing value or limit never passes
    smoke_testbench / measure_point / run_smoke
                                     the ideal-switch smoke bench and the
                                     measurement pipeline over its waveform

The smoke is a toolchain and pipeline check, not a claim against any spec
row: it writes no evidence record. Without the pinned PDK or ngspice it says
so and skips (exit 0), so the same command runs in PDK-free unit-test CI.

Modeled on 2AMLogic/sky130-ldo's harness bring-up (sim/pdk.json pin,
sim/spiceinit, the --require-pdk skip semantics of sim/selftest.sh) and
2AMLogic/gf180-buck's sim/buck-ideal bench.
"""

from __future__ import annotations

import datetime as _dt
import functools
import json
import math
import shutil
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

from . import buckmeas, stressmeas
from . import toolchain as toolchain_mod
from .corners import (
    DEFAULT_TEMPERATURES_C,
    Corner,
    PvtPoint,
    build_grid,
    check_unique_artifact_ids,
    resolve_corners,
)
from .pdk import Pdk, PdkConfigError, PdkNotFound, find_pdk
from .runner import (
    NgspiceMissing,
    PointResult,
    absolute_path,
    ngspice_version,
    run_point,
)
from .strict_json import no_duplicate_keys, reject_constant
from .testbench import (
    Testbench,
    directive_kind,
    reserved_param_collisions,
    validate_netlist,
)

SIM_DIR = Path(__file__).resolve().parent.parent
COMMON_DIR = SIM_DIR / "common"
LIMITS_FILE = SIM_DIR / "limits.json"
SPICEINIT_FILE = SIM_DIR / "spiceinit"
LC_FIXTURE = COMMON_DIR / "lc_parasitics.spice"
SMOKE_NETLIST = COMMON_DIR / "smoke_ideal_buck.spice"

#: Input rail of the buck: the README target range, swept as the harness's
#: ``vdd_val``. Not a nominal supply +/-10 % (the core's default grid): a
#: regulator's input range is absolute, so the grid names its points.
VIN_POINTS_V: tuple[float, ...] = (3.0, 3.3, 5.0, 5.5)
TEMPERATURES_C: tuple[float, ...] = DEFAULT_TEMPERATURES_C
NOMINAL_VIN_V = 5.0
PROCESS_CORNERS: tuple[str, ...] = ("tt", "ff", "ss", "fs", "sf")
VDD_CORE_V = 1.8

#: The two voltage domains of the block (CLAUDE.md voltage-domain discipline):
#: which rail feeds which device class, and which rail the harness sweeps.
VOLTAGE_DOMAINS: dict[str, dict] = {
    "vin": {
        "range_v": (VIN_POINTS_V[0], VIN_POINTS_V[-1]),
        "device_class": "5 V-rated sky130_fd_pr (g5v0d10v5) on every switch-node, "
                        "gate-drive and high-voltage-sense part",
        "swept_as": "vdd_val",
    },
    "vdd": {
        "nominal_v": VDD_CORE_V,
        "device_class": "1.8 V core sky130_fd_pr (01v8)",
        "swept_as": "params.vdd_1v8",
    },
}

#: The default smoke run: one PVT point per axis extreme plus a second
#: process corner at the nominal point, so the run is short and still shows
#: that corner switching takes effect.
QUICK_SUBSET: tuple[tuple[str, float, float], ...] = (
    ("tt", 27.0, 3.3),
    ("ss", 27.0, 3.3),
    ("ss", -40.0, 3.0),
    ("ff", 125.0, 5.5),
)

#: The 5 V half-bridge probe devices of the smoke bench, by tag.
PROBE_MODELS: dict[str, str] = {
    "hs": "sky130_fd_pr__pfet_g5v0d10v5",
    "ls": "sky130_fd_pr__nfet_g5v0d10v5",
}

#: MOS instance parameters the design benches leave to the library defaults.
FORBIDDEN_MOS_PARAMS = ("ad", "as", "pd", "ps", "nrd", "nrs", "sa", "sb", "sd", "mult")

#: On-voltage above which each probe device counts as on for the dead-time
#: measure: the nominal |Vth0| of the two models in the pinned library
#: (0.789 V and 1.011 V). The corner skew of +/-40 mV moves an edge by 8 ps.
PROBE_THRESHOLDS_V: dict[str, float] = {"hs": 1.011, "ls": 0.789}

#: When every same-temperature, same-VIN corner group of both probe
#: on-resistances spreads less than this over the process corners, the models
#: are corner-blind (identical in every section) and the run fails.
MIN_CORNER_SPREAD = 1e-6

TERMINAL_SECTION = "terminal_model_validity_v"
LIMIT_BOUNDS = ("min", "max")
SMOKE_LIMITS_SECTION = "smoke_ideal_buck"
WAVE_FILENAME = "wave.txt"
#: The smoke bench's wrdata file: one column per ``(name, ngspice vector)``
#: pair, in the order the deck writes them. The name is what the Python
#: side reads the column as (``WAVE_NAMES``); the vector is the expression
#: the control block exports. The input current is a named vector because a
#: leading ``-`` in a wrdata argument is read as an option.
WAVE_VECTORS: tuple[tuple[str, str], ...] = (
    ("v(out)", "v(out)"),
    ("i(l)", "i(Vsense)"),
    ("v(sw)", "v(sw_d)"),
    ("v(vin)", "v(vsrc)"),
    ("i(in)", "iin"),
    ("v(gh)", "v(gh)"),
    ("v(gl)", "v(gl)"),
    ("v(pv)", "v(pv)"),
    ("v(sw2)", "v(sw2)"),
    ("v(gh2)", "v(gh2)"),
    ("v(gl2)", "v(gl2)"),
)
WAVE_NAMES: tuple[str, ...] = ("t",) + tuple(name for name, _ in WAVE_VECTORS)


class LimitsError(ValueError):
    """``sim/limits.json`` cannot be used as written."""


class SmokeSkip(RuntimeError):
    """The smoke cannot run on this host; ``str()`` is the skip reason."""


class SmokeRefused(RuntimeError):
    """The smoke refuses to simulate; ``str()`` is the diagnostic and
    ``exit_code`` the CLI exit (1 malformed pins, 3 toolchain drift)."""

    def __init__(self, message: str, exit_code: int = 1):
        super().__init__(message)
        self.exit_code = exit_code


def instance_params(text: str, *, error_type: type[ValueError]) -> dict[str, str]:
    """Read a device card's name=value pairs in card order, folding key case."""
    out: dict[str, str] = {}
    for token in text.split():
        key, sep, value = token.partition("=")
        if not sep:
            raise error_type(f"device parameter {token!r} is not name=value")
        out[key.lower()] = value
    return out


def lib_sections(text: str) -> set[str]:
    """``.lib`` section names a model-library file declares.

    Only the section form (``.lib tt`` ... ``.endl tt``) counts, recognized
    by the spellings ngspice honors (``testbench.directive_kind``); the
    include form (``.lib "file" tt``) declares nothing.
    """
    names: set[str] = set()
    for raw in text.splitlines():
        parts = raw.split()
        if len(parts) == 2 and directive_kind(parts[0]) == ".lib":
            names.add(parts[1])
    return names


def missing_corner_sections(text: str, names: tuple[str, ...] | list[str]) -> list[str]:
    """Corner section names a run asks for that ``text`` (a model library)
    does not declare, in the order asked for."""
    have = lib_sections(text)
    return [name for name in names if name not in have]


def _grid(
    resolved: list[Corner],
    subset: tuple[tuple[str, float, float], ...] | None,
    *,
    supplies: tuple[float, ...] = VIN_POINTS_V,
) -> list[PvtPoint]:
    """Validate the full process x temperature x supply grid, then select
    the requested coordinates in grid order with their original indices."""
    points = build_grid(resolved, TEMPERATURES_C, list(supplies))
    check_unique_artifact_ids(points)
    if subset is None:
        return points
    wanted = {(c, float(t), float(v)) for c, t, v in subset}
    present = {(p.corner.name, p.temp_c, p.vdd) for p in points}
    outside = wanted - present
    if outside:
        raise ValueError(
            f"subset point(s) outside the grid: {sorted(outside)}; grid is "
            f"{', '.join(c.name for c in resolved)} x {TEMPERATURES_C} C x {supplies} V"
        )
    return [p for p in points if (p.corner.name, p.temp_c, p.vdd) in wanted]


def _quick_subset(resolved: list[Corner]) -> tuple[tuple[str, float, float], ...] | None:
    """The quick points that belong to ``resolved``, or None (the caller's
    full grid) when none of them do."""
    names = {corner.name for corner in resolved}
    subset = tuple(point for point in QUICK_SUBSET if point[0] in names)
    return subset or None


def build_pvt_grid(
    corners: tuple[str, ...] | list[str] = PROCESS_CORNERS,
    subset: tuple[tuple[str, float, float], ...] | None = None,
) -> list[PvtPoint]:
    """Process x temperature x VIN grid of ``corners`` in the core's stable
    order, or the ``(corner, temp_c, vin)`` points of ``subset`` (which must
    lie in it). Selection is validated before anything is simulated: an
    unknown corner or a subset point outside the grid raises, it never
    silently drops."""
    return _grid(resolve_corners(list(corners)), subset)


def quick_subset(
    corners: tuple[str, ...] | list[str],
) -> tuple[tuple[str, float, float], ...] | None:
    """The quick points that belong to ``corners``, or None (the caller's
    full grid) when ``corners`` names none of them."""
    return _quick_subset(resolve_corners(list(corners)))


def smoke_selection(
    corners: tuple[str, ...] | list[str], quick: bool
) -> tuple[list[Corner], list[PvtPoint], tuple[tuple[str, float, float], ...] | None]:
    """The smoke's corner selection, resolved once: the corners every section
    is asked for (sampled or not), the points to simulate and the quick
    subset they came from (None: the full grid)."""
    resolved = resolve_corners(list(corners))
    subset = _quick_subset(resolved) if quick else None
    return resolved, _grid(resolved, subset), subset


def lc_fixture(pdk: Pdk) -> list[str]:
    """``extra_subckts`` hook: inject the shared external LC and package
    parasitic fixture (``sim/common/lc_parasitics.spice``) ahead of the
    testbench fragment. A missing fixture is refused before any launch."""
    fixture = absolute_path(LC_FIXTURE)
    if not fixture.is_file():
        raise FileNotFoundError(f"shared fixture {fixture} does not exist")
    return [f'.include "{fixture}"']


def _finite(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _check_rows(section: object, source: str) -> dict[str, dict[str, float]]:
    """``{check: {min?, max?}}``: every bound a finite number, every row with
    at least one bound and ``min <= max``."""
    rows: dict[str, dict[str, float]] = {}
    for name, row in section.items():
        if not isinstance(row, dict):
            raise LimitsError(
                f"{source}: limit row {name!r} must be an object, got {type(row).__name__}"
            )
        unknown = sorted(k for k in row if k not in LIMIT_BOUNDS and not k.startswith("_"))
        if unknown:
            raise LimitsError(
                f"{source}: limit row {name!r} has unknown key(s) {', '.join(unknown)}; "
                f"known: {', '.join(LIMIT_BOUNDS)} (prefix a comment key with '_')"
            )
        bounds: dict[str, float] = {}
        for bound in LIMIT_BOUNDS:
            if bound not in row:
                continue
            number = _finite(row[bound])
            if number is None:
                raise LimitsError(
                    f"{source}: limit row {name!r}: {bound!r} must be a finite number, "
                    f"got {row[bound]!r}"
                )
            bounds[bound] = number
        if not bounds:
            raise LimitsError(f"{source}: limit row {name!r} has neither 'min' nor 'max'")
        if "min" in bounds and "max" in bounds and bounds["min"] > bounds["max"]:
            raise LimitsError(
                f"{source}: limit row {name!r}: min {bounds['min']:g} exceeds max {bounds['max']:g}"
            )
        rows[name] = bounds
    return rows


def _terminal_rows(section: object, source: str) -> dict[str, dict[str, float]]:
    """``{model: {vgs, vgd, vds}}``: one positive finite limit per terminal."""
    models: dict[str, dict[str, float]] = {}
    for model, row in section.items():
        if not isinstance(row, dict):
            raise LimitsError(
                f"{source}: {TERMINAL_SECTION}[{model!r}] must be an object of terminal limits, "
                f"got {type(row).__name__}"
            )
        unknown = sorted(k for k in row if k not in stressmeas.TERMINALS and not k.startswith("_"))
        if unknown:
            raise LimitsError(
                f"{source}: {TERMINAL_SECTION}[{model!r}] has unknown key(s) {', '.join(unknown)}; "
                f"known: {', '.join(stressmeas.TERMINALS)}"
            )
        limits: dict[str, float] = {}
        for terminal in stressmeas.TERMINALS:
            number = _finite(row.get(terminal))
            if number is None or number <= 0:
                raise LimitsError(
                    f"{source}: {TERMINAL_SECTION}[{model!r}].{terminal} must be a positive "
                    f"finite number, got {row.get(terminal)!r}"
                )
            limits[terminal] = number
        models[model] = limits
    return models


def load_limits(path: str | Path | None = None) -> dict:
    """Read and validate ``sim/limits.json``.

    ``_``-prefixed keys are commentary. Every other top-level key names a
    limit section: ``{check: {min?, max?}}`` rows, except
    ``terminal_model_validity_v``, which is ``{model: {vgs, vgd, vds}}``. A
    file that declares the same key twice is rejected like every other
    harness input (``strict_json``).
    """
    path = Path(path or LIMITS_FILE)
    try:
        text = path.read_text()
    except OSError as exc:
        raise LimitsError(f"{path} cannot be read: {exc}") from exc
    try:
        raw = json.loads(
            text,
            parse_constant=functools.partial(reject_constant, error_type=LimitsError),
            object_pairs_hook=no_duplicate_keys,
        )
    except LimitsError:
        raise
    except ValueError as exc:
        raise LimitsError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise LimitsError(f"{path} must contain a JSON object")
    limits: dict = {}
    for key, section in raw.items():
        if key.startswith("_"):
            continue
        if not isinstance(section, dict):
            raise LimitsError(f"{path}: {key!r} must be an object, got {type(section).__name__}")
        limits[key] = (
            _terminal_rows(section, str(path)) if key == TERMINAL_SECTION
            else _check_rows(section, str(path))
        )
    return limits


def terminal_rows(model: str, tag: str, limits: dict) -> dict[str, dict[str, float]]:
    """Limit rows ``{tag}_<terminal>_max_v`` for one probe device, from the
    model-validity limits configured for ``model``. A model without
    configured limits is an error: a device nothing bounds cannot pass."""
    table = limits.get(TERMINAL_SECTION, {})
    if model not in table:
        raise LimitsError(
            f"no {TERMINAL_SECTION} limits configured for {model!r}; add them to sim/limits.json"
        )
    return {
        f"{tag}_{terminal}_max_v": {"max": table[model][terminal]}
        for terminal in stressmeas.TERMINALS
    }


def grade(
    measurements: dict[str, float | None], limits: dict[str, dict[str, float]]
) -> dict[str, dict]:
    """One verdict row per limit row: ``{value, min, max, pass, reason}``.

    Bounds are inclusive (the limit itself passes). A missing or non-finite
    measurement is ``no value`` and fails: a check nothing measured never
    passes. Measurements without a limit row are not graded here; callers
    report them separately.
    """
    checks: dict[str, dict] = {}
    for name, bounds in limits.items():
        value = measurements.get(name)
        row = {"value": value, "min": bounds.get("min"), "max": bounds.get("max"),
               "pass": False, "reason": None}
        measurable = isinstance(value, (int, float)) and not isinstance(value, bool)
        if not measurable or not math.isfinite(value):
            row["reason"] = "no value measured"
        elif "min" in bounds and value < bounds["min"]:
            row["reason"] = f"below min {bounds['min']:g}"
        elif "max" in bounds and value > bounds["max"]:
            row["reason"] = f"above max {bounds['max']:g}"
        else:
            row["pass"] = True
        checks[name] = row
    return checks


def smoke_params() -> dict[str, float]:
    """Bench parameters of the smoke deck, its single source of truth: the
    harness emits them as ``.param`` lines ahead of the fragment, and the
    grader reads the same numbers for the ideal answer and the windows.
    Ported from gf180-buck's P-T tier; bench assumptions, not spec rows."""
    return {
        "vdd_1v8": VDD_CORE_V,
        "f_sw": 2.0e6,
        "duty": 0.545,
        "i_load": 0.25,
        "ron_hs": 10e-3,
        "ron_ls": 10e-3,
        "t_dead": 3e-9,
        "t_edge": 1e-9,
        "t_ramp": 100e-6,
        "t_stop": 200e-6,
        "r_wire": 0.1,
        "l_wire": 2e-9,
        "wires": 2,
        "c_die": 1e-6,
        "esr_die": 0.02,
        "l_ind": 3.3e-6,
        "dcr": 0.1,
        "c_out": 6e-6,
        "esr": 5e-3,
        "esl": 0.5e-9,
        "v_probe_max": 5.0,
        "w_probe": 50.0,
        "l_probe": 0.7,
        "r_probe": 1.0e3,
    }


#: Length of the transient tail the deck saves (``.tran`` tstart): at least
#: three settle windows of ``buckmeas.WINDOW_CYCLES`` cycles.
SAVE_TAIL_S = 50e-6


def smoke_analyses(params: dict[str, float]) -> tuple[str, ...]:
    """Control-block commands of the smoke run: the transient (max step
    T/200, the tail from ``t_stop - SAVE_TAIL_S`` saved) and the wrdata of
    every vector ``WAVE_VECTORS`` names."""
    f_sw = params["f_sw"]
    step = 1.0 / (200.0 * f_sw)
    t_stop = params["t_stop"]
    return (
        f"tran {step:g} {t_stop:g} {t_stop - SAVE_TAIL_S:g} {step:g}",
        "let iin = -i(Vsrc)",
        "set wr_singlescale",
        f"wrdata {WAVE_FILENAME} " + " ".join(vector for _, vector in WAVE_VECTORS),
    )


def smoke_testbench() -> Testbench:
    """The smoke bench as a hand-built :class:`Testbench`: the committed
    fragment ``sim/common/smoke_ideal_buck.spice`` with ``smoke_params()``
    and the control block from :func:`smoke_analyses`. No scalar
    ``measure``: every number comes from the waveform in Python."""
    params = smoke_params()
    return Testbench(
        directory=COMMON_DIR,
        name="smoke-ideal-buck",
        netlist=SMOKE_NETLIST,
        description="Ideal-switch buck plus a 5 V sky130_fd_pr half-bridge probe",
        claim=("Harness bring-up only: the pinned sky130 models load at each corner "
               "section, the deck composes, ngspice runs, and the waveform measurement "
               "pipeline grades its own known answer. Not a spec claim and not a "
               "power-stage device choice."),
        netlist_provenance="schematic (behavioural smoke bench: ideal switches and a device probe, "
                           "not the design netlist)",
        nominal_supply_v=NOMINAL_VIN_V,
        supply_tolerance=0.0,
        temperatures_c=TEMPERATURES_C,
        corners=PROCESS_CORNERS,
        analyses=smoke_analyses(params),
        measure={},
        params=params,
        checks={},
        options=(),
    )


def _result(
    point: PvtPoint,
    measurements: dict[str, float | None],
    limits: dict[str, dict[str, float]],
    detail: dict,
    *,
    status: str,
    reason: str | None,
) -> dict:
    checks = grade(measurements, limits)
    return {
        "point": point.as_dict(),
        "status": status,
        "reason": reason,
        "measurements": measurements,
        "ungraded": sorted(set(measurements) - set(limits)),
        "checks": checks,
        "detail": detail,
        "pass": status == "ok" and bool(checks) and all(c["pass"] for c in checks.values()),
    }


def graded_point_results(results: list[dict], raw: list[PointResult]) -> list[PointResult]:
    """Pair graded rows, in order, with the last raw run for each matching corner."""
    by_id = {run.point.corner_id: run for run in raw}
    graded = []
    for row in results:
        run = by_id.get(row["point"]["corner_id"])
        if run is not None:
            graded.append(replace(
                run, status=row["status"], measurements=dict(row["measurements"]),
                message=row["reason"] or "", missing=[],
            ))
    return graded


def smoke_limits(limits: dict) -> dict[str, dict[str, float]]:
    """Everything one smoke point is graded against: the bench's own limit
    rows plus the terminal rows of both probe devices."""
    rows = dict(limits.get(SMOKE_LIMITS_SECTION, {}))
    if not rows:
        raise LimitsError(
            f"sim/limits.json has no {SMOKE_LIMITS_SECTION!r} limits to grade the smoke against"
        )
    for tag, model in PROBE_MODELS.items():
        rows.update(terminal_rows(model, tag, limits))
    return rows


def probe_ron(r_probe: float, r_par: float) -> float | None:
    """De-embed the divider shunt: the conducting probe device sits in
    parallel with one ``r_probe`` leg, so ``r_par = Ron || r_probe`` and
    ``Ron = r_par * r_probe / (r_probe - r_par)``. A device whose Ron reaches
    the divider leg itself (``r_par`` at or above ``r_probe / 2``) is not
    resolved by the divider: the node rests at half the rail whether or not
    the device conducts, as with a disconnected probe, and the inversion
    would turn rounding noise into an astronomical value. Such a reading, or a
    non-positive one, leaves no on-resistance to report."""
    if not (0 < r_par < r_probe / 2):
        return None
    return r_par * r_probe / (r_probe - r_par)


def measure_point(
    data: dict[str, list[float]],
    params: dict[str, float],
    point: PvtPoint,
    limits: dict[str, dict[str, float]],
) -> dict:
    """Grade one smoke point from its waveform columns (``WAVE_NAMES``).

    Every window-dependent measure is taken on the settled window
    (:func:`buckmeas.settle`); the terminal peaks cover the whole saved
    waveform, with no transient credit. A run that did not settle yields no
    value at all, so it fails every check rather than passing by accident.
    """
    buckmeas.validate_columns(data, WAVE_NAMES)
    t = data["t"]
    vout, il, vsw = data["v(out)"], data["i(l)"], data["v(sw)"]
    vsrc, iin = data["v(vin)"], data["i(in)"]
    f_sw, duty, i_load = params["f_sw"], params["duty"], params["i_load"]
    vin = point.vdd
    m: dict[str, float | None] = {}
    detail: dict = {}

    st = buckmeas.settle(t, vout, il, f_sw)
    detail["settle"] = st
    if not st["settled"]:
        return _result(point, m, limits, detail, status="not_settled", reason=st["reason"])
    t0, t1 = st["measure_window_s"]

    ideal = buckmeas.ideal_vout(
        vin, duty, i_load, dcr=params["dcr"], r_wire=params["r_wire"], wires=int(params["wires"]),
        ron_hs=params["ron_hs"], ron_ls=params["ron_ls"],
    )
    m["vout_mean_v"] = buckmeas.window_mean(t, vout, t0, t1)
    m["vout_ideal_v"] = ideal
    m["vout_rel_err"] = abs(m["vout_mean_v"] - ideal) / ideal
    m["pout_w"] = i_load * m["vout_mean_v"]
    m["pin_w"] = buckmeas.average_power(t, vsrc, iin, t0, t1)
    m["efficiency"] = buckmeas.efficiency(m["pout_w"], m["pin_w"])

    fsw = buckmeas.switching_frequency(t, vsw, vin, t0, t1)
    detail["fsw"] = fsw
    m["fsw_hz"] = fsw["hz"]
    m["fsw_rel_err"] = abs(fsw["hz"] / f_sw - 1.0) if fsw["hz"] else None

    ripple = buckmeas.periodic_ripple(t, vout, f_sw, t1)
    detail["ripple"] = ripple
    m["ripple_pp_v"] = ripple["pp_v"]

    logic = 0.5 * params["vdd_1v8"]
    dt = stressmeas.dead_time(t, data["v(gh)"], data["v(gl)"], logic, logic, t0, t1)
    detail["dead_time"] = dt
    m["dead_time_min_s"] = dt["min_s"]
    m["dead_time_max_s"] = dt["max_s"]
    m["gate_overlap_s"] = dt["overlap_s"]

    zero = [0.0] * len(t)
    hs_on = stressmeas.gate_drive(data["v(gh2)"], data["v(pv)"], "pmos")
    ls_on = stressmeas.gate_drive(data["v(gl2)"], zero, "nmos")
    probe_dt = stressmeas.dead_time(
        t, hs_on, ls_on, PROBE_THRESHOLDS_V["hs"], PROBE_THRESHOLDS_V["ls"], t0, t1
    )
    detail["probe_dead_time"] = probe_dt
    m["probe_dead_time_min_s"] = probe_dt["min_s"]
    m["probe_overlap_s"] = probe_dt["overlap_s"]

    pv, sw2 = data["v(pv)"], data["v(sw2)"]
    peaks = {
        "hs": stressmeas.terminal_peaks(t, pv, sw2, data["v(gh2)"]),
        "ls": stressmeas.terminal_peaks(t, zero, sw2, data["v(gl2)"]),
    }
    detail["terminal_peaks"] = peaks
    for tag, by_terminal in peaks.items():
        for terminal, peak in by_terminal.items():
            m[f"{tag}_{terminal}_max_v"] = peak["abs_v"]

    _, (pv_w, sw2_w, hs_on_w, ls_on_w) = buckmeas.window(t, [pv, sw2, hs_on, ls_on], t0, t1)
    rail = sum(pv_w) / len(pv_w)
    r_probe = params["r_probe"]
    hs_level = stressmeas.on_level(sw2_w, [v > PROBE_THRESHOLDS_V["hs"] for v in hs_on_w])
    ls_level = stressmeas.on_level(sw2_w, [v > PROBE_THRESHOLDS_V["ls"] for v in ls_on_w])
    # The deck loads the probe node with both divider legs at all times, so
    # the conducting device is shunted by one r_probe leg. HS on: the node is
    # rail * r / (r + Rpar); LS on: rail * Rpar / (Rpar + r); Rpar = Ron || r.
    m["ron_hs_probe_ohm"] = (
        probe_ron(r_probe, r_probe * (rail - hs_level) / hs_level)
        if hs_level is not None and hs_level > 0 else None
    )
    m["ron_ls_probe_ohm"] = (
        probe_ron(r_probe, r_probe * ls_level / (rail - ls_level))
        if ls_level is not None and 0 < ls_level < rail else None
    )
    return _result(point, m, limits, detail, status="ok", reason=None)


def corner_spread(results: list[dict], name: str) -> list[dict]:
    """Per (temperature, VIN) group with two or more process corners: the
    min, max and relative spread of measurement ``name``. A spread of zero
    means the corner sections did not change the models."""
    groups: dict[tuple[float, float], dict[str, float]] = {}
    for res in results:
        value = res["measurements"].get(name)
        if value is None:
            continue
        key = (res["point"]["temp_c"], res["point"]["vdd"])
        groups.setdefault(key, {})[res["point"]["corner"]] = value
    out = []
    for (temp_c, vin), by_corner in sorted(groups.items()):
        values = list(by_corner.values())
        if len(values) < 2:
            continue
        mean = sum(values) / len(values)
        out.append({
            "temp_c": temp_c, "vin_v": vin, "corners": sorted(by_corner),
            "min": min(values), "max": max(values),
            "spread_rel": (max(values) - min(values)) / abs(mean) if mean else None,
            "by_corner": dict(sorted(by_corner.items())),
        })
    return out


def corner_gaps(results: list[dict], name: str) -> list[dict]:
    """Per (temperature, VIN) group of two or more process corners in the
    grid: the corners whose point has no usable measurement ``name``. Such a
    group is comparable by construction, so a missing value is missing data,
    not a single-corner selection, and nothing may call the corners compared
    without it."""
    groups: dict[tuple[float, float], dict[str, bool]] = {}
    for res in results:
        point = res["point"]
        value = res["measurements"].get(name)
        has = _finite(value) is not None
        groups.setdefault((point["temp_c"], point["vdd"]), {})[point["corner"]] = has
    return [
        {
            "temp_c": temp_c,
            "vin_v": vin,
            "unmeasured": sorted(c for c, has in by.items() if not has),
        }
        for (temp_c, vin), by in sorted(groups.items())
        if len(by) >= 2 and not all(by.values())
    ]


def resolve_environment(allow_toolchain_drift: bool = False) -> tuple[Pdk, str, dict]:
    """Resolve the pinned PDK, ngspice and the toolchain pins for the smoke.

    Raises :class:`SmokeSkip` when the PDK or ngspice is not installed (the
    explicit skip reason), :class:`SmokeRefused` (``exit_code`` 1 for a
    malformed PDK configuration or pins, 3 for drift) otherwise. Nothing is simulated here.
    """
    try:
        pdk = find_pdk(SIM_DIR)
    except PdkNotFound as exc:
        raise SmokeSkip(
            "the pinned sky130 PDK was not found (see sim/pdk.json for the "
            f"resolution order):\n{exc}"
        ) from exc
    except PdkConfigError as exc:
        raise SmokeRefused(
            f"error: invalid PDK configuration: {exc}\nFix sim/pdk.json; nothing was simulated.",
            exit_code=1,
        ) from exc
    try:
        ngspice = ngspice_version()
    except NgspiceMissing as exc:
        raise SmokeSkip(f"ngspice is not on PATH:\n{exc}") from exc
    try:
        pins = toolchain_mod.load_pins(SIM_DIR)
    except toolchain_mod.PinsError as exc:
        raise SmokeRefused(
            f"error: invalid toolchain pins: {exc}\nFix sim/toolchain.json; nothing was simulated.",
            exit_code=1,
        ) from exc
    drifts = toolchain_mod.check(pdk.version, ngspice, sys.version.split()[0], pins)
    if drifts and not allow_toolchain_drift:
        raise SmokeRefused(toolchain_mod.format_drifts(drifts), exit_code=3)
    return pdk, ngspice, toolchain_mod.summary(drifts, pins, allowed=allow_toolchain_drift)


def _allocate_workspace(parent: Path | str) -> Path:
    parent = absolute_path(parent)
    parent.mkdir(parents=True, exist_ok=True)
    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return Path(tempfile.mkdtemp(prefix=f"smoke-{stamp}-", dir=parent))


def _format_point(res: dict) -> str:
    p = res["point"]
    head = f"{p['corner']:2s} {p['temp_c']:g}C {p['vdd']:g}V".ljust(20)
    if res["status"] != "ok":
        return f"{head} FAIL  {res['status']}: {res['reason']}"
    m = res["measurements"]

    def pct(name: str) -> str:
        value = m.get(name)
        return "n/a" if value is None else f"{100 * value:.3f} %"

    def num(name: str, scale: float = 1.0, unit: str = "") -> str:
        value = m.get(name)
        return "n/a" if value is None else f"{value * scale:.4g}{unit}"

    line = (
        f"{head} {'PASS' if res['pass'] else 'FAIL'}"
        f"  vout={num('vout_mean_v', 1, 'V')}"
        f" (ideal {num('vout_ideal_v', 1, 'V')}, err {pct('vout_rel_err')})"
        f"  eta={pct('efficiency')}"
        f"  fsw={num('fsw_hz', 1e-6, 'MHz')}  ripple={num('ripple_pp_v', 1e3, 'mVpp')}"
        f"  td={num('dead_time_min_s', 1e9, '')}..{num('dead_time_max_s', 1e9, 'ns')}"
        f"  overlap={num('gate_overlap_s', 1e9, 'ns')}"
        f"  ron(hs/ls)={num('ron_hs_probe_ohm', 1, '/')}{num('ron_ls_probe_ohm', 1, 'ohm')}"
    )
    for name, check in res["checks"].items():
        if not check["pass"]:
            value = check["value"]
            shown = "no value" if value is None else f"{value:g}"
            line += f"\n{' ' * 20}  FAIL {name} = {shown} ({check['reason']})"
    return line


def run_smoke(
    *,
    quick: bool = True,
    corners: tuple[str, ...] | list[str] = PROCESS_CORNERS,
    workdir: str | Path | None = None,
    allow_toolchain_drift: bool = False,
    require_pdk: bool = False,
    out=None,
) -> int:
    """Run the ideal-switch smoke bench and grade every point.

    Exit 0: every point passed, or the run skipped because the PDK or
    ngspice is not installed (the skip reason is printed; ``require_pdk``
    turns that skip into exit 1). Exit 1: a point failed, or the bench
    refused to run; 2: a bad corner selection; 3: toolchain drift. Nothing
    is written to the evidence tree; the scratch workspace is kept for
    diagnosis and its location printed.
    """
    out = out if out is not None else sys.stdout
    try:
        resolved, points, subset = smoke_selection(corners, quick)
    except (KeyError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    try:
        pdk, ngspice, toolchain = resolve_environment(allow_toolchain_drift)
    except SmokeSkip as exc:
        verdict = "FAIL" if require_pdk else "SKIP"
        print(f"{verdict}: simulation stage -- {exc}", file=out)
        if not require_pdk:
            print("The unit tests and the measurement helpers need no PDK or ngspice.", file=out)
        return 1 if require_pdk else 0
    except SmokeRefused as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code

    sections = [corner.name for corner in resolved]
    missing = missing_corner_sections(pdk.model_lib.read_text(), sections)
    if missing:
        print(f"error: {pdk.model_lib} declares no .lib section(s) {', '.join(missing)}; "
              "the corner wiring does not match the installed library. Nothing was simulated.",
              file=sys.stderr)
        return 1

    try:
        limits = smoke_limits(load_limits())
        tb = smoke_testbench()
    except (LimitsError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    try:
        validate_netlist(tb)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    collisions = reserved_param_collisions(tb.params)
    if collisions:
        print(f"error: smoke params collide with harness-owned names {collisions}", file=sys.stderr)
        return 1
    try:
        lc_fixture(pdk)
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    workspace = _allocate_workspace(workdir or SIM_DIR / "_smoke")
    print(f"PDK: {pdk.variant} ({pdk.version}) via {pdk.source}; models {pdk.model_lib}", file=out)
    pins = "conform" if toolchain["conforms"] else "DRIFTED (allowed)"
    print(f"ngspice: {ngspice}; toolchain pins {pins}", file=out)
    print(f"grid: {len(points)} point(s) of {', '.join(sections)} x "
          f"{', '.join(f'{t:g}' for t in TEMPERATURES_C)}C x "
          f"{', '.join(f'{v:g}' for v in VIN_POINTS_V)}V"
          f"{' (quick subset)' if subset is not None else ''}", file=out)
    print(f"limits: {LIMITS_FILE} (provisional; see its _comment)", file=out)
    print(f"scratch workspace: {workspace}", file=out)

    results: list[dict] = []
    for point in points:
        point_dir = workspace / point.corner_id
        point_dir.mkdir(parents=True, exist_ok=True)
        if SPICEINIT_FILE.is_file():
            shutil.copyfile(SPICEINIT_FILE, point_dir / ".spiceinit")
        run = run_point(tb, pdk, point, point_dir, num_threads=1, extra_subckts=lc_fixture)
        if run.status != "ok":
            res = _result(
                point, {}, limits, {"run": run.message}, status=run.status, reason=run.message
            )
        else:
            try:
                data = buckmeas.read_wrdata(point_dir / WAVE_FILENAME, WAVE_NAMES)
                res = measure_point(data, tb.params, point, limits)
            except ValueError as exc:
                res = _result(point, {}, limits, {}, status="error", reason=str(exc))
        results.append(res)
        print(_format_point(res), file=out)

    passed = sum(1 for r in results if r["pass"])
    groups: list[dict] = []
    gaps: list[str] = []
    for name in ("ron_hs_probe_ohm", "ron_ls_probe_ohm"):
        for g in corner_gaps(results, name):
            gaps.append(
                f"{name} at {g['temp_c']:g}C {g['vin_v']:g}V has no value for "
                f"{', '.join(g['unmeasured'])}"
            )
        found = corner_spread(results, name)
        if not found:
            continue
        print(f"corner switching ({name}, same temperature and VIN):", file=out)
        for g in found:
            spread = "n/a" if g["spread_rel"] is None else f"{100 * g['spread_rel']:.3f} %"
            print(f"  {g['temp_c']:g}C {g['vin_v']:g}V  {g['min']:.4g} .. {g['max']:.4g} ohm "
                  f"over {', '.join(g['corners'])} ({spread})", file=out)
        groups += found
    flat = [
        g for g in groups if g["spread_rel"] is not None and g["spread_rel"] < MIN_CORNER_SPREAD
    ]
    corner_blind = bool(groups) and len(flat) == len(groups)
    if corner_blind:
        print("FAIL: the probe on-resistance is identical across process corners -- the corner "
              "sections are not taking effect", file=sys.stderr)
    if gaps:
        print("FAIL: the corner comparison is missing data -- " + "; ".join(gaps), file=sys.stderr)
    if not groups and not gaps:
        print("corner switching: no two process corners share a temperature and VIN in this grid; "
              "not checked (run --full, or --corners tt,ss)", file=out)
    ok = passed == len(results) and not corner_blind and not gaps
    print(f"{passed}/{len(results)} points passed; decks, logs and waveforms in {workspace}",
          file=out)
    print("PASS: smoke bench graded end to end" if ok else "FAIL: smoke bench", file=out)
    return 0 if ok else 1
