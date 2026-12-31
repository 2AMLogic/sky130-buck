"""Oscillator and PWM ramp characterization (sim/oscillator/, issue #42).

BLOCK-SPECIFIC EXTENSION of the generic core (README.md, "Extension
points"). The committed ``design/oscillator/oscillator.spice`` is the DUT;
this module composes one cold-start transient deck per case, runs them on the
batch fleet (``klt sim`` ``decks`` requests) or locally for a single probe,
reduces the waveforms and writes an append-only characterization record.

Every deck starts from zero supply and zero circuit state (``uic``), ramps
VDDC and VIN together, and is measured over the settled end of the run, so
each grid point is also its own cold-start test.

Two fleet jobs, because the second depends on the first:

1. ``codes``: the 32 trim codes at each of the five process sections
   (27 degC, VIN 3.3 V) and two deliberate faults on scratch netlists.
2. ``grid``: the 60 C-full points at each section's selected code, a VDDC
   sensitivity set, and time-step refinements.

Nothing here grades a spec row: ``FSW`` and ``TRIM-F`` stay Proposed.
"""

from __future__ import annotations

import datetime as _dt
import gzip
import hashlib
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from pathlib import Path

from . import buck
from . import toolchain as toolchain_mod
from .powerstage import NGSPICE_INIT, batch_environment
from .report import finalize_bundle, git_provenance, mark_incomplete, reserve_record_id

SIM_DIR = Path(__file__).resolve().parent.parent
EXPERIMENT_DIR = SIM_DIR / "oscillator"
DESIGN_NETLIST = SIM_DIR.parent / "design" / "oscillator" / "oscillator.spice"

SECTIONS = ("tt", "ss", "ff", "sf", "fs")
TEMPERATURES_C = (-40.0, 27.0, 125.0)
VIN_V = (3.0, 3.3, 5.0, 5.5)
VDDC_V = 1.8
CODES = tuple(range(32))

F_TARGET_HZ = 2.0e6
SPAN_LO_HZ, SPAN_HI_HZ = 1.40e6, 2.60e6
GAP_MAX_HZ = 40e3
#: DR-0001 section 5.3, percent of 2.0 MHz.
ALLOC_PCT = {"quantisation": 2.0, "temperature": 8.0, "supply": 4.0, "total": 15.0}
ALLOC_IQ_UA = 5.0
KFF_MODEL = 0.1

#: Bench: supply ramp, run length, step and the settled window.
T_RAMP_S = 2e-6
T_STOP_S = 10e-6
#: Maximum simulator time step. At 1 ns and 0.25 ns the trapezoidal integrator
#: rings on the series-stack nodes of the logic gates and reports terminal
#: excursions that disappear at 0.1 and 0.05 ns; the frequency does not move.
T_STEP_S = 0.1e-9
#: The trim sweep and faults measure frequency and function only, so they run
#: at a coarser step and their terminal extremes are not graded.
T_STEP_SWEEP_S = 0.25e-9
T_STEP_REFINE_S = 0.05e-9
#: Grid the four waveform vectors are interpolated to before they are written.
T_PRINT_S = 0.5e-9
T_WINDOW_S = 6e-6
T_START_TIMEOUT_S = 8e-6
SETTLE_TOL = 0.01
CLK_MID_V = 0.9
C_CLK_F, C_RAMP_F = 20e-15, 50e-15
RESET_LEVEL = 0.05

#: spec section 0.6 windows, (lo, hi) for VDS, VGS, VBS.
WINDOWS = {
    "nfet_g5v0d10v5": {"vds": (0.0, 11.0), "vgs": (0.0, 5.5), "vbs": (-5.5, 0.0)},
    "pfet_g5v0d10v5": {"vds": (-11.0, 0.0), "vgs": (-5.5, 0.0), "vbs": (0.0, 5.5)},
    "nfet_01v8": {"vds": (0.0, 1.95), "vgs": (0.0, 1.95), "vbs": (-1.95, 0.30)},
    "pfet_01v8": {"vds": (-1.95, 0.0), "vgs": (-1.95, 0.0), "vbs": (-0.10, 1.95)},
}
TERMINAL_PINS = {"vds": "d", "vgs": "g", "vbs": "b"}
#: Devices whose terminals touch the VIN domain.
VIN_DEVICES = ("XMRR",)

#: Scratch-netlist faults: (name, original card prefix, replacement, assertion
#: that must fail).
FAULTS = (
    ("no_discharge", "XMDIS CT DIS ", "XMDIS CT VGND ", "startup_sustained"),
    ("no_ramp_reset", "XMRR RAMP RST ", "XMRR RAMP VGND ", "ramp_reset"),
)

_MOS_RE = re.compile(
    r"^(?P<name>X\S+)\s+(?P<d>\S+)\s+(?P<g>\S+)\s+(?P<s>\S+)\s+(?P<b>\S+)\s+"
    r"sky130_fd_pr__(?P<model>[np]fet_\S+)\s"
)
_PORTS = {"vddc": "vddc", "vin": "vin", "vgnd": "0", "clk": "clk", "ramp": "ramp",
          "b0": "b0", "b1": "b1", "b2": "b2", "b3": "b3", "b4": "b4"}


class BenchError(ValueError):
    """The bench, the design netlist or a fleet job cannot be used."""


# ------------------------------------------------------------------ decks ---

def mos_devices(netlist: str) -> list[dict]:
    """Every MOSFET card of the design netlist: name, model and d/g/s/b."""
    out = []
    for line in netlist.splitlines():
        m = _MOS_RE.match(line)
        if m:
            out.append(m.groupdict())
    if not out:
        raise BenchError("design netlist has no MOSFET cards")
    for dev in out:
        if dev["model"] not in WINDOWS:
            raise BenchError(f"{dev['name']}: no terminal window for {dev['model']}")
    return out


def _node(name: str) -> str:
    low = name.lower()
    return _PORTS.get(low, f"x1.{low}")


def _diff(a: str, b: str) -> str:
    va = "0" if a == "0" else f"v({a})"
    vb = "0" if b == "0" else f"v({b})"
    return f"{va}-{vb}"


def terminal_commands(devices: list[dict]) -> list[str]:
    """Control-block lines printing each device pair's signed min and max."""
    lines = []
    for i, dev in enumerate(devices):
        nodes = {k: _node(dev[k]) for k in "dgsb"}
        for pair, pin in TERMINAL_PINS.items():
            if nodes[pin] == nodes["s"]:
                continue  # tied terminals: identically zero
            tag = f"t{i}_{pair}"
            lines += [f"let w = {_diff(nodes[pin], nodes['s'])}", f"let m_{tag}_min = vecmin(w)",
                      f"let m_{tag}_max = vecmax(w)", f"print m_{tag}_min m_{tag}_max"]
    return lines


