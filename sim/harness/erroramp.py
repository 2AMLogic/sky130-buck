"""Error-amplifier characterization and offset mismatch: the design/ error
amplifier on the pinned combined library, measured at the DR-0001 tap.

BLOCK-SPECIFIC EXTENSION of the generic core (README.md, "Extension
points"), beside the smoke in :mod:`harness.buck` and the power stage in
:mod:`harness.powerstage`:

    design_devices / design_include
                              the committed schematic netlist as the DUT:
                              devices, roles and geometry read from it, and
                              the include line injected ahead of the fragment
    load_bench                  the experiment's manifest (sim/error_amp/)
    sat_margin / ac_metrics     the saturation criterion and the AC figures
    input_range / output_range  the ranges found in the DC sweeps
    measure_point               one graded PVT point
    compare_allocations         the signed comparison with DR-0001 5.1 / 5.2
    run_erroramp                the run: fleet (``klt sim`` decks) or local,
                              the append-only characterization record
    run_offset_mc               the local-mismatch run and its same-seed
                              control, and the append-only record

What the bench measures, and against what:

- Input-referred offset at 0.6 V common mode, supply current, DC gain,
  unity-gain bandwidth, phase margin, output swing and input common-mode
  range at every point of ``tt``/``ss``/``ff``/``sf``/``fs`` x -40/27/125 C
  x 1.71/1.80/1.89 V (the spec ``DEV`` row's VDDC range).
- Graded against two DR-0001 allocations only: the input range must include
  the 0.6 V tap (section 5.1) and the amplifier's supply current must fit
  the 12 uA that section 5.2 gives the error amplifier *and* its
  compensation buffer. Gain, bandwidth, phase margin and swing have no
  DR-0001 bound and are reported, not graded.
- The offset allocation (3 sigma <= 1.8 mV) is graded in the mismatch run:
  N >= 300 draws of the pinned library's ``tt_mm`` section at 27 C and
  1.80 V with 0.6 V common mode, each a deck with its own ``.option
  rndseed``, and the same seeds repeated with mismatch off (the plain ``tt``
  section), which must show no spread.
"""

from __future__ import annotations

import datetime as _dt
import functools
import hashlib
import json
import math
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

from . import buck, buckmeas
from . import toolchain as toolchain_mod
from .corners import CORNERS, Corner, PvtPoint, check_unique_artifact_ids, register_corner, resolve_corners
from .pdk import Pdk
from .powerstage import NGSPICE_INIT, _batch_deck, _spiceinit_lines, batch_toolchain
from .report import (
    RECORDS_DIR,
    build_record,
    finalize_bundle,
    git_provenance,
    mark_incomplete,
    render_markdown,
    reserve_record_id,
)
from .runner import PointResult, compose_deck, parse_measurements, run_point
from .testbench import Testbench, freeze, load, validate_netlist

SIM_DIR = Path(__file__).resolve().parent.parent
EXPERIMENT = "error_amp"
MC_EXPERIMENT = "error_amp_offset"
TB_DIR = SIM_DIR / EXPERIMENT / "testbench"
MC_TB_DIR = SIM_DIR / MC_EXPERIMENT / "testbench"
DESIGN_NETLIST = SIM_DIR.parent / "design" / "error_amp" / "error_amp.spice"
DESIGN_SUBCKT = "error_amp"

#: Per-point files the deck writes, in the order the harness names them.
AC_FILENAME, SWING_FILENAME, ICMR_FILENAME = "ac.txt", "swing.txt", "icmr.txt"
OUTPUTS: tuple[str, ...] = (AC_FILENAME, SWING_FILENAME, ICMR_FILENAME)
#: Column names of each ``wrdata`` table (the scale first), as the deck writes
#: them (``tb.json`` analyses).
AC_NAMES: tuple[str, ...] = ("f", "re", "im")
SWING_NAMES: tuple[str, ...] = ("vshift", "vout", "vd2", "n_vds", "n_vgs", "n_vth", "p_vds", "p_vgs", "p_vth")
ICMR_NAMES: tuple[str, ...] = ("vcm", "out1", "out2", "tail1", "d21", "itail")
#: The DUT's devices: instance -> (library model, role, tag in the sweep tables).
#: The bench's ``.save`` card and the sweep ``let`` lines name these, so the
#: netlist is refused if it does not carry exactly this set.
DEVICES: dict[str, tuple[str, str]] = {
    "XM1": ("pfet_01v8", "input"), "XM2": ("pfet_01v8", "input"),
    "XM3": ("nfet_01v8", "mirror"), "XM4": ("nfet_01v8", "mirror"),
    "XM5": ("pfet_01v8", "tail"), "XM6": ("nfet_01v8", "output"), "XP7": ("pfet_01v8", "output"),
    "XPB1": ("pfet_01v8", "bias"),
}
#: Which devices the two saturation criteria look at (the ``<tag>_vds`` ...
#: columns of the sweep tables).
INPUT_STAGE: tuple[str, ...] = ("p1", "p2", "n3", "n4", "t")
OUTPUT_STAGE: tuple[str, ...] = ("n", "p")
INPUT_TAGS = {"XM1": "p1", "XM2": "p2", "XM3": "n3", "XM4": "n4", "XM5": "t"}
OUTPUT_TAGS = {"XM6": "n", "XP7": "p"}

#: Spec ``DEV``: the controller's 1.8 V core rail, +/- 5 %.
VDDC_NOMINAL_V = 1.8
VDDC_POINTS_V: tuple[float, ...] = (1.71, 1.80, 1.89)
TEMPERATURES_C: tuple[float, ...] = buck.TEMPERATURES_C
PROCESS_CORNERS: tuple[str, ...] = buck.PROCESS_CORNERS
#: DR-0001 section 5.1: the feedback tap and the error-amplifier offset allocation.
TAP_V = 0.6
OFFSET_3S_ALLOC_MV = 1.8
#: DR-0001 section 5.2 (target tier): error amplifier *and* compensation buffer.
IQ_ALLOC_UA = 12.0
#: DR-0001 section 5.2: the temperatures the current allocation is graded at;
#: -40 C is report-only.
IQ_GRADED_TEMPS_C: tuple[float, ...] = (27.0, 125.0)
#: DR-0001 section 6: the loop crossover band's upper edge, where the gain and
#: phase are reported for the compensation study (issue #26).
LOOP_BAND_TOP_HZ = 200e3
#: The input-range criterion: the sky130-opamp ICMR bench's (its DR-003): the
#: contiguous common-mode range over which the local DC CMRR is at least this,
#: the output held at mid-rail. 30 and 50 dB are reported as a band.
CMRR_MIN_DB = 40.0
CMRR_BAND_DB = (30.0, 50.0)
#: The swing criterion: the sky130-opamp unity-buffer bench's (its DR-003): the
#: contiguous span over which the local tracking slope dVout/dVin stays within
#: [1 - tol, 1 + tol].
SLOPE_TOL = 0.2
#: The input range also requires the tail current source to deliver at least
#: this fraction of its saturated current (its maximum over the sweep): a
#: common-mode-to-offset criterion alone does not see that source collapse
#: when the input pair sits in weak inversion.
TAIL_CURRENT_MIN_FRAC = 0.90
#: The sweeps the testbench commands (``tb.json``): ``(start, step, rows)`` of
#: the two DC sweeps, and the AC span and density.
SWING_SWEEP: tuple[float, float, int] = (-0.6, 0.01, 191)
ICMR_SWEEP: tuple[float, float, int] = (0.2, 0.005, 221)
AC_F_START_HZ, AC_F_STOP_HZ, AC_POINTS_PER_DECADE = 1.0, 100e6, 50
#: The mismatch cohort must actually vary: at least this fraction of the
#: enabled draws reads a distinct offset.
MC_MIN_DISTINCT_FRAC = 0.9
#: A regulating output reaches the commanded level within this.
REG_ERR_V = 0.010
#: What counts as "no spread" in the same-seed mismatch-off control.
CONTROL_SPREAD_MAX_V = 1e-12
#: The offset mismatch cell of spec 0.5 as this issue scopes it: ``tt_mm``,
#: 27 C, 1.80 V, 0.6 V common mode, N >= 300 draws from seed 1.
MC_CORNER = "tt_mm"
MC_TEMP_C, MC_VDD_V = 27.0, 1.80
MC_N = 400
MC_SEED0 = 1
#: The bench's own quick subset: one point per axis extreme.
QUICK_SUBSET: tuple[tuple[str, float, float], ...] = (
    ("tt", 27.0, 1.80), ("ss", -40.0, 1.71), ("ff", 125.0, 1.89),
)
#: What the record says where the generic core's nominal +/-10 % supply check
#: sees a subset: the ``DEV`` row gives VDDC as 1.8 V +/- 5 %.
MATRIX_JUSTIFICATION = (
    "the spec DEV row gives the controller's core rail as 1.8 V +/- 5 % (1.71-1.89 V), the grid this run "
    "covers completely; the generic core also expects the nominal supply +/- 10 % (1.62 V and 1.98 V), "
    "points the DEV row does not define"
)
GRADED: tuple[str, ...] = ("icmr_includes_tap", "isupply_graded_ua")
REPORTED: tuple[str, ...] = (
    "vos_mv", "idd_ua", "ibias_ua", "a0_db", "fp1_hz", "gbw_hz", "pm_deg", "gain_at_200k_db",
    "phase_at_200k_deg", "swing_lo_v", "swing_hi_v", "swing_sat_lo_v", "swing_sat_hi_v",
    "swing_reg_lo_v", "swing_reg_hi_v", "icmr_lo_v", "icmr_hi_v", "icmr_lo_30db_v", "icmr_hi_30db_v",
    "icmr_lo_50db_v", "icmr_hi_50db_v", "icmr_cmrr_lo_v", "icmr_cmrr_hi_v", "cmrr_at_tap_db",
    "input_sat_margin_v", "tail_vsd_at_tap_v", "tail_frac_at_tap", "itail_max_a",
)
#: The input-stage devices' operating-point quantities read at the nominal
#: point (``measure`` entries ``<tag>_vds_v`` ... of ``tb.json``).
OP_TAGS: tuple[str, ...] = ("p1", "p2", "t", "n4")


if MC_CORNER not in CORNERS:
    #: The pinned library's typical section with per-instance mismatch on
    #: (``mc_mm_switch = 1``); spec 0.5's local-mismatch section for ``tt``.
    register_corner(MC_CORNER, (MC_CORNER,), "typical N/P device with per-instance local mismatch (mc_mm_switch = 1)")


class BenchError(ValueError):
    """The committed bench or design netlist cannot be used as written."""


# ---------------------------------------------------------------- design ---