def case_netlist_name(case: dict) -> str:
    return f"oscillator_{case['fault']}.spice" if case["fault"] else "oscillator.spice"


def compose(case: dict, netlists: dict[str, str], lib: str) -> str:
    """One cold-start transient deck."""
    netlist_name = case_netlist_name(case)
    devices = mos_devices(netlists[netlist_name])
    code, vin, vddc = case["code"], case["vin"], case["vddc"]
    ramp = f"{T_RAMP_S:g}"
    bits = [f"VB{i} b{i} 0 PWL(0 0 {ramp} {vddc * ((code >> i) & 1):g})" for i in range(5)]
    lines = [
        f"* oscillator {case['id']} -- GENERATED by sim/harness/oscillator.py",
        f'.lib "{lib}" {case["section"]}',
        f".temp {case['temp']:g}",
        f'.include "{netlist_name}"',
        f"VD vddc 0 PWL(0 0 {ramp} {vddc:g})",
        f"VI vin 0 PWL(0 0 {ramp} {vin:g})",
        *bits,
        "X1 vddc vin 0 clk ramp b0 b1 b2 b3 b4 oscillator",
        f"Cclk clk 0 {C_CLK_F:g}",
        f"Cramp ramp 0 {C_RAMP_F:g}",
        f".tran {T_PRINT_S:g} {T_STOP_S:g} 0 {case['step']:g} uic",
        ".control",
        "set num_threads=1",
        "run",
        # Terminal extremes first, on the simulator's own time points.
        *terminal_commands(devices),
        "linearize v(clk) v(ramp) i(vd) i(vi)",
        "wrdata wave.txt v(clk) v(ramp) i(vd) i(vi)",
        ".endc",
        ".end",
    ]
    return "\n".join(lines) + "\n"


def case(kind: str, section: str, temp: float, vin: float, code: int, *, vddc: float = VDDC_V,
         step: float = T_STEP_S, fault: str = "") -> dict:
    tag = f"{kind}_{section}_{temp:g}c_{vin:g}v_{vddc:g}d_k{code:02d}_{step * 1e12:.0f}ps"
    if fault:
        tag += f"_{fault}"
    return {"id": tag.replace("-", "m").replace(".", "p"), "kind": kind, "section": section,
            "temp": temp, "vin": vin, "vddc": vddc, "code": code, "step": step, "fault": fault}


def code_cases(nominal_code: int = 16) -> list[dict]:
    cases = [case("code", s, 27.0, 3.3, k, step=T_STEP_SWEEP_S) for s in SECTIONS for k in CODES]
    cases += [case("fault", "tt", 27.0, 3.3, nominal_code, step=T_STEP_SWEEP_S, fault=f[0]) for f in FAULTS]
    return cases


def refinement_codes(selected: int) -> range:
    """The selected code and its available numeric neighbours."""
    return range(max(selected - 1, CODES[0]), min(selected + 1, CODES[-1]) + 1)


def grid_cases(selected: dict[str, int]) -> list[dict]:
    cases = [case("grid", s, t, v, selected[s]) for s in SECTIONS for t in TEMPERATURES_C for v in VIN_V]
    cases += [case("vddc", s, t, 3.3, selected[s], vddc=d)
              for s in SECTIONS for t in TEMPERATURES_C for d in (1.71, 1.89)]
    cases += [case("refine", s, 27.0, 3.3, k, step=T_STEP_REFINE_S)
              for s in SECTIONS for k in refinement_codes(selected[s])]
    cases.append(case("refine", "tt", 27.0, 3.3, selected["tt"], step=0.025e-9))
    return cases


# ------------------------------------------------------------- reduction ---

def read_wave(path: Path) -> dict[str, list[float]]:
    """``wrdata`` columns (time, value) per vector, to named lists."""
    names = ("clk", "ramp", "ivd", "ivi")
    out: dict[str, list[float]] = {n: [] for n in ("t",) + names}
    for line in path.read_text().splitlines():
        row = [float(v) for v in line.split()]
        if not row:
            continue
        if len(row) != 2 * len(names) or not all(map(math.isfinite, row)):
            raise BenchError(f"malformed or non-finite waveform row in {path.name}")
        out["t"].append(row[0])
        for i, n in enumerate(names):
            out[n].append(row[2 * i + 1])
    if len(out["t"]) < 100 or out["t"][-1] < 0.999 * T_STOP_S:
        raise BenchError(f"{path.name}: waveform is short or truncated")
    return out


def crossings(t: list[float], y: list[float], level: float, rising: bool = True) -> list[float]:
    out = []
    for i in range(len(t) - 1):
        a, b = y[i], y[i + 1]
        if (a < level <= b) if rising else (a > level >= b):
            out.append(t[i] + (level - a) / (b - a) * (t[i + 1] - t[i]))
    return out


def _interp(t: list[float], y: list[float], x: float, lo: int) -> float:
    i = lo
    while i < len(t) - 2 and t[i + 1] < x:
        i += 1
    return y[i] + (x - t[i]) / (t[i + 1] - t[i]) * (y[i + 1] - y[i])


def _mean(t: list[float], y: list[float], t0: float, t1: float) -> float:
    import bisect
    i0, i1 = bisect.bisect_right(t, t0), bisect.bisect_left(t, t1)
    ts = [t0] + t[i0:i1] + [t1]
    ys = [_interp(t, y, t0, max(i0 - 1, 0))] + y[i0:i1] + [_interp(t, y, t1, max(i1 - 1, 0))]
    return sum((ys[k] + ys[k - 1]) * (ts[k] - ts[k - 1]) for k in range(1, len(ts))) / (2 * (t1 - t0))


def startup_time(edges: list[float], period: float) -> float | None:
    """First rising edge from which every later period is within
    ``SETTLE_TOL`` of ``period``; ``None`` if the oscillation is not sustained
    to the end of the run."""
    if len(edges) < 3 or T_STOP_S - edges[-1] > (1 + SETTLE_TOL) * period:
        return None
    start = None
    for i in range(len(edges) - 2, -1, -1):
        if abs((edges[i + 1] - edges[i]) / period - 1) > SETTLE_TOL:
            break
        start = edges[i]
    return start


def measure(wave: dict[str, list[float]], vin: float) -> dict:
    """Frequency, startup, clock, ramp and supply-current figures."""
    import bisect
    t, clk, ramp = wave["t"], wave["clk"], wave["ramp"]
    edges = crossings(t, clk, CLK_MID_V)
    win = [e for e in edges if e >= T_WINDOW_S]
    out: dict = {"edges": len(edges), "f_hz": None, "checks": {
        "startup_sustained": False, "settled": False, "clock_levels": False,
        "ramp_reset": False, "ramp_swing": False}}
    if len(win) < 4:
        return out
    periods = [b - a for a, b in zip(win, win[1:])]
    period = (win[-1] - win[0]) / len(periods)
    spread = max(abs(p / period - 1) for p in periods)
    t_start = startup_time(edges, period)
    out.update(f_hz=1 / period, period_spread=spread, t_startup_s=t_start)
    out["checks"]["startup_sustained"] = t_start is not None and t_start <= T_START_TIMEOUT_S
    # A frequency is settled only if the clock also runs to the end of the trace.
    out["checks"]["settled"] = spread <= SETTLE_TOL and t_start is not None

    i0, i1 = bisect.bisect_left(t, win[0]), bisect.bisect_right(t, win[-1])
    hi, lo = max(clk[i0:i1]), min(clk[i0:i1])
    falls = crossings(t[i0:i1], clk[i0:i1], CLK_MID_V, rising=False)
    widths = [next((f - e for f in falls if f > e), None) for e in win[:-1]]
    widths = [w for w in widths if w is not None]
    out.update(clk_hi_v=hi, clk_lo_v=lo, clk_width_s=sum(widths) / len(widths) if widths else None)
    out["checks"]["clock_levels"] = hi >= 0.9 * VDDC_V and lo <= 0.1 * VDDC_V

    peaks, mins, swings, lin, resets, low, slope_t = [], [], [], [], [], [], []
    for a, b in zip(win, win[1:]):
        ja, jb = bisect.bisect_left(t, a), bisect.bisect_right(t, b)
        seg_t, seg = t[ja:jb], ramp[ja:jb]
        peak, floor = max(seg), min(seg)
        peaks.append(peak)
        mins.append(floor)
        swings.append(peak - floor)
        p = b - a
        # Linearity: 10 % .. 90 % of the period after the clock edge, against
        # the straight line through the two end samples.
        xa, xb = a + 0.1 * p, a + 0.9 * p
        ya, yb = _interp(t, ramp, xa, ja), _interp(t, ramp, xb, ja)
        slope = (yb - ya) / (xb - xa)
        dev = max(abs(ramp[k] - (ya + slope * (t[k] - xa))) for k in range(ja, jb) if xa <= t[k] <= xb)
        lin.append(dev / (peak - floor) if peak > floor else math.inf)
        slope_t.append(slope * p)
        # Reset: clock edge to the ramp first below RESET_LEVEL of the peak,
        # then the interval until it has climbed back above that level.
        level = RESET_LEVEL * peak
        down = next((k for k in range(ja, jb) if t[k] >= a and ramp[k] <= level), None)
        if down is not None:
            resets.append(t[down] - a)
            up = next((k for k in range(down, jb) if ramp[k] > level), None)
            if up is not None:
                low.append(t[up] - a)
    n = len(peaks)
    out.update(
        ramp_peak_v=sum(peaks) / n, ramp_min_v=min(mins), ramp_swing_v=sum(swings) / n,
        ramp_swing_per_vin=sum(swings) / n / vin, ramp_slope_gain=sum(slope_t) / n / vin,
        ramp_lin_err=max(lin) if all(map(math.isfinite, lin)) else None, ramp_reset_s=max(resets) if resets else None,
        ramp_low_s=max(low) if low else None,
    )
    out["checks"]["ramp_reset"] = len(resets) == n
    out["checks"]["ramp_swing"] = sum(peaks) / n >= 0.5 * KFF_MODEL * vin
    # Currents over an integer number of periods. ngspice's source current is
    # positive into the + terminal, so the draw is its negation.
    out.update(i_vddc_a=-_mean(t, wave["ivd"], win[0], win[-1]), i_vin_a=-_mean(t, wave["ivi"], win[0], win[-1]),
               avg_window_s=[win[0], win[-1]])
    return out


def terminals(measurements: dict[str, float], devices: list[dict]) -> dict:
    """Per-device signed extremes, window excursions split by direction.

    ``over`` is beyond the window in the device's rated polarity (an
    overvoltage); ``reverse`` is beyond the zero side of the window (reverse
    VDS/VGS or forward body bias), which the spec flags and leaves open.
    """
    rows, over, reverse, missing = {}, [], [], 0
    for i, dev in enumerate(devices):
        row = {}
        for pair, (lo, hi) in WINDOWS[dev["model"]].items():
            if _node(dev[TERMINAL_PINS[pair]]) == _node(dev["s"]):
                row[pair] = [0.0, 0.0]
                continue
            mn, mx = measurements.get(f"t{i}_{pair}_min"), measurements.get(f"t{i}_{pair}_max")
            # A non-finite endpoint compares false with any window: no evidence.
            if mn is None or mx is None or not (math.isfinite(mn) and math.isfinite(mx)):
                missing += 1
                continue
            row[pair] = [mn, mx]
            nfet = dev["model"].startswith("nfet")
            # Which side of the window is the rated (stress) polarity.
            rated_hi = (pair != "vbs") if nfet else (pair == "vbs")
            for value, excess, is_hi in ((mx, mx - hi, True), (mn, lo - mn, False)):
                if excess > 0:
                    entry = {"device": dev["name"], "pair": pair, "value": value, "excess_v": excess}
                    (over if is_hi == rated_hi else reverse).append(entry)
        rows[dev["name"]] = row
    return {"rows": rows, "over": over, "reverse": reverse, "missing": missing}


def settled_frequency(result: dict) -> float | None:
    """Frequency eligible for comparisons. The raw estimate stays in the result."""
    if result["status"] == "pass" and result["checks"].get("settled"):
        return result["f_hz"]
    return None


def select_codes(codes: list[dict]) -> dict:
    """Per section: the trim figures and the code closest to 2.0 MHz (lowest
    numeric code on an exact tie)."""
    out = {}
    for s in SECTIONS:
        f = {r["case"]["code"]: settled_frequency(r) for r in codes if r["case"]["section"] == s}
        missing = [k for k in CODES if f.get(k) is None]
        have = {k: v for k, v in f.items() if v is not None}
        if not have:
            raise BenchError(f"no code of section {s} has a settled frequency")
        ordered = sorted(have.values())
        gaps = [b - a for a, b in zip(ordered, ordered[1:])]
        distance = {k: abs(freq - F_TARGET_HZ) for k, freq in have.items()}
        ranked = sorted(have, key=lambda k: (distance[k], k))
        selected = ranked[0]
        runner_up = ranked[1] if len(ranked) > 1 else None
        margin = distance[runner_up] - distance[selected] if runner_up is not None else None
        out[s] = {
            "f_hz": have, "missing": missing, "f_min_hz": ordered[0], "f_max_hz": ordered[-1],
            "distinct": len(set(ordered)), "max_gap_hz": max(gaps) if gaps else None,
            "min_gap_hz": min(gaps) if gaps else None,
            "monotonic": not missing and all(have[k + 1] > have[k] for k in CODES[:-1]),
            "selected": selected, "runner_up": runner_up, "margin_hz": margin,
        }
    return out