_CARD_RE = re.compile(r"^(?P<name>\S+)\s+(?P<nodes>(?:\S+\s+)*\S+)\s+(?P<model>sky130_fd_pr__\S+?)(?=\s|$)(?P<params>.*)$")
_FORBIDDEN_PARAMS = ("ad", "as", "pd", "ps", "nrd", "nrs", "sa", "sb", "sd", "mult")
_MOS_MODELS = ("sky130_fd_pr__nfet_01v8", "sky130_fd_pr__pfet_01v8")
RZ_MODEL, CC_MODEL = "sky130_fd_pr__res_high_po_1p41", "sky130_fd_pr__cap_mim_m3_1"
#: The res_high_po_1p41 sheet's resistance as the PDK symbol states it (ohm).
POLY_R_OHM_PER_UM = 324.4 / 1.41
POLY_R_OFFSET_OHM = 255.8
#: res_high_po_1p41 sheet resistance (kohm per square) and MIM cap_mim_m3_1
#: area density (fF per square micron), as the library's symbols document them.
POLY_SHEET_KOHM_PER_SQ = 1.41
MIM_FF_PER_UM2 = 2.0


def _instance_params(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for token in text.split():
        key, sep, value = token.partition("=")
        if not sep:
            raise BenchError(f"device parameter {token!r} is not name=value")
        out[key.lower()] = value
    return out


def design_devices(text: str | None = None) -> dict[str, dict]:
    """The committed error amplifier's devices, by instance.

    Reads the design netlist (``text``, or the committed file): the
    ``.subckt`` ports, every MOSFET card (model, nodes, ``L_um``, ``W_um``,
    ``nf``, ``m``) and the two compensation parts (``XRz`` poly length, ``XCc``
    MIM size). Refuses a netlist whose port list, device set or models differ
    from what the bench names (:data:`DEVICES`), and a MOSFET card that
    carries ``ad``/``as``/``pd``/``ps``/``nrd``/``nrs``: the pinned combined
    library's defaults apply, as in the sibling and the half bridge.
    """
    text = DESIGN_NETLIST.read_text() if text is None else text
    devices: dict[str, dict] = {}
    ports: list[str] = []
    comp: dict[str, dict] = {}
    in_subckt = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("*"):
            continue
        if line.lower().startswith(".subckt"):
            parts = line.split()
            if parts[1].lower() != DESIGN_SUBCKT:
                raise BenchError(f"design netlist defines subcircuit {parts[1]!r}, expected {DESIGN_SUBCKT!r}")
            ports = parts[2:]
            in_subckt = True
            continue
        if line.startswith("."):
            continue
        if not in_subckt:
            continue
        match = _CARD_RE.match(line)
        if not match:
            raise BenchError(f"cannot read device card {line!r}")
        params = _instance_params(match.group("params"))
        name, model = match.group("name").upper(), match.group("model").lower()
        nodes = match.group("nodes").split()
        if name in DEVICES:
            family, role = DEVICES[name]
            if model != f"sky130_fd_pr__{family}":
                raise BenchError(f"{name}: model {model} is not sky130_fd_pr__{family} as the bench names it")
            bad = [k for k in params if k in _FORBIDDEN_PARAMS]
            if bad:
                raise BenchError(
                    f"{name}: instance parameter(s) {', '.join(bad)} must be omitted so the library defaults apply"
                )
            missing = [k for k in ("l", "w", "nf", "m") if k not in params]
            if missing:
                raise BenchError(f"{name}: missing {', '.join(missing)}")
            if len(nodes) != 4:
                raise BenchError(f"{name}: {len(nodes)} nodes, expected d g s b")
            devices[name] = {
                "model": model, "role": role, "nodes": dict(zip("dgsb", nodes)),
                "l_um": float(params["l"]), "w_um": float(params["w"]),
                "nf": int(float(params["nf"])), "m": int(float(params["m"])),
                "finger_um": float(params["w"]) / float(params["nf"]),
                "area_um2": float(params["l"]) * float(params["w"]) * float(params["m"]),
            }
        elif name == "XRZ":
            if model != RZ_MODEL:
                raise BenchError(f"XRz: model {model} is not {RZ_MODEL}")
            comp["rz"] = {"model": model, "l_um": float(params["l"]), "m": int(float(params.get("m", "1"))),
                          "nodes": nodes}
        elif name == "XCC":
            if model != CC_MODEL:
                raise BenchError(f"XCc: model {model} is not {CC_MODEL}")
            comp["cc"] = {"model": model, "w_um": float(params["w"]), "l_um": float(params["l"]),
                          "mf": int(float(params.get("mf", params.get("m", "1")))), "nodes": nodes}
        else:
            raise BenchError(f"design netlist carries {name!r}, which the bench does not name ({', '.join(DEVICES)}, XRz, XCc)")
    missing = sorted(set(DEVICES) - set(devices))
    if missing:
        raise BenchError(f"design netlist lacks {', '.join(missing)}")
    if set(comp) != {"rz", "cc"}:
        raise BenchError("design netlist lacks XRz or XCc (the Miller compensation)")
    if ports != ["VDD", "VSS", "INP", "INN", "OUT", "IBIAS"]:
        raise BenchError(f"design netlist ports {ports}, expected VDD VSS INP INN OUT IBIAS")
    rz = comp["rz"]
    rz["ohm"] = (POLY_R_OFFSET_OHM + POLY_R_OHM_PER_UM * rz["l_um"]) / rz["m"]
    cc = comp["cc"]
    cc["pf"] = cc["mf"] * (cc["w_um"] * cc["l_um"] * MIM_FF_PER_UM2
                           + (cc["w_um"] + cc["l_um"]) * 0.38) / 1000.0
    return {"ports": ports, "mosfets": devices, "compensation": comp,
            "input_pair_area_um2": sum(devices[k]["area_um2"] for k in ("XM1", "XM2")),
            "total_gate_area_um2": sum(d["area_um2"] for d in devices.values())}


def design_include(pdk: Pdk | None = None, *, netlist: Path | None = None) -> list[str]:
    """``extra_subckts`` hook: the design netlist ahead of the bench fragment.
    A run passes ``netlist``, its retained copy, so that the file simulated is
    the file archived and digested."""
    netlist = DESIGN_NETLIST if netlist is None else netlist
    if not netlist.is_file():
        raise FileNotFoundError(f"design netlist {netlist} does not exist")
    return [f'.include "{netlist.resolve()}"']


def _check_bench_names(devices: dict) -> None:
    """The bench's ``.save`` card and sweep lines must name the netlist's devices."""
    text = (TB_DIR / "erroramp.spice").read_text()
    for inst, tag in {**INPUT_TAGS, **OUTPUT_TAGS}.items():
        dev = devices["mosfets"][inst]
        prefix = f"@m.xdut.{inst.lower()}.m{dev['model']}"
        if not all(f"{prefix}[{q}]" in text for q in ("vds", "vgs", "vth")):
            raise BenchError(f"the bench's .save card does not name {inst} ({prefix}[vds|vgs|vth]); "
                             "it cannot read its operating point")


# ----------------------------------------------------------------- bench ---

def load_bench() -> Testbench:
    """The error-amplifier testbench from its manifest, checked against the DUT."""
    tb = load(TB_DIR)
    devices = design_devices()
    _check_bench_names(devices)
    return tb


def load_mc_bench() -> Testbench:
    """The mismatch experiment's manifest: the same fragment, operating point only."""
    tb = load(MC_TB_DIR)
    devices = design_devices()
    _check_bench_names(devices)
    return tb


# ------------------------------------------------------------- analysis ---

def sat_margin(vds: float, vgs: float, vth: float) -> float:
    """Saturation margin of one device at one operating point, in volts:
    ``|VDS| - |VGS - VTH|``, positive in saturation (the overdrive is
    available across the channel)."""
    return abs(vds) - abs(vgs - vth)


def _crossing(x: list[float], y: list[float], level: float, *, log_x: bool) -> float | None:
    """The first ``x`` where ``y`` crosses ``level``, linearly interpolated
    (in ``log x`` for the AC sweep, in ``x`` for the DC sweeps); ``None`` when
    it never does."""
    for k in range(len(y) - 1):
        if (y[k] - level) * (y[k + 1] - level) <= 0 and y[k] != y[k + 1]:
            t = (level - y[k]) / (y[k + 1] - y[k])
            if log_x:
                return math.exp(math.log(x[k]) + t * (math.log(x[k + 1]) - math.log(x[k])))
            return x[k] + t * (x[k + 1] - x[k])
    return None


def _interpolate(x: list[float], y: list[float], at: float, *, log_x: bool) -> float | None:
    """``y`` at ``at`` (inside ``x``), linearly interpolated as ``_crossing`` does."""
    if at < x[0] or at > x[-1]:
        return None
    for k in range(len(x) - 1):
        if x[k] <= at <= x[k + 1]:
            if log_x:
                t = (math.log(at) - math.log(x[k])) / (math.log(x[k + 1]) - math.log(x[k]))
            else:
                t = (at - x[k]) / (x[k + 1] - x[k])
            return y[k] + t * (y[k + 1] - y[k])
    return None


def ac_metrics(f: list[float], re: list[float], im: list[float]) -> dict[str, float | None]:
    """The open-loop figures of one point from ``v(out)`` over frequency.

    ``a0_db`` is |A| at the first frequency (1 Hz, where the amplifier is on
    its DC plateau: the dominant pole is a few tens of hertz); ``fp1_hz`` is
    where |A| has fallen 3 dB below it; ``gbw_hz`` and ``pm_deg`` are the
    first unity-gain crossing and the phase there, unwrapped from the
    low-frequency phase (0 deg): the phase margin of the unity-gain buffer,
    which is the configuration the type-III feedback arm closes around the
    amplifier. The gain and phase at the loop band's top edge (200 kHz) are
    read for the compensation study.
    """
    if len(f) < 2 or any(b <= a for a, b in zip(f, f[1:])):
        raise ValueError("AC sweep has fewer than 2 points or is not increasing")
    mag = [math.hypot(a, b) for a, b in zip(re, im)]
    phase = [math.degrees(math.atan2(b, a)) for a, b in zip(re, im)]
    unwrap = [phase[0]]
    for p in phase[1:]:
        while p - unwrap[-1] > 180.0:
            p -= 360.0
        while p - unwrap[-1] < -180.0:
            p += 360.0
        unwrap.append(p)
    a0 = mag[0]
    unity = _crossing(f, mag, 1.0, log_x=True)
    pm = None
    if unity is not None:
        ph = _interpolate(f, unwrap, unity, log_x=True)
        pm = None if ph is None else 180.0 + ph
    g200 = _interpolate(f, mag, LOOP_BAND_TOP_HZ, log_x=True)
    p200 = _interpolate(f, unwrap, LOOP_BAND_TOP_HZ, log_x=True)
    return {
        "a0_db": 20.0 * math.log10(a0) if a0 > 0 else None,
        "fp1_hz": _crossing(f, mag, a0 / math.sqrt(2.0), log_x=True),
        "gbw_hz": unity,
        "pm_deg": pm,
        "gain_at_200k_db": 20.0 * math.log10(g200) if g200 else None,
        "phase_at_200k_deg": p200,
        "a0_phase_deg": unwrap[0],
    }


def _contiguous_range(x: list[float], ok: list[bool], nominal: float,
                      *, nearest_passing: bool = False) -> tuple[float | None, float | None]:
    """The ends of the stretch of ``ok`` around ``nominal`` on the ``x`` grid,
    each at the midpoint to the first failing sample (resolution half a step).
    An end that reaches the sweep's limit is ``None`` (not found within the
    sweep); no passing sample at ``nominal`` is ``(None, None)``, unless
    ``nearest_passing``: then the stretch nearest ``nominal`` is returned, so
    that a range missing ``nominal`` still reports how far it misses."""
    if not any(ok):
        return None, None
    k0 = min(range(len(x)), key=lambda k: abs(x[k] - nominal))
    if not ok[k0]:
        if not nearest_passing:
            return None, None
        k0 = min((k for k in range(len(x)) if ok[k]), key=lambda k: abs(x[k] - nominal))
    lo = hi = k0
    while lo > 0 and ok[lo - 1]:
        lo -= 1
    while hi < len(x) - 1 and ok[hi + 1]:
        hi += 1
    step = (x[-1] - x[0]) / (len(x) - 1)
    lo_v = x[lo] - step / 2.0 if lo > 0 else None
    hi_v = x[hi] + step / 2.0 if hi < len(x) - 1 else None
    return lo_v, hi_v


def local_cmrr_db(table: dict[str, list[float]], dv: float, vdd: float) -> list[float | None]:
    """The local DC common-mode rejection of one point over the ``vcm``
    sweep, in dB: ``20 log10(1/k)`` with ``k = |vid2 - vid1| / dv`` the
    input-referred offset shift per volt of common mode, read from the two
    mid-rail copies (``vid = (out - VDD/2)/2``). ``None`` where ``k`` is 0
    (no shift resolvable): better than any bound."""
    out = []
    for o1, o2 in zip(table["out1"], table["out2"]):
        k = abs((o2 - o1) / 2.0) / dv
        out.append(None if k <= 0.0 else 20.0 * math.log10(1.0 / k))
    return out


def input_range(table: dict[str, list[float]], dv: float, vdd: float) -> dict[str, float | None]:
    """The input common-mode range of one point from the ``vcm`` sweep: the
    contiguous stretch around the tap where the local DC CMRR is at least
    ``CMRR_MIN_DB`` (the sky130-opamp criterion, with the output held at
    mid-rail so output-stage limits cannot enter). The 30 and 50 dB edges are
    returned as a sensitivity band."""
    x = table["vcm"]
    cmrr = local_cmrr_db(table, dv, vdd)
    saturated = max(table["itail"])
    tail_ok = [i >= TAIL_CURRENT_MIN_FRAC * saturated for i in table["itail"]]
    ok_cmrr_and_tail = [(c is None or c >= CMRR_MIN_DB) and t for c, t in zip(cmrr, tail_ok)]
    out: dict[str, float | None] = {}
    # The reported range needs the CMRR criterion and the tail-current one.
    for level, keys, use_tail in ((CMRR_MIN_DB, ("icmr_lo_v", "icmr_hi_v"), True),
                                  (CMRR_MIN_DB, ("icmr_cmrr_lo_v", "icmr_cmrr_hi_v"), False),
                                  (CMRR_BAND_DB[0], ("icmr_lo_30db_v", "icmr_hi_30db_v"), True),
                                  (CMRR_BAND_DB[1], ("icmr_lo_50db_v", "icmr_hi_50db_v"), True)):
        ok = [(c is None or c >= level) and (t or not use_tail) for c, t in zip(cmrr, tail_ok)]
        out[keys[0]], out[keys[1]] = _contiguous_range(x, ok, TAP_V, nearest_passing=True)
    out["tail_frac_min_v"] = min(table["itail"]) / saturated if saturated > 0 else None
    # Whether the tap's own sweep row passes: the range includes the tap iff it does.
    k_tap = min(range(len(x)), key=lambda k: abs(x[k] - TAP_V))
    out["tap_ok"] = bool(ok_cmrr_and_tail[k_tap])
    return out


def output_range(table: dict[str, list[float]]) -> dict[str, float | None]:
    """The output swing of one point from the ``vshift`` sweep (the input
    common mode held at the tap, the output commanded through the DC feedback
    path). Primary: the contiguous span where the local tracking slope
    ``dVout/dVin`` stays within ``1 +/- SLOPE_TOL`` (the sky130-opamp
    criterion). Also reported: the span where both output devices are in
    saturation (``|VDS| >= |VGS - VTH|``) and where the output reaches the
    commanded level within ``REG_ERR_V``."""
    x = [v + TAP_V for v in table["vshift"]]
    y = table["vout"]
    step = (x[-1] - x[0]) / (len(x) - 1)
    slope_ok = [False] * len(x)
    for k in range(1, len(x) - 1):
        slope = (y[k + 1] - y[k - 1]) / (2.0 * step)
        slope_ok[k] = abs(1.0 - SLOPE_TOL) <= slope <= 1.0 + SLOPE_TOL
    sat = [all(sat_margin(table[f"{t}_vds"][k], table[f"{t}_vgs"][k], table[f"{t}_vth"][k]) >= 0.0
                   for t in OUTPUT_STAGE) for k in range(len(x))]
    reg = [abs(y[k] - x[k]) <= REG_ERR_V for k in range(len(x))]
    out: dict[str, float | None] = {}
    for group, keys in ((slope_ok, ("swing_lo_v", "swing_hi_v")), (sat, ("swing_sat_lo_v", "swing_sat_hi_v")),
                        (reg, ("swing_reg_lo_v", "swing_reg_hi_v"))):
        out[keys[0]], out[keys[1]] = _contiguous_range(x, group, TAP_V)
    return out


def _finite(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def check_sweep_coverage(tables: dict[str, dict[str, list[float]]]) -> None:
    """Refuse a sweep that does not cover what the testbench commands: a
    truncated or gapped table would otherwise be graded on its nearest sample.
    Raises ``ValueError``."""
    for name, column, (start, step, rows) in (("swing", "vshift", SWING_SWEEP), ("icmr", "vcm", ICMR_SWEEP)):
        x = tables[name][column]
        if len(x) != rows or any(not abs(v - (start + k * step)) <= step / 100.0 for k, v in enumerate(x)):
            raise ValueError(f"{name} sweep does not cover {rows} rows from {start:g} V in {step:g} V steps "
                             f"({len(x)} rows)")
        for key, data in tables[name].items():
            if len(data) != rows or not all(math.isfinite(v) for v in data):
                raise ValueError(f"{name} column {key} is short or not finite")
    f = tables["ac"]["f"]
    widest = 10.0 ** (1.0 / AC_POINTS_PER_DECADE) * 1.001
    if (not f or f[0] > AC_F_START_HZ * 1.001 or f[-1] < AC_F_STOP_HZ * 0.999
            or any(b > a * widest for a, b in zip(f, f[1:]))):
        raise ValueError(f"ac sweep does not cover {AC_F_START_HZ:g} to {AC_F_STOP_HZ:g} Hz at "
                         f"{AC_POINTS_PER_DECADE} points per decade")
    for key in ("re", "im"):
        if len(tables["ac"][key]) != len(f) or not all(math.isfinite(v) for v in tables["ac"][key]):
            raise ValueError(f"ac column {key} is short or not finite")


def point_limits(point: PvtPoint, limits: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    """The limit rows that apply at ``point``: the current row only at the
    temperatures DR-0001 section 5.2 grades."""
    return {k: v for k, v in limits.items() if k != "isupply_graded_ua" or point.temp_c in IQ_GRADED_TEMPS_C}


def measure_point(
    point: PvtPoint,
    op: dict[str, float],
    tables: dict[str, dict[str, list[float]]] | None,
    params: dict,
    limits: dict[str, dict[str, float]],
    *,
    table_error: str | None = None,
) -> dict:
    """Grade one PVT point: the operating-point scalars, the AC figures and
    the two ranges, each graded against its limit row.

    ``tables`` holds the three ``wrdata`` tables; when any is missing or
    unreadable (``table_error``) the figures that come from it have no value
    and the point fails rather than passing on the operating point alone.
    ``detail`` carries the range breakdowns, the AC reference phase and the
    per-device saturation margins.
    """
    m: dict[str, float | None] = {}
    detail: dict = {}
    for key in REPORTED:
        m[key] = None
    m.update({"vos_mv": None, "idd_ua": None, "ibias_ua": None, "isupply_ua": None, "icmr_includes_tap": None,
              "vout_v": _finite(op.get("vout_v")), "vd1_v": _finite(op.get("vd1_v")), "vd2_v": _finite(op.get("vd2_v")),
              "vtail_v": _finite(op.get("vtail_v")), "vibias_v": _finite(op.get("vibias_v"))})
    status, reason = ("error" if table_error else "ok"), table_error
    detail["icmr_rows"] = _finite(op.get("icmr_rows"))
    detail["swing_rows"] = _finite(op.get("swing_rows"))
    vos = _finite(op.get("vos_v"))
    idd, ibias = _finite(op.get("idd_a")), _finite(op.get("ibias_a"))
    m["vos_mv"] = None if vos is None else vos * 1e3
    m["idd_ua"] = None if idd is None else idd * 1e6
    m["ibias_ua"] = None if ibias is None else ibias * 1e6
    # The supply current is the current through the design's VDD pin: it
    # carries the tail, the second stage and the bias diode, so the bias
    # current drawn out of IBIAS is already inside it.
    m["isupply_ua"] = None if idd is None else idd * 1e6
    # Absent (not None) at a report-only temperature, so nothing grades it.
    limits = point_limits(point, limits)
    if point.temp_c in IQ_GRADED_TEMPS_C:
        m["isupply_graded_ua"] = m["isupply_ua"]
    # The input stage's saturation margins at the nominal point (the tap).
    margins = {}
    for tag in OP_TAGS:
        vds, vgs, vth = (_finite(op.get(f"{tag}_{q}_v")) for q in ("vds", "vgs", "vth"))
        margins[tag] = None if None in (vds, vgs, vth) else sat_margin(vds, vgs, vth)
    detail["input_sat_margin_by_device_v"] = margins
    known = [v for v in margins.values() if v is not None]
    m["input_sat_margin_v"] = min(known) if len(known) == len(OP_TAGS) else None
    m["tail_vsd_at_tap_v"] = None if margins.get("t") is None else abs(_finite(op.get("t_vds_v")))
    # The loop must regulate at the tap for the point to mean anything: the
    # output within REG_ERR_V of the input, as the ranges' own criterion asks.
    if vos is None or abs(vos) > REG_ERR_V:
        status, reason = "error", f"the unity-gain loop does not regulate at {TAP_V:g} V common mode (offset {vos!r} V)"
    if tables is not None:
        try:
            check_sweep_coverage(tables)
            ac = ac_metrics(tables["ac"]["f"], tables["ac"]["re"], tables["ac"]["im"])
            icm = input_range(tables["icmr"], float(params["dv_cm"]), point.vdd)
            sw = output_range(tables["swing"])
            cmrr = local_cmrr_db(tables["icmr"], float(params["dv_cm"]), point.vdd)
            tap_cmrr = _interpolate(tables["icmr"]["vcm"], [c if c is not None else 400.0 for c in cmrr], TAP_V,
                                    log_x=False)
            itail = tables["icmr"]["itail"]
            tap_itail = _interpolate(tables["icmr"]["vcm"], itail, TAP_V, log_x=False)
            m["itail_max_a"] = max(itail)
            m["tail_frac_at_tap"] = None if tap_itail is None or max(itail) <= 0 else tap_itail / max(itail)
            detail["icmr_at_tap"] = {
                "out1_v": _interpolate(tables["icmr"]["vcm"], tables["icmr"]["out1"], TAP_V, log_x=False),
                "out2_v": _interpolate(tables["icmr"]["vcm"], tables["icmr"]["out2"], TAP_V, log_x=False),
                "tail1_v": _interpolate(tables["icmr"]["vcm"], tables["icmr"]["tail1"], TAP_V, log_x=False),
                "cmrr_db": None if tap_cmrr is None or tap_cmrr > 300.0 else tap_cmrr,
            }
        except (KeyError, ValueError, ZeroDivisionError, IndexError) as exc:
            status, reason = "error", f"sweep unreadable: {exc}"
            ac = icm = sw = {}
        m.update({k: v for k, v in ac.items() if k in m})
        detail["a0_phase_deg"] = ac.get("a0_phase_deg")
        m.update({k: v for k, v in icm.items() if k in m})
        m.update({k: v for k, v in sw.items() if k in m})
        m["cmrr_at_tap_db"] = (detail.get("icmr_at_tap") or {}).get("cmrr_db")
        # The tap's sweep row passing the criterion is the verdict; the ends
        # it reports are the stretch around it (None at a sweep limit).
        tap_ok = icm.get("tap_ok")
        detail["icmr_tail_frac_min"] = icm.get("tail_frac_min_v")
        m["icmr_includes_tap"] = None if tap_ok is None else float(tap_ok)
        if status == "ok" and ac.get("gbw_hz") is None:
            status, reason = "error", "no unity-gain crossing in the AC sweep"
    # A graded row without a value is an error with its name, never a
    # silent skip: the generic record's check evaluation compares numbers.
    if status == "ok":
        absent = [k for k in limits if m.get(k) is None]
        if absent:
            status, reason = "error", "no value for " + ", ".join(absent)
    return buck._result(point, m, limits, detail, status=status, reason=reason)


def allocation_rows() -> dict[str, dict[str, float]]:
    """The two graded rows: the input range includes the 0.6 V tap (DR-0001
    5.1) and the supply current fits the 12 uA of DR-0001 5.2."""
    return {"icmr_includes_tap": {"min": 1.0}, "isupply_graded_ua": {"max": IQ_ALLOC_UA}}


def compare_allocations(results: list[dict]) -> dict:
    """The DR-0001 5.1 / 5.2 comparison over the grid: the worst graded
    values, the points that miss, and the supply current left for a
    compensation buffer."""
    ok = [r for r in results if r["status"] == "ok"]
    out: dict = {"iq_alloc_ua": IQ_ALLOC_UA, "offset_3s_alloc_mv": OFFSET_3S_ALLOC_MV, "tap_v": TAP_V,
                 "cmrr_min_db": CMRR_MIN_DB}
    currents = [(r["measurements"]["isupply_ua"], r["point"]["corner_id"], r["point"]["temp_c"]) for r in ok
                if r["measurements"].get("isupply_ua") is not None]
    graded = [c for c in currents if c[2] in IQ_GRADED_TEMPS_C]
    cold = [c for c in currents if c[2] not in IQ_GRADED_TEMPS_C]
    worst, report_only = max(graded, default=(None, None, None)), max(cold, default=(None, None, None))
    out["isupply_ua"] = {
        "max": worst[0], "max_at": worst[1],
        "left_for_buffer_ua": None if worst[0] is None else IQ_ALLOC_UA - worst[0],
        "report_only_max": report_only[0], "report_only_max_at": report_only[1],
    }
    los = [r["measurements"]["icmr_lo_v"] for r in ok if r["measurements"].get("icmr_lo_v") is not None]
    his = [r["measurements"]["icmr_hi_v"] for r in ok if r["measurements"].get("icmr_hi_v") is not None]
    out["icmr_lo_v"] = {"max": max(los) if los else None}
    out["icmr_hi_v"] = {"min": min(his) if his else None}
    out["tap_margin_lo_v"] = (TAP_V - max(los)) if los else None
    out["tap_margin_hi_v"] = (min(his) - TAP_V) if his else None
    out["misses"] = [{"corner_id": r["point"]["corner_id"], "check": name, "value": c["value"], "reason": c["reason"]}
                     for r in results for name, c in r["checks"].items() if not c["pass"]]
    for key in ("vos_mv", "a0_db", "gbw_hz", "pm_deg", "swing_lo_v", "swing_hi_v", "idd_ua", "cmrr_at_tap_db"):
        vals = [(r["measurements"].get(key), r["point"]["corner_id"]) for r in ok if r["measurements"].get(key) is not None]
        if vals:
            lo, hi = min(vals), max(vals)
            out[key] = {"min": lo[0], "min_at": lo[1], "max": hi[0], "max_at": hi[1]}
        else:
            out[key] = {"min": None, "max": None}
    return out


# ------------------------------------------------------------- execution ---

def _grid(resolved: list[Corner], subset: tuple[tuple[str, float, float], ...] | None) -> list[PvtPoint]:
    points = [PvtPoint(corner=c, temp_c=t, vdd=v, index=i)
              for i, (c, t, v) in enumerate((c, t, v) for c in resolved for t in TEMPERATURES_C for v in VDDC_POINTS_V)]
    check_unique_artifact_ids(points)
    if subset is None:
        return points
    wanted = {(c, float(t), float(v)) for c, t, v in subset}
    present = {(p.corner.name, p.temp_c, p.vdd) for p in points}
    outside = wanted - present
    if outside:
        raise ValueError(f"subset point(s) outside the grid: {sorted(outside)}")
    return [p for p in points if (p.corner.name, p.temp_c, p.vdd) in wanted]


def quick_subset(resolved: list[Corner]) -> tuple[tuple[str, float, float], ...]:
    """The quick run's points: the axis extremes of the selected corners, and
    the nominal condition for a selected corner that has none."""
    names = [c.name for c in resolved]
    chosen = [p for p in QUICK_SUBSET if p[0] in names]
    return tuple(chosen + [(n, 27.0, VDDC_NOMINAL_V) for n in names if n not in {p[0] for p in chosen}])


def _read_tables(directory: Path, prefix: str = "") -> tuple[dict | None, str | None]:
    """The three ``wrdata`` tables of one unit, ``<prefix><name>`` in
    ``directory``; ``(None, why)`` when one is missing or unreadable."""
    tables: dict[str, dict[str, list[float]]] = {}
    for filename, names in ((AC_FILENAME, AC_NAMES), (SWING_FILENAME, SWING_NAMES), (ICMR_FILENAME, ICMR_NAMES)):
        path = directory / f"{prefix}{filename}"
        if not path.is_file():
            return None, f"{filename} was not written"
        try:
            data = buckmeas.read_wrdata(path, names)
            buckmeas.validate_columns(data, names)
        except ValueError as exc:
            return None, str(exc)
        tables[filename.split(".")[0]] = data
    return tables, None


def submit_batch(tb, pdk, points: list[PvtPoint], bundle: Path, workspace: Path, capacity_wait_s: int,
                 dut: Path, on_stderr=None) -> tuple[list[PointResult], dict]:
    """Run every point's deck on the fleet through ``klt sim`` (a ``decks``
    request: the harness composes, klt transports) and collect the logs,
    the three sweep tables and the report. Raises :class:`BenchError` with
    the transcript when klt exits without a report."""
    deck_dir = workspace / "decks"
    deck_dir.mkdir(parents=True, exist_ok=True)
    design_name = "design_error_amp.spice"
    fragment_name = tb.include_path.name
    shutil.copyfile(dut, deck_dir / design_name)
    if deck_dir / fragment_name != tb.include_path:
        shutil.copyfile(tb.include_path, deck_dir / fragment_name)
    names = {str(dut.resolve()): design_name, str(tb.include_path.resolve()): fragment_name}
    decks, decks_by_id = [], {}
    for point in points:
        text = _batch_deck(compose_deck_text(tb, pdk, point, dut), pdk, names)
        name = f"{point.corner_id}.spice"
        (deck_dir / name).write_text(text)
        decks.append({"id": point.corner_id, "deck": f"decks/{name}", "outputs": list(OUTPUTS),
                      "timeout_s": max(1, 3480 // len(points))})
        decks_by_id[point.corner_id] = text
    request = {
        "backend": "batch",
        "models": {"pdk": pdk.variant},
        "decks": decks,
        "options": {"ngspice_init": list(NGSPICE_INIT), "require_pdk_match": True},
        "batch": {"capacity_wait_s": int(capacity_wait_s)},
    }
    request_path = workspace / f"{EXPERIMENT}.request.json"
    request_path.write_text(json.dumps(request, indent=2) + "\n")
    outdir = workspace / "klt-sim"
    report_path = bundle / "klt-sim-report.json"
    argv = ["klt", "sim", str(request_path), "--backend", "batch", "--format", "json",
            "--wait-for-capacity", str(capacity_wait_s), "-o", str(outdir), "--report-out", str(report_path)]
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    transcript = proc.stdout + "\n" + proc.stderr
    if on_stderr is not None:
        on_stderr(transcript)
    if proc.returncode not in (0, 3, 4):
        raise BenchError(f"klt sim exited {proc.returncode} without a report:\n{transcript.strip()[-4000:]}")
    report = json.loads(proc.stdout)
    absent = {p.corner_id for p in points} - {u["id"] for u in report.get("units", [])}
    if absent:
        raise BenchError(f"klt sim report has no unit for {', '.join(sorted(absent))}")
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
        if unit["status"] != "pass":
            status = "timeout" if unit["status"] == "timeout" else "failed"
            message = f"klt sim unit {unit['status']} exit {unit.get('exit_code')}: " + \
                      "; ".join(d.get("message", d.get("code", "")) if isinstance(d, dict) else str(d)
                                for d in unit.get("diagnostics", []))
        elif any(name not in unit.get("outputs", []) for name in OUTPUTS):
            status, message = "failed", f"klt sim unit did not produce {', '.join(OUTPUTS)}"
        else:
            status, message = "ok", ""
        for name in OUTPUTS:
            src = unit_dir / name
            if src.is_file():
                shutil.move(str(src), str(workspace / f"{point.corner_id}-{name}"))
        results.append(PointResult(
            point=point, status=status, measurements=measurements,
            seconds=unit.get("duration_s") or 0.0, deck=deck_path.name, log=log_path.name,
            deck_path=deck_path, log_path=log_path, message=message,
        ))
    return results, report


def compose_deck_text(tb, pdk: Pdk, point: PvtPoint, dut: Path | None = None) -> str:
    """One point's deck, exactly as the harness composes it for a local run."""
    return compose_deck(tb, pdk, point, num_threads=1,
                        extra_subckts=functools.partial(design_include, netlist=dut))


def _format_point(res: dict) -> str:
    p = res["point"]
    head = f"{p['corner']:2s} {p['temp_c']:g}C {p['vdd']:g}V".ljust(20)
    if res["status"] != "ok":
        return f"{head} ERROR {res['reason']}"
    m = res["measurements"]
    line = (f"{head} {'PASS' if res['pass'] else 'FAIL'}  Idd={_fmt(m.get('isupply_ua'))}uA"
            f"  A0={_fmt(m.get('a0_db'))}dB  GBW={_fmt(m.get('gbw_hz'))}Hz  PM={_fmt(m.get('pm_deg'))}deg"
            f"  swing=[{_fmt(m.get('swing_lo_v'))},{_fmt(m.get('swing_hi_v'))}]"
            f"  ICMR=[{_fmt(m.get('icmr_lo_v'))},{_fmt(m.get('icmr_hi_v'))}]  CMRR@tap={_fmt(m.get('cmrr_at_tap_db'))}dB"
            f"  Vos={_fmt(m.get('vos_mv'))}mV")
    for name, check in res["checks"].items():
        if not check["pass"]:
            line += f"\n{' ' * 20}  FAIL {name} = {_fmt(check['value'])} ({check['reason']})"
    return line


def run_erroramp(
    *,
    backend: str = "batch",
    quick: bool = False,
    corners: tuple[str, ...] | list[str] = PROCESS_CORNERS,
    workdir: str | Path | None = None,
    allow_toolchain_drift: bool = False,
    require_pdk: bool = False,
    capacity_wait_s: int = 600,
    out=None,
) -> int:
    """Characterize the error amplifier over the grid and write the record.

    ``backend`` is ``batch`` (``klt sim`` on the fleet, the recorded run) or
    ``local`` (the harness's own ``ngspice -b``, for a single-point probe).
    ``quick`` runs the three axis-extreme points and writes nothing. Exit 0:
    the record is written and every graded row passes (or the run skipped,
    printed, with ``require_pdk`` off). Exit 1: a graded row failed or a
    point did not complete; 2: a bad selection or bench; 3: toolchain drift.
    """
    out = out if out is not None else sys.stdout
    if backend not in ("batch", "local"):
        print(f"error: unknown backend {backend!r}; expected batch or local", file=sys.stderr)
        return 2
    try:
        tb = load_bench()
        resolved = resolve_corners(list(corners))
        subset = quick_subset(resolved) if quick else None
        points = _grid(resolved, subset)
        if not points:
            raise ValueError("the selection has no points; nothing simulated")
        dut_bytes = DESIGN_NETLIST.read_bytes()
        dut_sha = hashlib.sha256(dut_bytes).hexdigest()
        devices = design_devices(dut_bytes.decode())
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

    missing = buck.missing_corner_sections(pdk.model_lib.read_text(), [c.name for c in resolved])
    if missing:
        print(f"error: {pdk.model_lib} declares no .lib section(s) {', '.join(missing)}; nothing simulated.",
              file=sys.stderr)
        return 1
    limits = allocation_rows()
    tb.checks = dict(limits)
    validate_netlist(tb)

    started = _dt.datetime.now(_dt.timezone.utc)
    git = git_provenance(SIM_DIR.parent)
    record_it = not quick
    parent = Path(workdir) if workdir else tb.experiment_dir / "_build"
    parent.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp(prefix="erroramp-", dir=parent))
    bundle = None
    record_id = None
    if record_it:
        record_id, bundle = reserve_record_id(SIM_DIR.parent, tb.experiment_dir, started, git)
        freeze(tb, bundle / "frozen")
    else:
        freeze(tb, workspace / "frozen")
    # One read of the DUT: this copy is what every deck includes and what the
    # record digests.
    dut = (bundle or workspace) / "design_error_amp.spice"
    dut.write_bytes(dut_bytes)
    print(f"PDK: {pdk.variant} ({pdk.version}) via {pdk.source}; models {pdk.model_lib}", file=out)
    print(f"ngspice: {ngspice}; toolchain pins {'conform' if toolchain['conforms'] else 'DRIFTED (allowed)'}",
          file=out)
    print(f"grid: {len(points)} point(s) of {', '.join(c.name for c in resolved)} x "
          f"{', '.join(f'{t:g}' for t in TEMPERATURES_C)}C x {', '.join(f'{v:g}' for v in VDDC_POINTS_V)}V"
          f"{' (quick subset)' if subset is not None else ''} on backend {backend}", file=out)
    print(f"design: {DESIGN_NETLIST.relative_to(SIM_DIR.parent)} "
          f"sha256 {dut_sha[:16]}...: "
          + ", ".join(f"{n} {d['w_um']:g}/{d['l_um']:g}x{d['m']}" for n, d in devices["mosfets"].items()),
          file=out)
    print(f"scratch workspace: {workspace}; evidence bundle: {bundle or '(none: not recorded)'}", file=out)

    raw: list[PointResult] = []
    report: dict = {}
    if backend == "local":
        if (SIM_DIR / "spiceinit").is_file():
            shutil.copyfile(SIM_DIR / "spiceinit", workspace / ".spiceinit")
        for point in points:
            res = run_point(tb, pdk, point, workspace, timeout_s=1800, log_dir=bundle, num_threads=1,
                            extra_subckts=functools.partial(design_include, netlist=dut))
            for name in OUTPUTS:
                src = workspace / name
                if src.is_file():
                    shutil.move(str(src), str(workspace / f"{point.corner_id}-{name}"))
            raw.append(res)
    else:
        try:
            scratch_bundle = workspace / "bundle"
            scratch_bundle.mkdir(parents=True, exist_ok=True)
            raw, report = submit_batch(tb, pdk, points, bundle or scratch_bundle, workspace, capacity_wait_s, dut)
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
            results.append(buck._result(res.point, dict(res.measurements), point_limits(res.point, limits),
                                        {"run": res.message},
                                        status=res.status, reason=res.message))
            print(_format_point(results[-1]), file=out)
            continue
        op = {k: v for k, v in res.measurements.items() if isinstance(v, float)}
        tables, table_error = _read_tables(workspace, f"{res.point.corner_id}-")
        results.append(measure_point(res.point, op, tables, tb.params, limits, table_error=table_error))
        if bundle is not None and tables is not None:
            for key, data in tables.items():
                _write_table(bundle / f"{key}-{res.point.corner_id}.txt", data)
        print(_format_point(results[-1]), file=out)

    if not record_it:
        ok = sum(1 for r in results if r["pass"])
        print(f"{ok}/{len(results)} points passed; nothing recorded (quick)", file=out)
        return 0 if results and ok == len(results) == len(points) else 1

    wall = (_dt.datetime.now(_dt.timezone.utc) - started).total_seconds()
    record = build_record(tb, pdk, points, _as_point_results(results, raw), ngspice, SIM_DIR.parent,
                          record_id, started.isoformat(), wall, claim=tb.claim, supersedes="",
                          subset_reason=MATRIX_JUSTIFICATION, git=git, toolchain=toolchain,
                          evidence_dir=bundle)
    record["characterization"] = {
        "design_netlist": str(DESIGN_NETLIST.relative_to(SIM_DIR.parent)),
        "design_sha256": dut_sha,
        "devices": devices, "params": tb.params,
        "allocations": compare_allocations(results),
        "criteria": {
            "Input range": f"the contiguous common-mode stretch around the tap over which the local DC CMRR is at "
                           f"least {CMRR_MIN_DB:g} dB, the output held at mid-rail (the sky130-opamp ICMR bench's "
                           "criterion, its DR-003): k = |vid2 - vid1| / dv with vid = (out - VDDC/2)/2 of two "
                           f"copies {tb.params['dv_cm'] * 1e3:g} mV apart in common mode, 20 log10(1/k) over a 5 mV sweep, "
                           f"AND the tail current source delivering at least {TAIL_CURRENT_MIN_FRAC * 100:g} % of its "
                           "saturated current (its maximum over the sweep; the offset-shift criterion alone does not see "
                           "that source collapse when the pair sits in weak inversion). The CMRR-only range is reported "
                           "alongside",
            "Swing": f"the contiguous span around the tap over which the buffer's local tracking slope dVout/dVin "
                     f"stays within 1 +/- {SLOPE_TOL:g} (the sky130-opamp unity-buffer criterion, its DR-003), "
                     "central difference over 20 mV on a 10 mV sweep; the span over which both output devices are "
                     "in saturation (|VDS| >= |VGS - VTH|) and the span over which the output reaches the "
                     f"commanded level within {REG_ERR_V * 1e3:g} mV are reported alongside",
            "DC gain": "|A| at 1 Hz, on the DC plateau",
            "Phase margin": "180 deg + phase at the first unity-gain crossing, unwrapped from 0 deg at low "
                            "frequency: the margin of the unity-gain buffer the type-III feedback arm closes",
        },
        "ngspice_options": list(tb.options),
        "points": {r["point"]["corner_id"]: {"detail": r["detail"], "checks": r["checks"]} for r in results},
    }
    record["_evidence_lines"] = tb.evidence.render_lines() + [
        f"- **Design netlist**: `{DESIGN_NETLIST.relative_to(SIM_DIR.parent)}` "
        f"sha256 `{record['characterization']['design_sha256'][:16]}…`",
        f"- **Backend**: {backend}",
    ]
    rc = _write_record(record, tb.experiment_dir, bundle, render_erroramp)
    if rc is None:
        return 1
    finalize_bundle(bundle)
    return rc


def _write_table(path: Path, data: dict[str, list[float]]) -> None:
    names = list(data)
    lines = ["".join(f"{n:>16s}" for n in names)]
    for k in range(len(data[names[0]])):
        lines.append("".join(f"{data[n][k]:16.7e}" for n in names))
    path.write_text("\n".join(lines) + "\n")


def _as_point_results(results: list[dict], raw: list[PointResult]) -> list[PointResult]:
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


def _write_record(record: dict, experiment_dir: Path, bundle: Path | None, render) -> int | None:
    path = experiment_dir / RECORDS_DIR / f"{record['record_id']}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = render(record)
    try:
        with open(path, "x", encoding="utf-8") as fh:
            fh.write(text)
    except FileExistsError as exc:
        raise buck.LimitsError(f"{path} already exists; append-only evidence is never rewritten") from exc
    print(f"wrote {path}", file=sys.stderr)
    print(f"raw logs and decks: {bundle}", file=sys.stderr)
    (experiment_dir / RECORDS_DIR / "LATEST").write_text(record["record_id"] + "\n")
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


def render_erroramp(record: dict) -> str:
    """The characterization record: the harness's plain record, then the
    configuration, the criteria, the grid, the ranges and the comparison."""
    char = record.get("characterization") or {}
    lines = [render_markdown(record).rstrip(), ""]
    if not char:
        return "\n".join(lines) + "\n"
    dev, params, al = char["devices"], char["params"], char["allocations"]
    pts = char["points"]
    rz, cc = dev["compensation"]["rz"], dev["compensation"]["cc"]
    lines += ["## Characterization", "", "### Design under test", ""]
    lines += [
        f"- **Design netlist**: `{char['design_netlist']}` (sha256 `{char['design_sha256']}`), the error amplifier "
        "as derived from the xschem schematic; a two-stage Miller amplifier with a PMOS input pair and an NMOS "
        "mirror load on 1.8 V core devices, Rz + Cc between the first-stage output and the output.",
        "- **Devices**: " + "; ".join(
            f"{n} {d['model'].replace('sky130_fd_pr__', '')} {d['w_um']:g}/{d['l_um']:g} µm nf = {d['nf']} "
            f"m = {d['m']} ({d['role']})" for n, d in dev["mosfets"].items()),
        f"- **Input pair area**: {dev['input_pair_area_um2']:g} µm² (both devices); total gate area "
        f"{dev['total_gate_area_um2']:g} µm².",
        f"- **Miller compensation**: Rz = {rz['ohm'] / 1e3:.4g} kΩ (res_high_po_1p41, L = {rz['l_um']:g} µm); "
        f"Cc = {cc['pf']:.4g} pF (cap_mim_m3_1, {cc['w_um']:g} × {cc['l_um']:g} µm).",
        "", "### Measurement configuration", "",
        f"- **Topology**: unity-gain DC feedback (output to the inverting input through a 1e9 Ω resistor and a "
        f"0 V level-shift source); both inputs at vcm = {params['vcm']:g} V (the DR-0001 §5.1 tap); the output "
        "sits at the tap plus the offset.",
        f"- **Offset**: v(OUT) − v(INP) at the operating point of that buffer, input-referred.",
        f"- **Supply current**: −i(VDD), the current through the design's VDD pin: the tail, the second stage "
        "and the bias diode. The bias current drawn out of the IBIAS pin "
        f"({params['i_bias'] * 1e6:g} µA, an ideal sink through a 0 V sense source) flows from VDDC through "
        "that diode and is therefore inside it; it is not added again. The external bias source's own "
        "overhead is not included.",
        f"- **Bias source**: an ideal current sink of {params['i_bias'] * 1e6:g} µA at IBIAS; the design "
        "mirrors it to the tail (×4) and the second stage (×4).",
        f"- **AC**: the series source at the non-inverting input, the inverting input at AC ground (1 F), "
        "so v(OUT)/v(ac) is the open-loop gain with the operating point intact; 50 points per decade, "
        "1 Hz to 100 MHz. The output drives the feedback arm of the representative type-III network "
        f"(rz = {params['rz_ohm'] / 1e6:g} MΩ in series with C1 = {params['c1_f'] * 1e12:g} pF, in parallel "
        f"with C2 = {params['c2_f'] * 1e12:g} pF) to the inverting input: the issue #26 study's trial network "
        "(r1 = 1.0 MΩ, rz = 14 MΩ, C1 = 10 pF, C2 = 0.5 pF, r3 = 200 kΩ, C3 = 15 pF, vramp = 1.0 V), a "
        "stand-in and not the compensation selection; its input arm loads the inverting input node, which "
        "the bench drives, so it does not enter the measurement. The load depends on frequency: C1 is in "
        "series with rz, so near the unity-gain frequency (about 1 MHz) the arm is equivalent to about "
        f"{params['c2_f'] * 1e12:g} pF in parallel with {params['rz_ohm'] / 1e6:g} MΩ, not to C1 + C2. The "
        "reported gain-bandwidth and phase margin are against that load.",
        f"- **Swing**: the output commanded through the level-shift source, 0 to 1.9 V in 10 mV steps, the inputs "
        "held at the tap.",
        f"- **Input range**: the common mode of both copies swept 0.2 to 1.3 V in 5 mV steps, each copy's output "
        "held at mid-rail by its inverting loop (Rin = Rf = 10 MΩ, a current negligible against the 4 µA output "
        "stage). An end not reached within the sweep is reported as the sweep limit.",
        f"- **Tail-current criterion**: the tail current source of the first copy delivers at least "
        f"{TAIL_CURRENT_MIN_FRAC * 100:g} % of its saturated current (its maximum over the sweep).",
        "", "### Criteria", ""]
    lines += [f"- **{k}**: {v}" for k, v in char["criteria"].items()]
    lines += [f"- **Range ends**: between the last passing and the first failing sweep sample, at the midpoint "
              f"(half a step: 2.5 mV for the input range, 5 mV for the swing). An end at a sweep limit is "
              "reported as \"sweep limit\", not as a found end; a tap outside the range as \"tap outside\".", "",
              "### Comparison with the DR-0001 allocations", "",
              f"- **Supply current** (DR-0001 §5.2: {al['iq_alloc_ua']:g} µA for the error amplifier *and* its "
              f"compensation buffer, graded at 27 and 125 °C, −40 °C report-only): the amplifier alone draws "
              f"{_fmt(al['isupply_ua']['max'])} µA at its worst graded point ({al['isupply_ua']['max_at']}), leaving "
              f"{_fmt(al['isupply_ua']['left_for_buffer_ua'])} µA of the allocation for a compensation buffer; "
              f"at −40 °C it draws up to {_fmt(al['isupply_ua']['report_only_max'])} µA "
              f"({al['isupply_ua']['report_only_max_at']}), not graded.",
              f"- **Input range** (DR-0001 §5.1: the input common-mode range must include the {TAP_V:g} V tap): "
              + _tap_summary(al, pts),
              f"- **Offset** (DR-0001 §5.1: 3σ ≤ {OFFSET_3S_ALLOC_MV:g} mV): graded in the mismatch record "
              "(`sim/error_amp_offset/records/`), not here; the systematic offset of this bench at each point "
              "is the grid's `vos_mv`.",
              "", "### Grid", "",
              "| Point | I supply (µA) | Vos (mV) | A0 (dB) | f_p1 (Hz) | GBW (MHz) | PM (°) | Gain @200k (dB) | "
              "Phase @200k (°) | Swing (V) | Input range (V) | Tail I at tap | Verdict |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in record["points"]:
        m = r["measurements"]
        cid = r["corner_id"]
        checks = pts.get(cid, {}).get("checks", {})
        verdict = ("pass" if all(c["pass"] for c in checks.values()) else "fail") if r["status"] == "ok" else r["status"]
        lines.append(
            f"| {r['corner']} {r['temp_c']:g} °C {r['vdd']:.2f} V | {_fmt(m.get('isupply_ua'))} | {_fmt(m.get('vos_mv'))} | "
            f"{_fmt(m.get('a0_db'))} | {_fmt(m.get('fp1_hz'))} | {_fmt(None if m.get('gbw_hz') is None else m['gbw_hz'] / 1e6)} | "
            f"{_fmt(m.get('pm_deg'))} | {_fmt(m.get('gain_at_200k_db'))} | {_fmt(m.get('phase_at_200k_deg'))} | "
            f"{_range(m.get('swing_lo_v'), m.get('swing_hi_v'))} | "
            f"{_icmr_range(m, checks.get('icmr_includes_tap', {}).get('value'))} | "
            f"{_fmt(None if m.get('tail_frac_at_tap') is None else 100.0 * m['tail_frac_at_tap'])} % | {verdict} |")
    lines += ["", "### The input range at the axis extremes", "",
              "The CMRR-only range, the tail current at the tap and the 30 / 50 dB sensitivity band, beside the "
              "reported range, at the nominal point, the cold low-supply corners and the hot corners:", "",
              "| Point | Reported range (V) | CMRR-only range (V) | 30 dB band (V) | 50 dB band (V) | CMRR at tap (dB) | "
              "Tail I at tap | Tail VSD at tap (V) |",
              "|---|---|---|---|---|---|---|---|"]
    for cid in sorted(pts):
        if not (cid.endswith("_27c_1.80v") or cid.endswith("-40c_1.71v") or cid.endswith("125c_1.71v")
                or cid.endswith("125c_1.89v")):
            continue
        m = next((r["measurements"] for r in record["points"] if r["corner_id"] == cid), {})
        lines.append(f"| {cid} | {_range(m.get('icmr_lo_v'), m.get('icmr_hi_v'))} | "
                     f"{_range(m.get('icmr_cmrr_lo_v'), m.get('icmr_cmrr_hi_v'))} | "
                     f"{_range(m.get('icmr_lo_30db_v'), m.get('icmr_hi_30db_v'))} | "
                     f"{_range(m.get('icmr_lo_50db_v'), m.get('icmr_hi_50db_v'))} | {_fmt(m.get('cmrr_at_tap_db'))} | "
                     f"{_fmt(None if m.get('tail_frac_at_tap') is None else 100.0 * m['tail_frac_at_tap'])} % | "
                     f"{_fmt(m.get('tail_vsd_at_tap_v'))} |")
    lines += ["", "### The output swing at the axis extremes", "",
              "The tracking-slope range (reported), the span over which both output devices are in saturation and "
              "the span over which the output reaches the commanded level within "
              f"{REG_ERR_V * 1e3:g} mV:", "",
              "| Point | Tracking slope (V) | Output devices saturated (V) | Regulating (V) |", "|---|---|---|---|"]
    for cid in sorted(pts):
        if not (cid.endswith("_27c_1.80v") or cid.endswith("-40c_1.71v") or cid.endswith("125c_1.89v")):
            continue
        m = next((r["measurements"] for r in record["points"] if r["corner_id"] == cid), {})
        lines.append(f"| {cid} | {_range(m.get('swing_lo_v'), m.get('swing_hi_v'))} | "
                     f"{_range(m.get('swing_sat_lo_v'), m.get('swing_sat_hi_v'))} | "
                     f"{_range(m.get('swing_reg_lo_v'), m.get('swing_reg_hi_v'))} |")
    lines += ["", "### Findings", ""]
    lines += [f"- {cid}: " + ", ".join(f"{n} = {_fmt(c['value'])} ({c['reason']})" for n, c in pt["checks"].items()
                                        if not c["pass"])
              for cid, pt in pts.items() if any(not c["pass"] for c in pt["checks"].values())] or [
        "- Every graded row is within its allocation at every point."]
    lines.append("")
    return "\n".join(lines)


def _tap_summary(al: dict, pts: dict) -> str:
    parts = []
    if al["icmr_hi_v"]["min"] is None:
        parts.append("no point found an upper limit below the sweep's end (1.3 V)")
    else:
        parts.append(f"the lowest upper limit over the grid is {_fmt(al['icmr_hi_v']['min'])} V, a margin of "
                     f"{_fmt(al['tap_margin_hi_v'])} V above the tap (negative: below it)")
    if al["icmr_lo_v"]["max"] is None:
        parts.append("no lower limit was found within the sweep (below 0.2 V) at any point")
    else:
        parts.append(f"the tap sits {_fmt(al['tap_margin_lo_v'])} V above the highest lower limit "
                     f"({_fmt(al['icmr_lo_v']['max'])} V)")
    outside = [cid for cid, pt in pts.items() if pt["checks"]["icmr_includes_tap"]["value"] == 0.0]
    if outside:
        parts.append(f"and the tap is **outside** the range at {len(outside)} of {len(pts)} points: "
                     f"{', '.join(outside)} (the criterion fails at the tap there)")
    else:
        parts.append("and inside the range at every point")
    return "; ".join(parts) + "."


def _icmr_range(m: dict, includes) -> str:
    if includes == 0.0:
        return f"tap outside ({_range(m.get('icmr_lo_v'), m.get('icmr_hi_v'))})"
    return _range(m.get("icmr_lo_v"), m.get("icmr_hi_v"))


def _range(lo, hi) -> str:
    if lo is None and hi is None:
        return "n/a"
    return f"{_lo(lo)}, {_hi(hi)}"


def _lo(v) -> str:
    return "sweep limit" if v is None else f"{v:.3f}"


def _hi(v) -> str:
    return "sweep limit" if v is None else f"{v:.3f}"


def mc_points(n: int, seed0: int) -> list[tuple[str, Corner, int]]:
    """The mismatch run's units: ``(id, corner, seed)`` for the enabled draws
    (``tt_mm``) and the same seeds with mismatch off (``tt``)."""
    enabled = resolve_corners([MC_CORNER])
    control = resolve_corners(["tt"])
    return ([(f"mm_{seed}", enabled[0], seed) for seed in range(seed0, seed0 + n)]
            + [(f"ctrl_{seed}", control[0], seed) for seed in range(seed0, seed0 + n)])


def mc_statistics(values: list[float]) -> dict:
    """N, mean, sample standard deviation (N − 1, spec §0.5), 3σ, |mean| + 3σ,
    min and max of one cohort, in volts."""
    n = len(values)
    if n < 2:
        return {"n": n, "mean_v": None, "s_v": None, "s3_v": None, "abs_mean_plus_s3_v": None,
                "min_v": min(values) if values else None, "max_v": max(values) if values else None}
    mean = statistics.fmean(values)
    s = statistics.stdev(values)
    return {"n": n, "mean_v": mean, "s_v": s, "s3_v": 3.0 * s, "abs_mean_plus_s3_v": abs(mean) + 3.0 * s,
            "min_v": min(values), "max_v": max(values)}


def mc_checks(enabled: list[float], control: list[float], n: int) -> dict[str, dict]:
    """The offset record's graded rows: the allocation, both cohorts complete,
    the enabled draws distinguishable and the disabled control repeatable."""
    stats = mc_statistics(enabled)
    checks = {
        "offset_s3_mv": {"value": None if stats["s3_v"] is None else stats["s3_v"] * 1e3, "max": OFFSET_3S_ALLOC_MV,
                         "alloc": f"DR-0001 5.1: 3 sigma <= {OFFSET_3S_ALLOC_MV:g} mV"},
        "cohort_n": {"value": float(len(enabled)), "min": float(max(n, 300)), "alloc": "spec 0.5: N >= 300 per cell"},
        "control_n": {"value": float(len(control)), "min": float(max(n, 300)),
                      "alloc": "every seed has its mismatch-off control"},
        "enabled_distinct": {"value": float(len(set(enabled))), "min": float(math.ceil(MC_MIN_DISTINCT_FRAC * n)),
                             "alloc": "the enabled draws differ: mismatch is on"},
        "control_spread_v": {"value": (max(control) - min(control)) if control else None,
                             "max": CONTROL_SPREAD_MAX_V, "alloc": "the same-seed mismatch-off control shows no spread"},
    }
    for name, row in checks.items():
        v = row["value"]
        ok = isinstance(v, float) and math.isfinite(v)
        if ok and "max" in row and v > row["max"]:
            ok = False
        if ok and "min" in row and v < row["min"]:
            ok = False
        row["pass"] = ok
        row["reason"] = None if ok else (f"{name} = {v!r} against {row['alloc']}")
    return checks


def mc_deck(tb, pdk: Pdk, corner: Corner, seed: int, temp_c: float, vdd: float,
            dut: Path | None = None) -> str:
    """One draw's deck: the operating point of the same bench at the mismatch
    cell, seeded with ``.option rndseed`` ahead of the circuit so every
    AGAUSS term in the library's device models draws from that seed."""
    point = PvtPoint(corner=corner, temp_c=temp_c, vdd=vdd)
    text = compose_deck_text(tb, pdk, point, dut)
    return text.replace("\n.temp ", f"\n.option rndseed={seed}\n.temp ", 1)


def run_offset_mc(
    *,
    backend: str = "batch",
    n: int = MC_N,
    seed0: int = MC_SEED0,
    workdir: str | Path | None = None,
    allow_toolchain_drift: bool = False,
    require_pdk: bool = False,
    capacity_wait_s: int = 600,
    out=None,
) -> int:
    """Run the offset mismatch cell and its same-seed control, write the record.

    Exit 0: the record is written, the control shows no spread and 3σ is
    within the DR-0001 allocation. Exit 1: a miss or an incomplete cohort;
    2: a bad bench or selection; 3: toolchain drift.
    """
    out = out if out is not None else sys.stdout
    if n < 300:
        print("error: the offset mismatch cell needs N >= 300 (spec 0.5)", file=sys.stderr)
        return 2
    if backend != "batch":
        print(f"error: unknown backend {backend!r}; the mismatch cell runs on the fleet (backend batch) only",
              file=sys.stderr)
        return 2
    try:
        tb = load_mc_bench()
        dut_bytes = DESIGN_NETLIST.read_bytes()
        devices = design_devices(dut_bytes.decode())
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
    missing = buck.missing_corner_sections(pdk.model_lib.read_text(), [MC_CORNER, "tt"])
    if missing:
        print(f"error: {pdk.model_lib} declares no .lib section(s) {', '.join(missing)}; nothing simulated.",
              file=sys.stderr)
        return 1
    units = mc_points(n, seed0)
    started = _dt.datetime.now(_dt.timezone.utc)
    git = git_provenance(SIM_DIR.parent)
    parent = Path(workdir) if workdir else tb.experiment_dir / "_build"
    parent.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp(prefix="offset-mc-", dir=parent))
    record_id, bundle = reserve_record_id(SIM_DIR.parent, tb.experiment_dir, started, git)
    freeze(tb, bundle / "frozen")
    dut = bundle / "design_error_amp.spice"
    dut.write_bytes(dut_bytes)
    print(f"PDK: {pdk.variant} ({pdk.version}) via {pdk.source}; models {pdk.model_lib}", file=out)
    print(f"ngspice: {ngspice}; toolchain pins {'conform' if toolchain['conforms'] else 'DRIFTED (allowed)'}",
          file=out)
    print(f"cell: {MC_CORNER} {MC_TEMP_C:g} C {MC_VDD_V:g} V, vcm {tb.params['vcm']:g} V; N = {n} draws, "
          f"seeds {seed0}-{seed0 + n - 1}, and the same seeds with mismatch off (tt); backend {backend}",
          file=out)
    print(f"scratch workspace: {workspace}; evidence bundle: {bundle}", file=out)

    if backend == "local":
        print("error: the mismatch cell is a grid of 2N decks and runs on the fleet only (backend batch)",
              file=sys.stderr)
        mark_incomplete(bundle, "local backend refused for the mismatch grid")
        return 2
    else:
        try:
            samples, failures, report = _mc_batch(tb, pdk, units, bundle, workspace, capacity_wait_s, dut)
        except BenchError as exc:
            mark_incomplete(bundle, f"batch submit failed: {exc}")
            print(f"error: {exc}", file=sys.stderr)
            return 1
        drifts = batch_toolchain(report, toolchain_mod.load_pins(SIM_DIR))
        if drifts and not allow_toolchain_drift:
            mark_incomplete(bundle, "fleet toolchain drift: " + toolchain_mod.format_drifts(drifts))
            print(toolchain_mod.format_drifts(drifts), file=sys.stderr)
            return 3
        remote = (report.get("environment") or {}).get("remote") or {}
        print(f"fleet: job {remote.get('job_id')} on {remote.get('instance_type')}; report status {report.get('status')}",
              file=out)
        worker = remote.get("worker_environment") or {}
        tb.evidence.extra["fleet_job"] = (
            f"klt sim decks job {remote.get('job_id')} on {remote.get('instance_type')}; worker PDK stamp "
            f"{(worker.get('pdk') or {}).get('stamp_text')} ({(worker.get('pdk_stamp_comparison') or {}).get('status')}, "
            f"required), report klt-sim-report.json in the bundle")

    enabled = [samples[f"mm_{s}"]["vos_v"] for s in range(seed0, seed0 + n) if "vos_v" in samples.get(f"mm_{s}", {})]
    control = [samples[f"ctrl_{s}"]["vos_v"] for s in range(seed0, seed0 + n) if "vos_v" in samples.get(f"ctrl_{s}", {})]
    stats = mc_statistics(enabled)
    ctrl = mc_statistics(control)
    ctrl["spread_v"] = (max(control) - min(control)) if control else None
    checks = mc_checks(enabled, control, n)
    wall = (_dt.datetime.now(_dt.timezone.utc) - started).total_seconds()
    record = {
        "record_id": record_id, "experiment": tb.experiment,
        "status": "characterized" if all(c["pass"] for c in checks.values()) and not failures else "fail",
        "started_utc": started.isoformat(), "wall_seconds": round(wall, 2), "claim": tb.claim,
        "testbench": tb.provenance(), "environment": {"ngspice": ngspice, "pdk": pdk.provenance(), "git": git,
                                                        "toolchain": toolchain, "backend": backend,
                                                        "evidence": tb.evidence.as_dict()},
        "design_netlist": str(DESIGN_NETLIST.relative_to(SIM_DIR.parent)),
        "design_sha256": hashlib.sha256(dut_bytes).hexdigest(),
        "cell": {"section": MC_CORNER, "control_section": "tt", "temp_c": MC_TEMP_C, "vdd": MC_VDD_V,
                 "vcm_v": tb.params["vcm"], "n_requested": n, "seeds": [seed0, seed0 + n - 1], "seed0": seed0},
        "enabled": stats, "control": ctrl, "checks": checks, "failures": failures,
        "samples": {"enabled": enabled, "control": control},
        "devices": devices, "evidence_dir": f"corners/{record_id}",
    }
    rc = _write_record(record, tb.experiment_dir, bundle, render_offset_mc)
    (bundle / "samples.json").write_text(json.dumps(record["samples"], indent=1) + "\n")
    if rc is None:
        return 1
    finalize_bundle(bundle)
    return rc


def _mc_batch(tb, pdk, units, bundle, workspace, capacity_wait_s: int, dut: Path):
    deck_dir = workspace / "decks"
    deck_dir.mkdir(parents=True, exist_ok=True)
    design_name = "design_error_amp.spice"
    fragment_name = tb.include_path.name
    shutil.copyfile(dut, deck_dir / design_name)
    if deck_dir / fragment_name != tb.include_path:
        shutil.copyfile(tb.include_path, deck_dir / fragment_name)
    names = {str(dut.resolve()): design_name, str(tb.include_path.resolve()): fragment_name}
    decks, decks_by_id = [], {}
    for unit_id, corner, seed in units:
        text = _batch_deck(mc_deck(tb, pdk, corner, seed, MC_TEMP_C, MC_VDD_V, dut), pdk, names)
        name = f"{unit_id}.spice"
        (deck_dir / name).write_text(text)
        decks.append({"id": unit_id, "deck": f"decks/{name}", "outputs": [], "timeout_s": max(1, 3480 // len(units))})
        decks_by_id[unit_id] = text
    request = {"backend": "batch", "models": {"pdk": pdk.variant}, "decks": decks,
               "options": {"ngspice_init": list(NGSPICE_INIT), "require_pdk_match": True},
               "batch": {"capacity_wait_s": int(capacity_wait_s)}}
    request_path = workspace / "offset-mc.request.json"
    request_path.write_text(json.dumps(request, indent=2) + "\n")
    outdir = workspace / "klt-sim"
    report_path = bundle / "klt-sim-report.json"
    proc = subprocess.run(["klt", "sim", str(request_path), "--backend", "batch", "--format", "json",
                           "--wait-for-capacity", str(capacity_wait_s), "-o", str(outdir), "--report-out", str(report_path)],
                          capture_output=True, text=True, check=False)
    transcript = proc.stdout + "\n" + proc.stderr
    if proc.returncode not in (0, 3, 4):
        raise BenchError(f"klt sim exited {proc.returncode} without a report:\n{transcript.strip()[-4000:]}")
    report = json.loads(proc.stdout)
    samples: dict[str, dict[str, float]] = {}
    failures: list[str] = []
    for unit in report.get("units", []):
        unit_id = unit["id"]
        unit_dir = outdir / unit_id
        log = ""
        for stream in ("stdout", "stderr"):
            if unit.get(stream) and (unit_dir / Path(unit[stream]).name).is_file():
                log += (unit_dir / Path(unit[stream]).name).read_text(errors="replace") + "\n"
        (bundle / f"{unit_id}.log").write_text(log or f"klt sim unit {unit_id}: {unit['status']}\n")
        (bundle / f"{unit_id}.spice").write_text(decks_by_id[unit_id])
        meas = parse_measurements(log)
        if unit["status"] != "pass" or "vos_v" not in meas:
            failures.append(unit_id)
        samples[unit_id] = meas
    for unit_id, _, _ in units:
        samples.setdefault(unit_id, {})
        if unit_id not in samples or not samples[unit_id]:
            if unit_id not in failures:
                failures.append(unit_id)
    return samples, failures, report


def render_offset_mc(record: dict) -> str:
    """The offset mismatch record: the cell, the cohort, the statistics, the
    control and the comparison with the allocation."""
    env, cell, en, ct, checks = (record[k] for k in ("environment", "cell", "enabled", "control", "checks"))
    lines = [f"# {record['record_id']}", "",
             f"**Status**: {record['status']}",
             f"**Experiment**: {record['experiment']}",
             f"**Started (UTC)**: {record['started_utc']}",
             f"**Wall time**: {record['wall_seconds']}s", "",
             f"**Claim**: {record['claim'] or '(none stated)'}", "",
             "## Input provenance", "",
             f"- **Design netlist**: `{record['design_netlist']}` sha256 `{record['design_sha256']}` (copy in the bundle)",
             f"- **Manifest SHA-256**: `{record['testbench']['manifest_sha256']}`",
             f"- **Netlist fragment SHA-256**: `{record['testbench']['netlist_sha256']}`",
             f"- **Retained manifest**: `{record['testbench'].get('frozen_manifest')}`",
             f"- **Retained netlist fragment**: `{record['testbench'].get('frozen_netlist')}`",
             f"- **git**: {env['git'].get('short')} on {env['git'].get('branch')}" + (" (dirty)" if env["git"].get("dirty") else ""),
             f"- **ngspice**: {env['ngspice']}",
             f"- **PDK**: {env['pdk'].get('name')} {env['pdk'].get('variant')} ({env['pdk'].get('version')}, via {env['pdk'].get('discovered_via')})",
             f"- **Backend**: {record['environment']['backend']}",
             ]
    for key, value in (record["environment"]["evidence"].get("extra") or {}).items():
        lines.append(f"- **{key}**: {value}")
    lines += ["", "## Cell", "",
              f"- **Library section**: `{cell['section']}` (`mc_mm_switch = 1`: per-instance local mismatch on "
              "the threshold voltage of every MOSFET and the MIM capacitance), control `{}` (`mc_mm_switch = 0`).".format(cell['control_section']),
              f"- **Condition**: {cell['temp_c']:g} °C, VDDC {cell['vdd']:g} V, both inputs at {cell['vcm_v']:g} V "
              "common mode (the unity-gain-feedback bench of `sim/error_amp/`), operating point only.",
              f"- **Cohort**: N = {cell['n_requested']} requested draws, seeds {cell['seeds'][0]}–{cell['seeds'][1]} "
              f"(`.option rndseed`, one deck per draw); the same seeds with mismatch off are the control.",
              f"- **Measured**: v(OUT) − v(INP), the input-referred offset of the buffer, in volts.",
              "", "## Result", ""]
    if record["status"] == "characterized":
        lines.append("**CHARACTERIZED** — both cohorts are complete, the enabled draws differ, the control shows no "
                     "spread and 3σ is within the allocation.")
    else:
        lines.append("**FAIL**")
    for name, row in checks.items():
        lines.append(f"- {name} = {_mv(name, row['value'])} — {'pass' if row['pass'] else 'FAIL'} ({row['alloc']})")
    lines += ["", "### Statistics (volts)", "",
              "| Quantity | Enabled (`tt_mm`) | Control (`tt`, same seeds) |", "|---|---|---|",
              f"| N completed | {en['n']} | {ct['n']} |",
              f"| Mean | {_sci(en['mean_v'])} | {_sci(ct['mean_v'])} |",
              f"| Sample s (N − 1) | {_sci(en['s_v'])} | {_sci(ct['s_v'])} |",
              f"| 3s | {_sci(en['s3_v'])} | {_sci(ct['s3_v'])} |",
              f"| |mean| + 3s | {_sci(en['abs_mean_plus_s3_v'])} | {_sci(ct['abs_mean_plus_s3_v'])} |",
              f"| Min | {_sci(en['min_v'])} | {_sci(ct['min_v'])} |",
              f"| Max | {_sci(en['max_v'])} | {_sci(ct['max_v'])} |",
              f"| Max − min | {_sci(None if en['min_v'] is None else en['max_v'] - en['min_v'])} | {_sci(ct['spread_v'])} |",
              "", "### Comparison with DR-0001 §5.1", "",
              _s3_text(en, checks["offset_s3_mv"]["pass"]),
              f"- |mean| + 3s = {_mv('x', en['abs_mean_plus_s3_v'])}. This is the figure a closed loop sees at "
              "this cell: the systematic offset of the topology (the sample mean, "
              f"{_mv('x', en['mean_v'])}) in the same direction as the spread. "
              + ("It is within the allocation too." if (en['abs_mean_plus_s3_v'] or 1.0) <= OFFSET_3S_ALLOC_MV / 1e3
                 else "**It exceeds the allocation**: the spread alone fits, the systematic offset does not leave "
                      "room for it."),
              "", "### Reading the result", "",
              "- σ denotes the sample standard deviation s of the declared cohort (spec §0.5); the ±3s endpoints "
              "describe that cohort. The estimate of s has a relative standard error of about 1/√(2N) ≈ "
              f"{100 / math.sqrt(2 * max(en['n'], 2)):.0f} %.",
              "- The library's mismatch is on Vth0 only (`sw_mm_vth0`, per device, as A/√(WL) with "
              "A = 3.356 mV·µm for nfet_01v8 and 5.856 mV·µm for pfet_01v8 in `models_global.spice`); "
              "the mobility and oxide terms are commented out in the pinned models, so no current-factor "
              "mismatch is drawn.",
              "- Every sample's deck and log is in the bundle; `samples.json` lists both cohorts in seed order.",
              ""]
    if record["failures"]:
        lines += ["### Units without a result", ""] + [f"- {u}" for u in record["failures"]] + [""]
    lines += ["## Raw evidence", "",
              f"Per-draw decks and logs, relative to `sim/{record['experiment']}/`: `{record['evidence_dir']}/`", ""]
    return "\n".join(lines)


def _s3_text(en: dict, passed: bool) -> str:
    """The 3s sentence: the measured value, the allocation and the sampling
    uncertainty of s itself (a relative standard error of about 1/sqrt(2N))."""
    if en["s3_v"] is None:
        return "- 3s = n/a against the allocation."
    s3_mv, n = en["s3_v"] * 1e3, max(en["n"], 2)
    rse = 100.0 / math.sqrt(2.0 * n)
    margin = 100.0 * (OFFSET_3S_ALLOC_MV - s3_mv) / OFFSET_3S_ALLOC_MV
    if passed and margin < rse:
        verdict = (f"within the allocation by {margin:.0f} %, which is {'less' if margin < rse else 'no more'} than the "
                   f"±{rse:.0f} % standard error of s itself: not met with margin")
    elif passed:
        verdict = f"within the allocation by {margin:.0f} % (the standard error of s is about {rse:.0f} %)"
    else:
        verdict = f"**a miss** by {-margin:.0f} %"
    return (f"- 3s = {s3_mv:.4f} mV against the allocation {OFFSET_3S_ALLOC_MV:g} mV (σ ≤ "
            f"{OFFSET_3S_ALLOC_MV / 3:g} mV; s = {s3_mv / 3:.4f} mV): {verdict}.")


def _mv(name, value) -> str:
    """A check row's value: ``offset_s3_mv`` is already in mV, ``cohort_n`` a
    count, ``control_spread_v`` volts; every other name is volts to mV."""
    if value is None:
        return "n/a"
    if name in ("cohort_n", "control_n", "enabled_distinct"):
        return f"{value:g}"
    if name == "offset_s3_mv":
        return f"{value:.4f} mV"
    if name == "control_spread_v":
        return f"{value:.3e} V"
    return f"{value * 1e3:.4f} mV"


def _sci(value) -> str:
    return "n/a" if value is None else f"{value:.6e}"