# ------------------------------------------------------------- execution ---

def submit(cases: list[dict], netlists: dict[str, str], workspace: Path,
           name: str, capacity_wait_s: int) -> tuple[dict[str, dict], dict]:
    """One ``klt sim`` decks job; returns raw unit results and the report."""
    deck_dir = workspace / name / "decks"
    deck_dir.mkdir(parents=True, exist_ok=True)
    lib = "$PDK_ROOT/sky130A/libs.tech/combined/sky130.lib.spice"
    wanted = netlists | {f"{c['id']}.spice": compose(c, netlists, lib) for c in cases}
    collected = workspace / name / "report.json"
    if collected.is_file() and "units" in json.loads(collected.read_text()):
        # --resume: reuse a finished job only if every input is byte-identical.
        if any(not (deck_dir / f).is_file() or (deck_dir / f).read_text() != t for f, t in wanted.items()):
            raise BenchError(f"cannot resume {name}: its decks differ from this run's")
        return _collect(json.loads(collected.read_text()), deck_dir, workspace / name / "out")
    for fname, text in wanted.items():
        (deck_dir / fname).write_text(text)
    decks = [{"id": c["id"], "deck": f"decks/{c['id']}.spice", "outputs": ["wave.txt"], "timeout_s": 900}
             for c in cases]
    request = {
        "backend": "batch", "models": {"pdk": "sky130A"}, "decks": decks,
        "options": {"ngspice_init": list(NGSPICE_INIT), "require_pdk_match": True},
        "batch": {"capacity_wait_s": capacity_wait_s, "job_timeout_s": 3600},
    }
    path = workspace / name / "request.json"
    path.write_text(json.dumps(request, indent=2) + "\n")
    outdir = workspace / name / "out"
    argv = ["klt", "sim", str(path), "--backend", "batch", "--format", "json",
            "--wait-for-capacity", str(capacity_wait_s), "-o", str(outdir),
            "--report-out", str(workspace / name / "report.json")]
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    (workspace / name / "klt.stderr").write_text(proc.stderr)
    (workspace / name / "klt.stdout").write_text(proc.stdout)
    if proc.returncode not in (0, 3, 4):
        raise BenchError(f"klt sim exited {proc.returncode}:\n{(proc.stdout + proc.stderr)[-4000:]}")
    return _collect(json.loads(proc.stdout), deck_dir, outdir)


def _collect(report: dict, deck_dir: Path, outdir: Path) -> tuple[dict[str, dict], dict]:
    units = {}
    for unit in report.get("units", []):
        unit_dir = outdir / unit["id"]
        log = ""
        for stream in ("stdout", "stderr"):
            if unit.get(stream) and (unit_dir / Path(unit[stream]).name).is_file():
                log += (unit_dir / Path(unit[stream]).name).read_text(errors="replace") + "\n"
        units[unit["id"]] = {"status": unit["status"], "log": log, "wave": unit_dir / "wave.txt",
                             "deck": deck_dir / f"{unit['id']}.spice"}
    return units, report


def run_local(cases: list[dict], netlists: dict[str, str], workspace: Path,
              pdk) -> dict[str, dict]:
    units = {}
    for c in cases:
        d = workspace / c["id"]
        d.mkdir(parents=True)
        for fname, text in netlists.items():
            (d / fname).write_text(text)
        shutil.copyfile(SIM_DIR / "spiceinit", d / ".spiceinit")
        deck = d / f"{c['id']}.spice"
        deck.write_text(compose(c, netlists, str(pdk.model_lib.resolve())))
        proc = subprocess.run(["ngspice", "-b", deck.name], cwd=d, capture_output=True, text=True,
                              timeout=1800, check=False)
        units[c["id"]] = {"status": "pass" if proc.returncode == 0 else "failed",
                          "log": proc.stdout + proc.stderr, "wave": d / "wave.txt", "deck": deck}
    return units


_MEAS_RE = re.compile(r"^\s*m_(t\d+_v[dgb]s_(?:min|max))\s*=\s*(\S+)", re.MULTILINE)


def _meas_value(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return math.nan


def terminal_results(log: str, netlist: str) -> dict:
    meas = {k: _meas_value(v) for k, v in _MEAS_RE.findall(log)}
    return terminals(meas, mos_devices(netlist))


def reduce_units(cases: list[dict], units: dict[str, dict], netlists: dict[str, str]) -> list[dict]:
    results = []
    for c in cases:
        unit = units.get(c["id"])
        res: dict = {"case": c, "status": "missing", "checks": {}, "f_hz": None}
        if unit is not None:
            res["status"] = unit["status"]
            if unit["status"] == "pass":
                try:
                    res.update(measure(read_wave(unit["wave"]), c["vin"]))
                    res["terminals"] = terminal_results(unit["log"], netlists[case_netlist_name(c)])
                    if c["kind"] not in ("code", "fault"):
                        res["checks"]["terminal_overvoltage"] = (not res["terminals"]["over"]
                                                                 and not res["terminals"]["missing"])
                except (OSError, ValueError) as exc:
                    res["status"], res["error"] = "error", str(exc)
        results.append(res)
    return results


def failed_checks(res: dict) -> list[str]:
    if res["status"] != "pass":
        return ["run"]
    return sorted(k for k, ok in res["checks"].items() if not ok)


def fault_netlists(netlist: str) -> dict[str, str]:
    out = {"oscillator.spice": netlist}
    for name, old, new, _ in FAULTS:
        if netlist.count("\n" + old) != 1:
            raise BenchError(f"fault {name}: card {old!r} not found exactly once")
        out[f"oscillator_{name}.spice"] = netlist.replace("\n" + old, "\n" + new)
    return out


# ---------------------------------------------------------------- record ---

def _mhz(v: float | None) -> str:
    return "n/a" if v is None else f"{v / 1e6:.4f}"


def _khz(v: float | None) -> str:
    return "n/a" if v is None else f"{v / 1e3:.2f}"


def _pct(v: float | None, digits: int = 2) -> str:
    return "n/a" if v is None else f"{v:+.{digits}f}"


TERMINAL_KINDS = ("grid", "vddc", "refine")


def error_budget(grid: list[dict]) -> list[dict]:
    """Per grid point: total error and its section 5.3 terms, percent of 2 MHz."""
    def delta_pct(value: float | None, reference: float | None) -> float | None:
        if value is None or reference is None:
            return None
        return 100 * (value - reference) / F_TARGET_HZ

    def point(result: dict) -> tuple[str, float, float]:
        c = result["case"]
        return c["section"], c["temp"], c["vin"]

    f = {point(r): settled_frequency(r) for r in grid}
    rows = []
    for r in grid:
        s, t, v = point(r)
        value = f[s, t, v]
        cal, ref_t = f.get((s, 27.0, 3.3)), f.get((s, t, 3.3))
        rows.append({
            "section": s, "temp": t, "vin": v, "f_hz": value, "raw_f_hz": r["f_hz"],
            "total_pct": delta_pct(value, F_TARGET_HZ),
            "cal_pct": delta_pct(cal, F_TARGET_HZ),
            "temp_pct": delta_pct(ref_t, cal),
            "supply_pct": delta_pct(value, ref_t),
        })
    return rows


def refine_selection(selection: dict, results: list[dict]) -> dict:
    """Compare settled frequencies at both steps for every scheduled refinement code."""
    fine = {(r["case"]["section"], r["case"]["code"]): settled_frequency(r) for r in results
            if r["case"]["kind"] == "refine" and r["case"]["step"] == T_STEP_REFINE_S}
    out = {}
    for s, summary in selection.items():
        # Archived JSON has string keys for code frequencies.
        coarse = {int(k): v for k, v in summary["f_hz"].items()}
        expected = refinement_codes(summary["selected"])
        missing = [k for k in expected if coarse.get(k) is None or fine.get((s, k)) is None]
        delta = None if missing else max(abs(fine[s, k] - coarse[k]) for k in expected)
        out[s] = {**summary, "f_hz": coarse, "missing_refinement": missing, "step_delta_hz": delta}
    return out


def selection_resolved(x: dict) -> bool:
    """Require a full sweep and a lead greater than twice the section's complete step estimate."""
    unc = x.get("step_delta_hz")
    return not x["missing"] and unc is not None and x["margin_hz"] > 2 * unc


def gap_bound_hz(selection: dict) -> float | None:
    """Estimated numerical uncertainty of a sorted-code gap: twice the largest
    time-step change seen in any section, a gap being a difference of two
    frequencies. The codes around the largest gap need not have been refined."""
    deltas = [x.get("step_delta_hz") for x in selection.values()]
    return 2 * max(deltas) if deltas and None not in deltas else None


def gap_provisional(max_gap_hz: float, bound_hz: float | None) -> bool:
    return bound_hz is None or abs(max_gap_hz - GAP_MAX_HZ) <= bound_hz


def largest_gap_codes(f_hz: dict[int, float]) -> tuple[int, int]:
    """The two codes, adjacent in frequency, that bound the largest gap."""
    order = sorted(f_hz, key=f_hz.get)
    return max(zip(order, order[1:]), key=lambda p: f_hz[p[1]] - f_hz[p[0]])


def extremum_is_conditional(rows: list[dict], key: str, extreme: float, conditional: set[str]) -> bool:
    """True when only conditional sections reach ``extreme`` at printed precision."""
    return all(r["section"] in conditional for r in rows if _pct(r[key]) == _pct(extreme))


def excursion_counts(results: list[dict], kinds: tuple[str, ...], polarity: str) -> Counter[str]:
    """Count excursions on one side of the terminal windows in the specified cases."""
    return Counter(e["pair"] for r in results if r["case"]["kind"] in kinds
                   for e in r.get("terminals", {}).get(polarity, []))


def render(data: dict) -> str:
    sel = refine_selection(data["selection"], data["results"])
    grid = [r for r in data["results"] if r["case"]["kind"] == "grid"]
    budget = error_budget(grid)
    conditional = {s for s in SECTIONS if not selection_resolved(sel[s])}
    bound = gap_bound_hz(sel)
    L = [f"# Oscillator and PWM ramp characterization {data['record_id']}", "",
         "Design-stage evidence (issue #42). `FSW` and `TRIM-F` stay **Proposed**; no row is graded here.", "",
         "## Provenance", "",
         f"- Git commit `{data['git']['commit']}`{' (dirty tree)' if data['git']['dirty'] else ''}",
         f"- Design netlist `design/oscillator/oscillator.spice` sha256 `{data['netlist_sha256']}`",
         f"- PDK {data['pdk']}; {data['ngspice']}"]
    L += [f"- {j}" for j in data["jobs"]]
    L += ["- Command: `python3 -m harness.cli oscillator` (from `sim/`)",
          f"- Bundle `corners/{data['record_id']}/`: `results.json` (every case, every device terminal), "
          "`decks-logs.tar.gz`, netlist snapshot, `klt sim` reports, one waveform excerpt. Full waveforms "
          "are not kept.",
          f"- Bench: VDDC and VIN ramp 0 to value in {T_RAMP_S * 1e6:g} us from zero circuit state (`uic`), "
          f"run {T_STOP_S * 1e6:g} us, max step {T_STEP_S * 1e12:g} ps ({T_STEP_SWEEP_S * 1e12:g} ps for the trim sweep and faults; waveforms on a {T_PRINT_S * 1e12:g} ps grid), figures over whole periods after "
          f"{T_WINDOW_S * 1e6:g} us. CLK load {C_CLK_F * 1e15:g} fF, RAMP load {C_RAMP_F * 1e15:g} fF. "
          "Trim bits are ideal sources following VDDC.",
          f"- Startup rule: every period from the reported time to the end within {SETTLE_TOL:.0%} of the "
          f"settled period, no later than {T_START_TIMEOUT_S * 1e6:g} us.",
          "- Settled frequency: every whole period in the averaging window within that tolerance, and the "
          "clock still running at the end of the run. Only settled frequencies are compared.", ""]

    L += ["## Trim sweep (27 degC, VIN 3.3 V, VDDC 1.8 V)", "",
          "| Section | f min (MHz) | f max (MHz) | distinct | largest sorted gap (kHz) | smallest gap (kHz) | "
          "monotonic in code | <= 1.40 MHz | >= 2.60 MHz | gap <= 40 kHz | selected code |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    yn = lambda b: "yes" if b else "**MISS**"  # noqa: E731
    gap_pairs = []
    for s in SECTIONS:
        x = sel[s]
        if len(x["f_hz"]) >= 2:
            a, b = largest_gap_codes(x["f_hz"])
            gap_pairs.append(f"{s} {a}-{b}")
        low_reached = x["f_min_hz"] <= SPAN_LO_HZ
        high_reached = x["f_max_hz"] >= SPAN_HI_HZ
        if x["missing"]:
            # A measured endpoint can establish span even with other codes missing.
            checks = ["unresolved", "yes" if low_reached else "unresolved",
                      "yes" if high_reached else "unresolved", "unresolved"]
        else:
            gap = yn(x["max_gap_hz"] <= GAP_MAX_HZ)
            if gap_provisional(x["max_gap_hz"], bound):
                gap += " (provisional)"
            checks = [yn(x["monotonic"]), yn(low_reached), yn(high_reached), gap]
        L.append(f"| {s} | {_mhz(x['f_min_hz'])} | {_mhz(x['f_max_hz'])} | {x['distinct']} | "
                 f"{_khz(x['max_gap_hz'])} | {_khz(x['min_gap_hz'])} | {' | '.join(checks)} | {x['selected']} |")
    if any(x["missing"] for x in sel.values()):
        L += ["", "For incomplete sweeps, frequencies, gaps and rankings cover only codes with settled results."]
    if bound is None:
        L += ["", "All gap decisions are provisional because the step-change estimate is unavailable."]
    else:
        L += ["", f"A gap decision is **provisional** within {_khz(bound)} kHz of 40 kHz. "
              "This estimate uses twice the largest time-step change of any section because a gap is a "
              "difference of two frequencies. The refinement runs cover only the calibration code and its neighbours."]
    if gap_pairs:
        L.append("The largest measured gaps span code pairs " + ", ".join(gap_pairs) + ".")

    L += ["", "Resolving a selection requires settled frequencies for all 32 trim codes and a settled "
          "250 ps to 50 ps comparison for the selected code and each available neighbour. The lead "
          "must exceed twice the largest of those changes in the section.", "",
          "| Section | selected | measured runner-up | lead (kHz) | 2 x step change (kHz) | selection |",
          "|---|---|---|---|---|---|"]
    for s in SECTIONS:
        x = sel[s]
        unc = x.get("step_delta_hz")
        state = "**UNRESOLVED**" if s in conditional else "resolved"
        if x["missing"]:
            state += " (unavailable trim codes " + ", ".join(map(str, x["missing"])) + ")"
        if x["missing_refinement"]:
            state += " (incomplete 250/50 ps comparisons for codes " + ", ".join(map(str, x["missing_refinement"])) + ")"
        runner_up = x["runner_up"] if x["runner_up"] is not None else "n/a"
        L.append(f"| {s} | {x['selected']} | {runner_up} | {_khz(x['margin_hz'])} | "
                 f"{_khz(None if unc is None else 2 * unc)} | {state} |")
    L += ["", "All codes (MHz):", "", "| code | " + " | ".join(SECTIONS) + " |", "|---" * 6 + "|"]
    for k in CODES:
        L.append(f"| {k} | " + " | ".join(_mhz(sel[s]["f_hz"].get(k)) for s in SECTIONS) + " |")

    L += ["", "## Frequency over C-full at the selected code", "",
          "Percent of 2.0 MHz. total = f - 2 MHz; calibration = f(section, 27, 3.3) - 2 MHz; temperature = "
          "f(section, T, 3.3) - f(section, 27, 3.3); supply = f(section, T, VIN) - f(section, T, 3.3). "
          "VDDC is held at 1.8 V, so the supply term covers VIN only. Comparisons use settled frequencies.", "",
          "| Term | worst low | worst high | DR-0001 §5.3 allocation | points evaluated | misses |",
          "|---|---|---|---|---|---|"]
    terms = (("cal_pct", "quantisation", "trim error at calibration"),
             ("temp_pct", "temperature", "temperature drift"),
             ("supply_pct", "supply", "VIN pushing"),
             ("total_pct", "total", "total"))
    for key, alloc, label in terms:
        measured = [r for r in budget if r[key] is not None]
        vals = [r[key] for r in measured]
        if vals:
            lo, hi = (_pct(v) + (" (conditional)" if extremum_is_conditional(measured, key, v, conditional) else "")
                      for v in (min(vals), max(vals)))
            miss = sum(abs(v) > ALLOC_PCT[alloc] for v in vals)
        else:
            lo = hi = miss = "n/a"
        L.append(f"| {label} | {lo} | {hi} | ±{ALLOC_PCT[alloc]:g} | {len(vals)} | {miss} |")
    missing_freq = sum(r["raw_f_hz"] is None for r in budget)
    excluded_freq = sum(r["f_hz"] is None and r["raw_f_hz"] is not None for r in budget)
    incomplete = sum(any(r[key] is None for key, _, _ in terms) for r in budget)
    L += ["", f"Points with no frequency result: {missing_freq} of {len(budget)}.",
          f"The error decomposition is incomplete at {incomplete} of {len(budget)} points."]
    if excluded_freq:
        L.append(f"Points with a raw frequency excluded from comparisons: {excluded_freq} of {len(budget)}. "
                 "The raw readings and check results are retained in `results.json`.")
    missing_cal = [r["section"] for r in budget if r["temp"] == 27 and r["vin"] == 3.3 and r["f_hz"] is None]
    if missing_cal:
        L.append("The unavailable 27 degC, 3.3 V calibration reference affects all grid points in "
                 + ", ".join(missing_cal) + ".")
    n_cond = sum(r["section"] in conditional for r in budget)
    if n_cond:
        which = ", ".join(f"`{s}` code {sel[s]['selected']}" for s in SECTIONS if s in conditional)
        L.append(f"Points conditional on an unresolved code selection: {n_cond} of {len(budget)}: {which}. "
                 "Their values, the extrema marked (conditional) and their share of the miss counts "
                 "apply only to the code used in each section's grid.")
    L += ["",
          "| Section | T (degC) | VIN (V) | code | f (MHz) | total % | cal % | temp % | supply % |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in budget:
        code = f"{sel[r['section']]['selected']}{' (conditional)' if r['section'] in conditional else ''}"
        head = f"| {r['section']} | {r['temp']:g} | {r['vin']:g} | {code} | {_mhz(r['f_hz'])} | "
        L.append(head + f"{_pct(r['total_pct'])} | {_pct(r['cal_pct'])} | {_pct(r['temp_pct'])} | "
                 f"{_pct(r['supply_pct'], 3)} |")

    L += ["", "## Ramp, startup and clock", "",
          "swing = peak - minimum per period; gain = swing / VIN at the die-side VIN (the source here); "
          "slope gain = (10-90 % slope) x period / VIN, the figure to compare with the loop study's 0.1 V/V. "
          f"Linearity: largest departure from the line through the 10 % and 90 % points of the period, as a "
          f"share of swing. Reset: CLK rising 0.9 V to RAMP below {RESET_LEVEL:.0%} of its peak; low-until: "
          "CLK rising to RAMP back above that level. Both are crossings of that chosen level on the waveform, "
          "with a capacitive load: RAMP already rises below it, and no comparator threshold, offset or blanking "
          "is modelled, so low-until is not a measured unusable interval or minimum duty.", "",
          "| Section | T | VIN | swing (mV) | swing/VIN | slope gain | lin err % | ramp min (mV) | reset (ns) | "
          "low until (ns) | CLK width (ns) | startup (us) | failed checks |", "|---" * 13 + "|"]
    for r in grid:
        c = r["case"]
        head = f"| {c['section']} | {c['temp']:g} | {c['vin']:g} | "
        if r.get("ramp_swing_v") is None:
            L.append(head + "n/a | " * 9 + f"{', '.join(failed_checks(r))} |")
            continue
        L.append(head + f"{r['ramp_swing_v'] * 1e3:.1f} | {r['ramp_swing_per_vin']:.4f} | "
                 f"{r['ramp_slope_gain']:.4f} | {'n/a' if r['ramp_lin_err'] is None else format(r['ramp_lin_err'] * 100, '.2f')} | {r['ramp_min_v'] * 1e3:.1f} | "
                 f"{(r['ramp_reset_s'] or math.nan) * 1e9:.1f} | {(r['ramp_low_s'] or math.nan) * 1e9:.1f} | "
                 f"{(r['clk_width_s'] or math.nan) * 1e9:.1f} | "
                 f"{'FAIL' if r['t_startup_s'] is None else format(r['t_startup_s'] * 1e6, '.2f')} | "
                 f"{', '.join(failed_checks(r)) or 'none'} |")

    L += ["", "## Supply current", "",
          f"Settled active current, averaged over whole periods after {T_WINDOW_S * 1e6:g} us, free-running "
          "with the ramp toggling (the only mode: there is no enable). Trim-bit source current is excluded.", "",
          "| VIN (V) | I(VDDC) min..max (uA) | I(VIN) min..max (uA) | largest total (uA) | "
          "duty that would fit 5 uA |", "|---|---|---|---|---|"]
    for v in VIN_V:
        rs = [r for r in grid if r["case"]["vin"] == v and settled_frequency(r) is not None
              and r.get("i_vddc_a") is not None]
        if not rs:
            L.append(f"| {v:g} | n/a | n/a | n/a | n/a |")
            continue
        a, b = [r["i_vddc_a"] * 1e6 for r in rs], [r["i_vin_a"] * 1e6 for r in rs]
        tot = max(x + y for x, y in zip(a, b))
        L.append(f"| {v:g} | {min(a):.2f}..{max(a):.2f} | {min(b):.2f}..{max(b):.2f} | {tot:.2f} | "
                 f"{100 * ALLOC_IQ_UA / tot:.1f} % |")
    L += ["", "The last column assumes zero current outside the active time and no wake-up charge. Both, and the "
          "PFM activity duty itself, are unknown without an enable and the integrated PFM controller; the "
          "5 uA allocation is not graded.", "",
          "## Terminal checks (spec §0.6)", "",
          "Signed extremes over the whole run, startup included, every MOSFET instance, sampled at the "
          "simulator's time points (no §0.4 interval). Graded on the grid, `VDDC` and refinement cases (100 ps "
          "step or finer). The trim sweep and faults run at 250 ps, where integrator ringing on logic stack "
          "nodes makes their extremes unreliable; they are kept in `results.json` and not graded.", ""]
    if note := data.get("terminal_reduction_note"):
        L += [note, ""]
    L += ["Counts are per case, device and terminal pair. The reverse side of the VBS window counts forward-body bias.", "",
          "| Cases | Polarity | VDS | VGS | VBS | Total |", "|---|---|---|---|---|---|"]
    for label, kinds in (("Graded", TERMINAL_KINDS), ("Ungraded trim sweep and faults (250 ps)", ("code", "fault"))):
        for side, key in (("Rated", "over"), ("Reverse", "reverse")):
            counts = excursion_counts(data["results"], kinds, key)
            L.append(f"| {label} | {side} | {counts['vds']} | {counts['vgs']} | {counts['vbs']} | {counts.total()} |")
    body = min((r["terminals"]["rows"][d["name"]]["vbs"][0] for r in data["results"]
                if r["case"]["kind"] in TERMINAL_KINDS and "terminals" in r for d in data["devices"]
                if d["model"] == "pfet_01v8" and "vbs" in r["terminals"]["rows"][d["name"]]), default=None)
    if body is not None:
        L += ["", f"Worst graded 1.8 V PMOS forward body {body:.5f} V against the "
              f"{WINDOWS['pfet_01v8']['vbs'][0]:.2f} V limit."]
    L.append("")
    revs = [(r["case"]["id"], e) for r in data["results"] if r["case"]["kind"] in TERMINAL_KINDS
            for e in r.get("terminals", {}).get("reverse", [])]
    if revs:
        L += ["`VABS` stays open for the reverse-side excursions in the graded cases below.", "",
              "| Device | pair | count | largest excess (V) | case |", "|---|---|---|---|---|"]
        worst: dict = {}
        for cid, e in revs:
            key = (e["device"], e["pair"])
            n, x, c = worst.get(key, (0, 0.0, ""))
            worst[key] = (n + 1, max(x, e["excess_v"]), cid if e["excess_v"] >= x else c)
        for (dev, pair), (n, x, c) in sorted(worst.items(), key=lambda kv: -kv[1][1]):
            L.append(f"| {dev} | {pair} | {n} | {x:.4f} | {c} |")
        L.append("")
    L += ["VIN-domain device (`XMRR`, `nfet_g5v0d10v5`, ramp reset), worst over the grid:", "",
          "| pair | min (V) | max (V) | window (V) |", "|---|---|---|---|"]
    for pair, (lo, hi) in WINDOWS["nfet_g5v0d10v5"].items():
        rows = [r["terminals"]["rows"]["XMRR"][pair] for r in grid
                if "terminals" in r and pair in r["terminals"]["rows"]["XMRR"]]
        extrema = f"{min(x[0] for x in rows):.4f} | {max(x[1] for x in rows):.4f}" if rows else "n/a | n/a"
        L.append(f"| {pair} | {extrema} | {lo:g} .. {hi:g} |")

    L += ["", "## VDDC sensitivity (extra, VIN 3.3 V, selected code)", "",
          "| Section | T | f at 1.71 V | f at 1.80 V | f at 1.89 V | span (% of 2 MHz) |", "|---" * 6 + "|"]
    fv = {(r["case"]["section"], r["case"]["temp"], r["case"]["vddc"]): settled_frequency(r) for r in data["results"]
          if r["case"]["kind"] in ("grid", "vddc") and r["case"]["vin"] == 3.3}
    for s in SECTIONS:
        for t in TEMPERATURES_C:
            vals = [fv.get((s, t, d)) for d in (1.71, 1.8, 1.89)]
            span = "n/a" if None in vals else f"{100 * (max(vals) - min(vals)) / F_TARGET_HZ:.2f}"
            L.append(f"| {s} | {t:g} | " + " | ".join(_mhz(v) for v in vals) + f" | {span} |")

    L += ["", "## Time-step refinement", "", "| Section | code | step (ps) | f (MHz) | change from the 250 ps trim sweep (kHz) |",
          "|---|---|---|---|---|"]
    for r in data["results"]:
        c = r["case"]
        if c["kind"] == "refine":
            base = sel[c["section"]]["f_hz"].get(c["code"])
            freq = settled_frequency(r)
            d = "n/a" if base is None or freq is None else f"{(freq - base) / 1e3:+.2f}"
            L.append(f"| {c['section']} | {c['code']} | {c['step'] * 1e12:.0f} | {_mhz(freq)} | {d} |")

    L += ["", "## Deliberate faults (scratch netlists, tt / 27 degC / 3.3 V)", "",
          "| Fault | netlist change | expected failing assertion | failed assertions | caught |",
          "|---|---|---|---|---|"]
    for name, old, new, expected in FAULTS:
        r = next(r for r in data["results"] if r["case"]["fault"] == name)
        bad = failed_checks(r)
        L.append(f"| {name} | `{old.strip()}` -> `{new.strip()}` | {expected} | {', '.join(bad) or 'none'} | "
                 f"{'yes' if r['status'] == 'pass' and expected in bad else '**NO**'} |")

    bad = [(r["case"]["id"], failed_checks(r)) for r in data["results"]
           if r["case"]["kind"] != "fault" and failed_checks(r)]
    L += ["", "## Failed or incomplete cases", ""]
    L += [f"- `{cid}`: {', '.join(x)}" for cid, x in bad] or ["None."]
    return "\n".join(L) + "\n"


def _bundle_archive(bundle: Path, units: dict[str, dict]) -> None:
    with tarfile.open(bundle / "decks-logs.tar.gz", "w:gz") as tar:
        for cid, unit in sorted(units.items()):
            tar.add(unit["deck"], arcname=f"{cid}.spice")
            raw = unit["log"].encode()
            info = tarfile.TarInfo(f"{cid}.log")
            info.size = len(raw)
            tar.addfile(info, io.BytesIO(raw))


def _excerpt(path: Path, out: Path) -> None:
    rows = [l for l in path.read_text().splitlines() if 8e-6 <= float(l.split()[0]) <= 9.2e-6]
    with gzip.open(out, "wt") as fh:
        fh.write("# t clk t ramp t i(vd) t i(vi)\n" + "\n".join(rows) + "\n")


def run(*, quick: bool = False, capacity_wait_s: int = 600, workdir: str | None = None,
        allow_toolchain_drift: bool = False, resume: str | None = None, out=None) -> int:
    """``quick`` runs one local nominal point and writes nothing. Otherwise
    the two fleet jobs run and a record is written. Exit 0: recorded, every
    non-fault case passed its assertions and both faults were caught; 1: a
    check failed or a job did not complete; 3: toolchain drift."""
    out = out if out is not None else sys.stdout
    try:
        netlist = DESIGN_NETLIST.read_text()
        devices = mos_devices(netlist)
        netlists = fault_netlists(netlist)
        pdk, ngspice, _ = buck.resolve_environment(allow_toolchain_drift)
    except buck.SmokeSkip as exc:
        print(f"SKIP: simulation stage -- {exc}", file=out)
        return 0
    except buck.SmokeRefused as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    parent = Path(workdir) if workdir else EXPERIMENT_DIR / "_build"
    parent.mkdir(parents=True, exist_ok=True)
    workspace = Path(resume).resolve() if resume else Path(tempfile.mkdtemp(prefix="osc-", dir=parent))
    print(f"scratch workspace: {workspace}", file=out, flush=True)
    if quick:
        c = case("grid", "tt", 27.0, 3.3, 16)
        r = reduce_units([c], run_local([c], netlists, workspace, pdk), netlists)[0]
        r.pop("terminals", None)
        print(json.dumps(r, indent=2), file=out)
        return 0 if not failed_checks(r) else 1

    started = _dt.datetime.now(_dt.timezone.utc)
    git = git_provenance(SIM_DIR.parent)
    record_id, bundle = reserve_record_id(SIM_DIR.parent, EXPERIMENT_DIR, started, git)
    (bundle / "oscillator.spice").write_text(netlist)
    pins = toolchain_mod.load_pins(SIM_DIR)
    jobs, units_all, results = [], {}, []
    selection: dict = {}
    try:
        for name in ("codes", "grid"):
            cases = code_cases() if name == "codes" else grid_cases({s: selection[s]["selected"] for s in SECTIONS})
            print(f"{name}: submitting {len(cases)} decks", file=out, flush=True)
            units, report = submit(cases, netlists, workspace, name, capacity_wait_s)
            provenance, ng, drifts = batch_environment(report, pins)
            if drifts and not allow_toolchain_drift:
                mark_incomplete(bundle, "fleet toolchain drift: " + toolchain_mod.format_drifts(drifts))
                print(toolchain_mod.format_drifts(drifts), file=sys.stderr)
                return 3
            remote = (report.get("environment") or {}).get("remote") or {}
            jobs.append(f"Fleet job ({name}) `{remote.get('job_id')}` on {remote.get('instance_type')}, "
                        f"{len(cases)} decks, worker PDK {provenance['version']}, {ng}")
            print(jobs[-1], file=out, flush=True)
            shutil.copyfile(workspace / name / "report.json", bundle / f"klt-sim-report-{name}.json")
            units_all.update(units)
            results += reduce_units(cases, units, netlists)
            if name == "codes":
                selection = select_codes([r for r in results if r["case"]["kind"] == "code"])
    except (BenchError, OSError, ValueError) as exc:
        mark_incomplete(bundle, str(exc))
        print(f"error: {exc}", file=sys.stderr)
        return 1
    selection = refine_selection(selection, results)
    data = {"record_id": record_id, "started": started.isoformat(), "git": git,
            "netlist_sha256": hashlib.sha256(netlist.encode()).hexdigest(),
            "pdk": f"{pdk.variant} open_pdks {pdk.version}", "ngspice": ngspice, "jobs": jobs,
            "devices": devices, "selection": selection, "results": results}
    (bundle / "results.json").write_text(json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n")
    _bundle_archive(bundle, units_all)
    nominal = case("grid", "tt", 27.0, 3.3, selection["tt"]["selected"])["id"]
    if nominal in units_all and units_all[nominal]["wave"].is_file():
        _excerpt(units_all[nominal]["wave"], bundle / "wave-excerpt-tt-27c-3p3v.txt.gz")
    record = EXPERIMENT_DIR / "records" / f"{record_id}.md"
    record.parent.mkdir(parents=True, exist_ok=True)
    with open(record, "x", encoding="utf-8") as fh:
        fh.write(render(data))
    finalize_bundle(bundle)
    print(f"record: {record}", file=out)
    clean = all(not failed_checks(r) for r in results if r["case"]["kind"] != "fault")
    caught = all(next(r for r in results if r["case"]["fault"] == f[0])["status"] == "pass"
                 and f[3] in failed_checks(next(r for r in results if r["case"]["fault"] == f[0])) for f in FAULTS)
    return 0 if clean and caught else 1
