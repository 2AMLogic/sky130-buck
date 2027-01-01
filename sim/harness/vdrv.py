"""sky130-buck VDRV clamp benches (issue #25): the gate-drive rail clamp of
``design/vdrv_clamp.sch`` swept over the block's C-full grid.

BLOCK-SPECIFIC EXTENSION of the generic core (README.md, "Extension
points"), the same shape as the smoke in ``buck.py``. Everything generic
(PDK resolution, deck composition, execution, the evidence bundle and the
append-only record) is used from the core as is; this module adds:

    DUT_PATH / dut_block()     the committed design netlist
                               (``design/vdrv_clamp.spice``, ``klt netlist
                               --block`` output) copied verbatim into every
                               testbench fragment, so the fragment a record
                               freezes and snapshots *is* the DUT plus its
                               stimulus -- there is no second netlist to
                               drift from the schematic
    mos_devices()              every MOSFET of the DUT, parsed from the
                               netlist, so the terminal-stress measurements
                               cover every clamp device by construction
    terminal_lines() / terminal_checks()
                               signed VGS / VGD / VDS / VBS of every DUT
                               MOSFET, min and max over the run, checked
                               against the spec section 0.6 windows
    EXPERIMENTS                the benches: ``rail-dc`` (no load, ``.op``),
                               ``rail-pulse`` (both gate charges at 2 MHz),
                               ``rail-pulse-ls`` (the LS charge alone),
                               ``vin-startup`` (0 -> VIN at 1 V/us),
                               ``vin-ready`` (unloaded rail start-up time),
                               ``vin-step`` (3.0 -> 5.5 V at 1 V/us)
    run_experiment()           one experiment over its declared grid, with
                               the block's absolute VIN axis as the matrix
                               the record is judged against

The grid is ``buck.build_pvt_grid``: the five process corners x -40/27/125 C
x VIN 3.0/3.3/5.0/5.5 V (C-full, 60 points), the same wiring the smoke uses.
Nothing here is a spec claim beyond what each experiment's ``claim`` says.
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
from collections.abc import Iterator
from pathlib import Path

from . import buck, buckmeas, evidence
from . import powerstage
from . import toolchain as toolchain_mod
from .corners import PvtPoint, resolve_corners
from .pdk import Pdk
from .report import (
    INCOMPLETE_MARKER,
    finalize_bundle,
    git_provenance,
    build_record,
    analyze_results,
    describe_failure,
    mark_incomplete,
    record_exists,
    reserve_record_id,
    subset_reason_ok,
    write_netlist_snapshot,
    write_record,
)
from .runner import PointResult, absolute_path, compose_deck, inspect_output, judge_output, run_grid
from .testbench import Testbench, freeze, validate_netlist

REPO_DIR = Path(__file__).resolve().parent.parent.parent
DUT_PATH = REPO_DIR / "design" / "vdrv_clamp.spice"
EXPERIMENT_DIR = REPO_DIR / "sim" / "vdrv-clamp"
TESTBENCH_DIR = EXPERIMENT_DIR / "testbench"
DUT_SUBCKT = "vdrv_clamp"
FLEET_REPORT = "klt-sim-report.json"

#: The reference the clamp regulates against: the sibling bandgap's nominal
#: 1.20 V output, assumed here (DR-0001 residual 1: the block's own 1.8 V
#: reference has no ratified home yet). An ideal source in every bench.
VREF_V = 1.20
#: Design target of spec rows DEV / VABS: the power-gate swing at every VIN.
VDRV_TARGET_V = 5.0
#: The signed VGS window of the 5 V devices (spec section 0.6), the hard
#: limit a clamp excursion is reported against.
VGS_LIMIT_V = 5.5
#: DR-0001 section 5.2: the IQ bound and what its allocation table already
#: assigns elsewhere. The clamp has no line of its own, so its quiescent
#: current is judged against the unallocated remainder and reported against
#: both.
IQ_BOUND_A = 60e-6
IQ_ALLOCATED_A = 58e-6
#: Issue #24 measured turn-on charge at the same PVT points, with the
#: power-stage drive fixed at min(VIN, 5 V). Pin the input, even on reruns.
POWERSTAGE_RECORD = "20261228-162445-d77d2e9"
POWERSTAGE_BUNDLE = buck.SIM_DIR / "powerstage" / "corners" / POWERSTAGE_RECORD
T_EDGE_S = 5e-9
PULSE_RISE_S = 1e-12
#: Numerical integration tolerance for each current pulse, in pC.
CHARGE_TOLERANCE_PC = 0.1
FSW_HZ = 2e6
#: The pulsed benches: the load starts at T_LOAD_START and runs NCYCLES
#: cycles; the rail min/max are taken over the last NCYCLES_MEAS cycles.
T_LOAD_START_S = 1.0e-6
NCYCLES = 6
NCYCLES_MEAS = 4
#: The ramp benches: the spec's 1 V/us power-on and line slew (section 0.4
#: and section 0.2), the step per the issue (3.0 -> 5.5 V).
VSLEW_V_PER_S = 1e6
STARTUP_DELAY_S = 0.5e-6
STEP_START_S = 1.5e-6
STEP_FROM_V = 3.0
STEP_TO_V = 5.5
RAMP_TAIL_S = 2.5e-6
#: Maximum timestep of the ramp benches (the pulse benches use T_EDGE / 10).
RAMP_STEP_S = 0.5e-9
#: The companion ramp runs: the same benches at twice the step, so each
#: threshold comparison has a numerical interval (:func:`crossing_state`).
RAMP_COARSE_STEP_S = 1e-9
#: No-load rail readiness before the first switching pulse (issue #56).
READY_STOP_S = 500e-6
READY_STEP_S = 20e-9
#: The line-step bench runs at the step's destination only: the VIN axis is
#: not an axis of that experiment.
STEP_VIN_V = STEP_TO_V

#: Signed device windows of spec section 0.6, {terminal: (min, max)} per
 #: device kind; VGD is screened by magnitude like the smoke stress helper.
DEVICE_WINDOWS = {
    "nfet": {"vds": (0.0, 11.0), "vgs": (0.0, 5.5), "vgd": (-5.5, 5.5), "vbs": (-5.5, 0.0)},
    "pfet": {"vds": (-11.0, 0.0), "vgs": (-5.5, 0.0), "vgd": (-5.5, 5.5), "vbs": (0.0, 5.5)},
}
TERMINALS = ("vds", "vgd", "vgs", "vbs")
TERMINAL_NODES = {"vds": ("d", "s"), "vgd": ("g", "d"), "vgs": ("g", "s"), "vbs": ("b", "s")}

#: The only MOSFET flavour the block may use: 5 V-rated sky130_fd_pr devices.
_MOS_MODEL_RE = re.compile(r"^sky130_fd_pr__(n|p)fet_g5v0d10v5$")


def dut_sha256() -> str:
    return hashlib.sha256(dut_block().encode("utf-8")).hexdigest()


def dut_block() -> str:
    """The committed design netlist, verbatim (``klt netlist --block`` output
    of ``design/vdrv_clamp.sch``). A missing file is refused before any
    launch."""
    if not DUT_PATH.is_file():
        raise FileNotFoundError(f"design netlist {DUT_PATH} does not exist")
    return DUT_PATH.read_text(encoding="utf-8")


def _cards(block: str) -> list[list[str]]:
    """The netlist's logical lines (``+`` continuations joined), tokenised;
    comment lines are dropped."""
    cards: list[list[str]] = []
    for line in block.splitlines():
        line = line.strip()
        if not line or line.startswith("*"):
            continue
        if line.startswith("+") and cards:
            cards[-1] += line[1:].split()
        else:
            cards.append(line.split())
    return cards


def mos_devices(block: str | None = None) -> list[dict]:
    """Every MOSFET instance of the DUT netlist in netlist order:
    ``{name, d, g, s, b, kind}`` with ``kind`` ``nfet`` / ``pfet`` and the
    name lower-cased (the measurement prefix).

    Fails closed: any ``X`` instance whose model names a FET, and any raw
    ``M`` card, must be a ``*_g5v0d10v5`` device, so none goes ungraded."""
    out = []
    for card in _cards(block if block is not None else dut_block()):
        kind = card[0][0].lower()
        if kind == "m":
            raise ValueError(f"raw MOSFET card {card[0]} is not gradable")
        if kind != "x":
            continue
        positional = [t for t in card[1:] if "=" not in t]
        model = positional[-1]
        if "fet" not in model.lower():
            continue
        match = _MOS_MODEL_RE.match(model)
        if not match or len(positional) != 5:
            raise ValueError(f"{card[0]}: {model} is not a 4-terminal *_g5v0d10v5 MOSFET")
        out.append({"name": card[0].lower(), **dict(zip("dgsb", positional)),
                    "kind": match.group(1) + "fet"})
    if not out:
        raise ValueError("the DUT netlist declares no *_g5v0d10v5 MOSFET")
    return out


#: The DUT's pins (lower-cased). Each connects to the bench node of the same
#: name, except the die ground ``vgnd``, which the isolated benches tie to 0.
BENCH_NODES = frozenset({"vin", "vref", "vdrv", "vgnd"})


def dut_ports(block: str | None = None) -> tuple[str, ...]:
    """The DUT's pins, lower-cased, in the order of its ``.subckt`` line. The
    instantiation and the node mapping both come from here, so a pin reorder
    in the schematic cannot desync the bench; a rename is refused."""
    for card in _cards(block if block is not None else dut_block()):
        if card[0].lower() == ".subckt" and card[1] == DUT_SUBCKT:
            ports = tuple(t.lower() for t in card[2:] if "=" not in t)
            if len(ports) != len(BENCH_NODES) or set(ports) != BENCH_NODES:
                raise ValueError(f"{DUT_SUBCKT} pins {ports} are not {sorted(BENCH_NODES)}")
            return ports
    raise ValueError(f"the DUT netlist declares no .subckt {DUT_SUBCKT}")


def _node(dev: dict, pin: str) -> str:
    """The vector of one device terminal: the DUT's pins are the bench's own
    nodes (not inside ``xdut``); every other DUT node is. Ground is ``0``."""
    node = dev[pin].lower()
    if node in ("0", "vgnd"):
        return "0"
    return f"v({node})" if node in dut_ports() else f"v(xdut.{node})"


def terminal_lines(
    dev: dict, analysis: str, t0: float | None, t1: float | None
) -> tuple[list[str], dict[str, str]]:
    """Control-block lines for the signed terminal pairs of one DUT device,
    and the ``{measurement: expression}`` map that reads each one back.

    ``analysis`` ``op``: each pair as a vector at the operating point,
    bound to both the ``_min`` and the ``_max`` measurement names.
    ``tran``: the min and the max of each pair over ``[t0, t1]`` (the whole
    run when both are None), through ``meas``. The body node is the
    netlist's own (``0`` or a DUT node), so a tied body is measured on its
    actual node.
    """
    lines: list[str] = []
    exprs: dict[str, str] = {}
    for terminal in TERMINALS:
        a, b = TERMINAL_NODES[terminal]
        vec = f"t_{dev['name']}_{terminal}"
        # 0*v(vdrv) keeps a constant pair (e.g. body and source both at
        # ground) a vector on the analysis plot's own scale, so `meas tran`
        # can integrate it.
        lines.append(f"let {vec} = {_node(dev, a)} - {_node(dev, b)} + 0*v(vdrv)")
        if analysis == "op":
            # an operating point is both its own minimum and maximum, so the
            # same rows grade it as the transient benches
            exprs[f"{dev['name']}_{terminal}_min"] = vec
            exprs[f"{dev['name']}_{terminal}_max"] = vec
        else:
            window = "" if t0 is None else f" FROM={t0:g} TO={t1:g}"
            for agg in ("min", "max"):
                id_ = f"{dev['name']}_{terminal}_{agg}"
                lines.append(f"meas tran {id_} {agg.upper()} {vec}{window}")
                exprs[id_] = id_
    return lines, exprs


def terminal_checks(devices: list[dict]) -> dict[str, dict]:
    """Limit rows: every signed terminal extremum of every DUT MOSFET against
    its spec section 0.6 window."""
    checks: dict[str, dict] = {}
    for dev in devices:
        for terminal, (lo, hi) in DEVICE_WINDOWS[dev["kind"]].items():
            checks[f"{dev['name']}_{terminal}_max"] = {"max": hi}
            checks[f"{dev['name']}_{terminal}_min"] = {"min": lo}
    return checks


def rail_checks() -> dict[str, dict]:
    """Limit rows shared by the benches: the rail itself and the quiescent
    current against the bound and the allocation of DR-0001 section 5.2."""
    return {
        "ea_out_min_v": {"min": 0.0, "description": "amplifier output relative to die ground"},
        "vdrv_dc_v": {"max": VDRV_TARGET_V, "description": "spec DEV/VABS design target: VDRV <= 5.0 V at every VIN"},
        "vdrv_max_v": {"max": VGS_LIMIT_V, "description": "spec 0.6 power-gate window, upper end (5.5 V)"},
        "vdrv_loaded_peak_v": {"max": VDRV_TARGET_V, "description": "DEV/VABS design target over all loaded cycles"},
        "vdrv_min_v": {"min": 2.5, "description": "reported floor for the 3.0 V drive (the binding R_on point)"},
        "vdrv_excess_v": {"max": 0.0, "description": "spec 0.6 peak VDRV minus the 5.5 V ceiling"},
        "vdrv_over_target_v": {"max": 0.0, "description": "DEV/VABS: peak VDRV minus the 5.0 V target"},
        "iq_a": {"max": IQ_BOUND_A - IQ_ALLOCATED_A,
                 "description": "DR-0001 5.2: the unallocated remainder of the 60 uA IQ bound"},
    }


def _fragment(stimulus: list[str]) -> bytes:
    """One testbench fragment: the DUT block verbatim, then the stimulus."""
    return (dut_block().rstrip("\n") + "\n"
            + "* ---- testbench stimulus (sim/harness/vdrv.py) --------------------\n"
            + "\n".join(stimulus) + "\n").encode("utf-8")


def _dut_and_reference() -> list[str]:
    return [
        f"Xdut {' '.join('0' if p == 'vgnd' else p for p in dut_ports())} {DUT_SUBCKT}",
        f"Vref vref 0 {VREF_V:g}",
    ]


def _nodeset() -> str:
    """The solver's starting guess for the benches whose operating point is at
    the full VIN: without it ``fs``/-40 C/5.5 V converged to a non-physical
    solution (FB in kilovolts). A guess only; it does not constrain the answer."""
    rail = f"min(vdd_val,{VDRV_TARGET_V:g})"
    return f".nodeset v(vdrv)={{{rail}}} v(xdut.fb)={{{rail}*{VREF_V / VDRV_TARGET_V:g}}}"


def _meas(name: str, agg: str, vec: str, t0: float | None = None, t1: float | None = None,
          sign: float = 1.0) -> tuple[list[str], dict[str, str]]:
    """``meas tran`` of one scalar over a window (``FIND`` at ``t0``), and the
    expression that reads it back; ``sign`` -1 flips a source current read
    into the current delivered *into* the circuit."""
    window = f" AT={t0:g}" if agg == "FIND" else f" FROM={t0:g} TO={t1:g}"
    expr = f"-{name}" if sign < 0 else name
    return [f"meas tran {name} {agg} {vec}{window}"], {name: expr}


def _above(vec: str, level: float, name: str, t1: float) -> tuple[list[str], dict[str, str]]:
    """Time ``vec`` spends above ``level`` over ``[0, t1]``, by integrating a
    0/1 comparator vector: a rail that never reaches the level integrates to
    exactly 0 (``never``), rather than a failed crossing measurement."""
    flag = f"above_{name}"
    return [
        f"let {flag} = ({vec} > {level:g})",
        f"meas tran {name} INTEG {flag} FROM=0 TO={t1:g}",
    ], {name: name}


class _Lines:
    """Accumulates a control block and the ``{measurement: expression}`` map
    the runner's own ``let m_<name> = <expression>`` lines read back."""

    def __init__(self, *head: str) -> None:
        self.head: list[str] = list(head)
        self.lets: list[str] = []
        self.lines: list[str] = []
        self.exprs: dict[str, str] = {}

    def add(self, lines: list[str], exprs: dict[str, str]) -> None:
        self.lines += lines
        self.exprs.update(exprs)

    def let(self, name: str, expr: str) -> None:
        """An intermediate vector (not itself a measurement)."""
        self.lets.append(f"let {name} = {expr}")

    def rail_peak(self, start: float, end: float) -> None:
        """Subtract the ceiling on the waveform before ngspice rounds MAX."""
        self.let("rail_excess", f"v(vdrv) - {VGS_LIMIT_V:g}")
        self.add(*_meas("vdrv_excess_v", "MAX", "rail_excess", start, end))
        self.add(*_meas("vdrv_peak_v", "MAX", "v(vdrv)", start, end))

    def all(self) -> list[str]:
        """The control block: analysis, then every ``let`` (vector definitions
        go first so each has the analysis plot's own scale before any
        ``meas`` touches the current plot), then the ``meas`` lines."""
        return self.head + self.lets + self.lines


def _turn_on_charges(point: PvtPoint, windows: list[dict]) -> dict[str, float]:
    """Reintegrate #24's saved commutations with the power-stage window rule.

    Each excerpt has its own header. Require every window and the original
    column order before using the larger turn-on magnitude of the two periods.
    """
    path = POWERSTAGE_BUNDLE / f"wave-{point.corner_id}.txt.gz"
    with gzip.open(path, "rt") as stream:
        excerpts = stream.read().split("* window ")[1:]
    if len(excerpts) != len(windows):
        raise ValueError(f"{path}: incomplete gate-current windows")
    charges = {"hs": [], "ls": []}
    for window, excerpt in zip(windows, excerpts):
        label, header, samples = excerpt.split("\n", 2)
        edge = window["edge"]
        expected = [edge, "period", str(window["period"])]
        if label.split()[:3] != expected or tuple(header.split()) != powerstage.WAVE_NAMES:
            raise ValueError(f"{path}: unexpected window or columns for {edge}")
        if edge.endswith("_on"):
            tag = window["switch"]
            data = buckmeas.parse_wrdata(samples, powerstage.WAVE_NAMES)
            current = data[powerstage.SWITCHES[tag]["current"]]
            charge = powerstage.window_integral(data["t"], current, window["t_start_s"], window["t_end_s"])
            charges[tag].append(abs(charge) * 1e12)
    targets = {f"q_{tag}_pc": max(values) for tag, values in charges.items()}
    if any(not math.isfinite(q) or q <= 0 for q in targets.values()):
        raise ValueError(f"{path}: invalid turn-on charge")
    return targets


def _pulse_load(tag: str, delay: float, lines: _Lines, checks: dict) -> list[str]:
    """Draw one fixed charge per period. The two linear edges together
    contribute one rise time of area. Integrate the sensed branch current,
    including both edges, separately for every pulse."""
    target = f"q_{tag}_target_pc"
    lines.exprs[target] = target
    lines.let(f"current_{tag}_pc_s", f"1e12*i(Vsense_{tag})")
    period = 1.0 / FSW_HZ
    for cycle in range(NCYCLES):
        start = delay + cycle * period
        charge = f"q_{tag}_{cycle + 1}_pc"
        error = f"q_{tag}_{cycle + 1}_error_pc"
        lines.add(*_meas(charge, "INTEG", f"current_{tag}_pc_s", start, start + period / 2))
        lines.add(*_meas(f"vdrv_{tag}_{cycle + 1}_start_v", "FIND", "v(vdrv)", start))
        lines.exprs[error] = f"abs({charge} - {target})"
        checks[error] = {"max": CHARGE_TOLERANCE_PC}
    return [
        f".csparam {target} = {{q_{tag}_pc}}",
        f"I{tag} vdrv sense_{tag} PULSE(0 {{q_{tag}_pc*1e-12/(tedge+trise)}} "
        f"{{td_{tag}}} {{trise}} {{trise}} {{tedge}} {{1/fsw}})",
        f"Vsense_{tag} sense_{tag} 0 0",
    ]


def _pulse_experiment(load: str) -> Testbench:
    """The rail under the 2 MHz gate-charge load: DC supply, the load starting
    at T_LOAD_START. Rail min/max over the no-load window before the load and
    over the last NCYCLES_MEAS cycles; the quiescent current from the no-load
    window; every device terminal over the whole run."""
    both = load == "both"
    period = 1.0 / FSW_HZ
    t_end = T_LOAD_START_S + NCYCLES * period
    t_meas0 = t_end - NCYCLES_MEAS * period
    t_noload0 = 0.0
    td_hs = T_LOAD_START_S
    td_ls = T_LOAD_START_S + 0.5 * period
    params = {"fsw": FSW_HZ, "tedge": T_EDGE_S, "trise": PULSE_RISE_S, "td_ls": td_ls}
    source = json.loads((POWERSTAGE_BUNDLE / "frozen" / "tb.json").read_text())["params"]
    if source["vdrv_max"] != VDRV_TARGET_V:
        raise ValueError(f"{POWERSTAGE_RECORD}: unexpected power-stage drive cap")
    windows = powerstage.edge_windows(source)
    point_params = {}
    for point in grid_for("rail-pulse" if both else "rail-pulse-ls"):
        targets = _turn_on_charges(point, windows)
        if not both:
            del targets["q_hs_pc"]
        point_params[point.corner_id] = targets
    stimulus = [
        f"Vvin vin 0 {{vdd_val}}",
        *_dut_and_reference(),
        _nodeset(),
        "B_hsl vhs_lo 0 V = v(vin) - v(vdrv)",
    ]
    devices = mos_devices()
    lines = _Lines("set wr_singlescale", f"tran {T_EDGE_S / 10:g} {t_end:g} 0 {T_EDGE_S / 10:g}")
    charge_checks = {}
    if both:
        params["td_hs"] = td_hs
        stimulus.extend(_pulse_load("hs", td_hs, lines, charge_checks))
    stimulus.extend(_pulse_load("ls", td_ls, lines, charge_checks))
    lines.add(*_meas("ea_out_min_v", "MIN", "v(xdut.ea_out)", 0.0, t_end))
    lines.add(*_meas("vdrv_dc_v", "FIND", "v(vdrv)", T_LOAD_START_S))
    lines.add(*_meas("iq_a", "AVG", "i(Vvin)", t_noload0, T_LOAD_START_S, sign=-1.0))
    lines.add(*_meas("vdrv_noload_min_v", "MIN", "v(vdrv)", t_noload0, T_LOAD_START_S))
    lines.add(*_meas("vdrv_noload_max_v", "MAX", "v(vdrv)", t_noload0, T_LOAD_START_S))
    lines.rail_peak(T_LOAD_START_S, t_end)
    # Grade the same loaded peak against the design target and the device window.
    lines.exprs["vdrv_loaded_peak_v"] = "vdrv_peak_v"
    lines.add(*_meas("vdrv_min_v", "MIN", "v(vdrv)", t_meas0, t_end))
    lines.add(*_meas("vdrv_max_v", "MAX", "v(vdrv)", t_meas0, t_end))
    lines.add(*_meas("vdrv_mean_v", "AVG", "v(vdrv)", t_meas0, t_end))
    lines.add(*_meas("iq_switch_a", "AVG", "i(Vvin)", t_meas0, t_end, sign=-1.0))
    lines.let("hs_drive", "v(vin) - v(vhs_lo)")
    lines.add(*_meas("hs_drive_min_v", "MIN", "hs_drive", t_meas0, t_end))
    lines.add(*_meas("hs_drive_max_v", "MAX", "hs_drive", t_meas0, t_end))
    for agg in ("min", "max"):
        lines.add(*_meas(f"vhs_lo_noload_{agg}_v", agg.upper(), "v(vhs_lo)", t_noload0, T_LOAD_START_S))
        lines.add(*_meas(f"vhs_lo_{agg}_v", agg.upper(), "v(vhs_lo)", t_meas0, t_end))
    for dev in devices:
        lines.add(*terminal_lines(dev, "tran", None, None))
    load_name = "both gate charges" if both else "the LS gate charge alone"
    timing = f"LS at {td_ls * 1e6:g} us"
    if both:
        timing = f"HS at {td_hs * 1e6:g} us, {timing}"
    claim = (
        f"VDRV rail of design/vdrv_clamp.sch under a 2 MHz pulsed load modelling {load_name}. "
        f"Each point uses turn-on charge from powerstage record {POWERSTAGE_RECORD} (#24) "
        "at matching process, temperature and VIN, drive min(VIN, 5 V). "
        "The charge stays fixed when the rail droops, correcting the earlier C x instantaneous VDRV load. "
        f"Fixed current Q/(plateau + rise) for {T_EDGE_S * 1e9:g} ns with "
        f"{PULSE_RISE_S * 1e12:g} ps edges, {timing}, repeated every {period * 1e9:g} ns. "
        f"Each sensed current integral must match Q within {CHARGE_TOLERANCE_PC:g} pC. "
        "Peak over all loaded cycles graded against both 5.0 V and 5.5 V. "
        "VDRV and VIN minus VDRV min/max over the last "
        f"{NCYCLES_MEAS} of {NCYCLES} cycles after the load starts at "
        f"{T_LOAD_START_S * 1e6:g} us; no-load rail and quiescent current over "
        f"the {T_LOAD_START_S * 1e6:g} us before it; every clamp device's signed terminals over the "
        f"whole run against spec sec. 0.6. VREF is an ideal {VREF_V:g} V."
    )
    return _tb(
        directory=TESTBENCH_DIR,
        name=f"vdrv-clamp-rail-pulse-{load}",
        netlist=TESTBENCH_DIR / f"vdrv_rail_pulse_{load}.spice",
        description="VDRV clamp: rail under the 2 MHz gate-charge load, C-full",
        claim=claim,
        netlist_provenance="schematic (design/vdrv_clamp.spice, klt netlist of design/vdrv_clamp.sch, copied verbatim into the fragment)",
        nominal_supply_v=buck.NOMINAL_VIN_V,
        supply_tolerance=0.0,
        temperatures_c=buck.TEMPERATURES_C,
        corners=buck.PROCESS_CORNERS,
        analyses=tuple(lines.all()),
        measure=dict(lines.exprs),
        params=params,
        point_params=point_params,
        checks={**_checks_for(lines, devices), **charge_checks},
        options=(),
        netlist_bytes=_fragment(stimulus),
    )


def _checks_for(lines: _Lines, devices: list[dict]) -> dict[str, dict]:
    """The rail rows an experiment measures (a row nothing measures would be
    skipped silently by the grader) plus every device's terminal rows."""
    measured = set(lines.exprs)
    if "vdrv_excess_v" in measured:
        # The full transient peak covers the narrower steady-state window.
        measured.discard("vdrv_max_v")
    return {
        **{k: v for k, v in rail_checks().items() if k in measured},
        **terminal_checks(devices),
    }


def _dc_experiment() -> Testbench:
    """The rail at no load: ``.op`` at each point. Rail, quiescent current and
    every device terminal at the operating point."""
    devices = mos_devices()
    lines = _Lines("op")
    for name, expr in (
        ("vdrv_dc_v", "v(vdrv)"), ("iq_a", "-i(Vvin)"), ("fb_v", "v(xdut.fb)"),
        ("ea_out_min_v", "v(xdut.ea_out)"),
        ("ea_out_v", "v(xdut.ea_out)"), ("vdrv_max_v", "v(vdrv)"), ("vdrv_min_v", "v(vdrv)"),
    ):
        lines.exprs[name] = expr
    for dev in devices:
        lines.add(*terminal_lines(dev, "op", None, None))
    stimulus = [f"Vvin vin 0 {{vdd_val}}", *_dut_and_reference(), _nodeset()]
    return _tb(
        directory=TESTBENCH_DIR,
        name="vdrv-clamp-rail-dc",
        netlist=TESTBENCH_DIR / "vdrv_rail_dc.spice",
        description="VDRV clamp: no-load rail and quiescent current, C-full",
        claim=(
            "VDRV rail of design/vdrv_clamp.sch at no load (operating point) at "
            "every C-full point, with the clamp's quiescent current from VIN "
            "(bias, OTA and feedback divider included; no switching load) and "
            "every clamp device's signed terminals against spec sec. 0.6. "
            f"VREF is an ideal {VREF_V:g} V."
        ),
        netlist_provenance="schematic (design/vdrv_clamp.spice, klt netlist of design/vdrv_clamp.sch, copied verbatim into the fragment)",
        nominal_supply_v=buck.NOMINAL_VIN_V,
        supply_tolerance=0.0,
        temperatures_c=buck.TEMPERATURES_C,
        corners=buck.PROCESS_CORNERS,
        analyses=tuple(lines.all()),
        measure=dict(lines.exprs),
        params={},
        checks=_checks_for(lines, devices),
        options=(),
        netlist_bytes=_fragment(stimulus),
    )


def _ready_times(lines: _Lines) -> None:
    """First rise and sustained readiness can differ if the rail dips again."""
    lines.let("headroom", "v(vdrv) - ready_v")
    lines.let("vdrv_final_v", "v(vdrv)[length(time)-1]")
    # Guard WHEN so a rail that never gets there still produces a record.
    lines.let("t_first_s", "-1")
    lines.let("t_ready_s", "-1")
    lines.add([
        "if vecmax(headroom) > 0",
        "meas tran t_first_s WHEN headroom=0 RISE=1",
        "end",
        "if vdrv_final_v > ready_v",
        "meas tran t_ready_s WHEN headroom=0 RISE=LAST",
        "end",
    ], {key: key for key in ("ready_v", "t_first_s", "t_ready_s", "vdrv_final_v")})


def _ramp_experiment(mode: str, step: float = RAMP_STEP_S) -> Testbench:
    """VIN start-up (0 -> VIN at 1 V/us) or the line step (3.0 -> 5.5 V at
    1 V/us). Peak rail and the time above 5.0 V and above 5.5 V over the whole
    run; every device terminal over the whole run."""
    devices = mos_devices()
    if mode in ("startup", "ready"):
        t_ramp0 = STARTUP_DELAY_S
        t_end = (READY_STOP_S if mode == "ready"
                 else STARTUP_DELAY_S + STEP_TO_V / VSLEW_V_PER_S + RAMP_TAIL_S)
        pwl = f"Vvin vin 0 pwl(0 0 {STARTUP_DELAY_S:g} 0 {{t_ramp0 + vdd_val/vslew}} {{vdd_val}} {t_end:g} {{vdd_val}})"
        params = {"vslew": VSLEW_V_PER_S, "t_ramp0": STARTUP_DELAY_S}
        claim = (
            "VDRV rail of design/vdrv_clamp.sch through VIN start-up: 0 V to the "
            f"point's VIN at {VSLEW_V_PER_S / 1e6:g} V/us (spec sec. 0.4 power-on "
            f"slew), held for {RAMP_TAIL_S * 1e6:g} us after the ramp. Peak rail "
            "and sampled time above 5.0 V and above 5.5 V over the whole run; "
            "every clamp device's signed terminals against spec sec. 0.6. "
            f"VREF is an ideal {VREF_V:g} V."
        )
        name, desc = "vdrv-clamp-vin-startup", "VDRV clamp: VIN start-up ramp, C-full"
        netlist = "vdrv_vin_startup.spice"
        if mode == "ready":
            name, desc = "vdrv-clamp-vin-ready", "VDRV clamp: unloaded rail readiness, C-full"
            netlist = "vdrv_vin_ready.spice"
            claim = (
                "No-load VDRV with ideal 1.20 V VREF from t=0. Times in seconds from "
                f"transient t=0; VIN begins its 1 V/us ramp at {STARTUP_DELAY_S * 1e6:g} us. "
                "Ready threshold = min(final VIN - 0.10 V, 4.80 V). t_first_s is the first "
                "rising crossing; t_ready_s is the last rising crossing if the rail stays "
                f"above threshold through {t_end * 1e6:g} us. -1 means no such crossing "
                "in the observation window. No UVLO, EN, gate load or VOUT is modeled."
            )
    else:
        t_ramp0 = STEP_START_S
        t_end = STEP_START_S + (STEP_TO_V - STEP_FROM_V) / VSLEW_V_PER_S + RAMP_TAIL_S
        pwl = (
            f"Vvin vin 0 pwl(0 {STEP_FROM_V:g} {STEP_START_S:g} {STEP_FROM_V:g} "
            f"{{t_ramp0 + (vstep_to - vstep_from)/vslew}} {{vstep_to}} {t_end:g} {{vstep_to}})"
        )
        params = {"vslew": VSLEW_V_PER_S, "t_ramp0": STEP_START_S,
                  "vstep_from": STEP_FROM_V, "vstep_to": STEP_TO_V}
        claim = (
            f"VDRV rail of design/vdrv_clamp.sch through the line step {STEP_FROM_V:g} -> "
            f"{STEP_TO_V:g} V at {VSLEW_V_PER_S / 1e6:g} V/us (the spec sec. 0.2 line "
            f"slew; a larger step than TRAN-LINE's endpoints), settled {STEP_START_S * 1e6:g} us "
            f"before the ramp and held {RAMP_TAIL_S * 1e6:g} us after it. Peak rail "
            "and sampled time above 5.0 V and above 5.5 V over the whole run; "
            "every clamp device's signed terminals against spec sec. 0.6. "
            f"VREF is an ideal {VREF_V:g} V."
        )
        name, desc = "vdrv-clamp-vin-step", "VDRV clamp: 3.0 -> 5.5 V line step at 1 V/us"
        netlist = "vdrv_vin_step.spice"
    lines = _Lines("set wr_singlescale", f"tran {step:g} {t_end:g} 0 {step:g}")
    lines.add(*_meas("ea_out_min_v", "MIN", "v(xdut.ea_out)", 0.0, t_end))
    lines.add(*_meas("vdrv_settled_v", "FIND", "v(vdrv)", t_ramp0 - 0.1e-6))
    lines.rail_peak(0.0, t_end)
    lines.let("rail_over_target", f"v(vdrv) - {VDRV_TARGET_V:g}")
    lines.add(*_meas("vdrv_over_target_v", "MAX", "rail_over_target", 0.0, t_end))
    lines.add(*_meas("vdrv_min_v", "MIN", "v(vdrv)", t_ramp0, t_end))
    lines.add(*_meas("vdrv_end_v", "FIND", "v(vdrv)", t_end - 0.05e-6))
    lines.add(*_above("v(vdrv)", VDRV_TARGET_V, "t_above_5v0_s", t_end))
    lines.add(*_above("v(vdrv)", VGS_LIMIT_V, "t_above_5v5_s", t_end))
    lines.add(*_above("v(vin)", VDRV_TARGET_V, "t_vin_above_5v0_s", t_end))
    lines.add(*_above("v(vin)", VGS_LIMIT_V, "t_vin_above_5v5_s", t_end))
    lines.add(*_meas("iq_a", "AVG", "i(Vvin)", t_end - 0.5e-6, t_end - 0.05e-6, sign=-1.0))
    for dev in devices:
        lines.add(*terminal_lines(dev, "tran", None, None))
    stimulus = [pwl, *_dut_and_reference(), "B_hsl vhs_lo 0 V = v(vin) - v(vdrv)"]
    checks = _checks_for(lines, devices)
    if mode in ("startup", "ready"):
        del checks["vdrv_min_v"]  # the window starts at VIN = 0: no floor applies
    if mode == "ready":
        stimulus.append(".csparam ready_v = {min(vdd_val - 0.10, 4.80)}")
        _ready_times(lines)
    return _tb(
        directory=TESTBENCH_DIR,
        name=name,
        netlist=TESTBENCH_DIR / netlist,
        description=desc,
        claim=(claim + f" Maximum transient timestep {step * 1e9:g} ns. "
               "Single-step values are observations. Compare the matched resolutions "
               "in records/README.md when interpreting threshold crossings."),
        netlist_provenance="schematic (design/vdrv_clamp.spice, klt netlist of design/vdrv_clamp.sch, copied verbatim into the fragment)",
        nominal_supply_v=buck.NOMINAL_VIN_V,
        supply_tolerance=0.0,
        temperatures_c=buck.TEMPERATURES_C,
        corners=buck.PROCESS_CORNERS,
        analyses=tuple(lines.all()),
        measure=dict(lines.exprs),
        params=params,
        checks=checks,
        options=(),
        netlist_bytes=_fragment(stimulus),
    )


#: The loop bench: DC load currents at which the loop is broken. They stand for
#: the average the 2 MHz pulses draw: none, the LS charge alone (about
#: 80 pC x 2 MHz) and both charges (about 340 pC x 2 MHz).
AC_LOADS_A = {"noload": 0.0, "ls": 0.16e-3, "both": 0.7e-3}
#: Loop-margin screen of this bench (a design criterion, not a spec row).
AC_PM_MIN_DEG = 45.0
BASELINE_DC_BUNDLE = EXPERIMENT_DIR / "corners" / "20261228-204827-9a9fc9a" / "frozen"
#: The one card edit the loop bench makes: the OTA's feedback gate moves to
#: its own node so a series source can sit between it and the divider tap.
AC_BREAK = ("XM_IN1 EA_D1 FB ", "XM_IN1 EA_D1 FB_IN ")


def _ac_experiment(baseline: bool = False) -> Testbench:
    """Double injection at the feedback gate. A zero-DC series voltage
    source closes the original wire. Drive that source, then drive a shunt
    current at the divider side, leaving both port impedances in circuit.
    The two excitations use the same transistor operating point.
    """
    source = DUT_PATH
    if baseline:
        archived = json.loads((BASELINE_DC_BUNDLE / "tb.json").read_text())
        source = BASELINE_DC_BUNDLE / archived["netlist"]
        block, sep, _ = source.read_text().partition("* ---- testbench stimulus")
        if not sep or hashlib.sha256(block.encode()).hexdigest() != archived["dut_sha256"]:
            raise ValueError("archived rail-dc fragment does not match its DUT hash")
    else:
        block = dut_block()
    if block.count(AC_BREAK[0]) != 1:
        raise ValueError(f"the loop bench needs exactly one {AC_BREAK[0]!r} card")
    stimulus = [
        "Vvin vin 0 {vdd_val}", f"Vref vref 0 {VREF_V:g}",
        f"Xdut {' '.join('0' if p == 'vgnd' else p for p in dut_ports(block))} {DUT_SUBCKT}",
        "Vinj xdut.fb_in xdut.fb DC 0 AC 1",
        "Iinj 0 xdut.fb DC 0 AC 0",
        "Iload vdrv 0 DC 0",
        _nodeset() + f" v(xdut.fb_in)={{min(vdd_val,{VDRV_TARGET_V:g})*{VREF_V / VDRV_TARGET_V:g}}}",
    ]
    lines: list[str] = []
    exprs: dict[str, str] = {}
    checks: dict[str, dict] = {}
    for tag, amps in AC_LOADS_A.items():
        lines += [
            f"alter iload dc = {amps:g}",
            "op",
            f"let const.{tag}_rail_v = v(vdrv)",
            f"let const.{tag}_ea_v = v(xdut.ea_out)",
            "alter @vinj[acmag] = 1",
            "alter @iinj[acmag] = 0",
            "ac dec 100 1 1g",
            "let const.gate_v = v(xdut.fb_in)",
            "let const.tap_v = v(xdut.fb)",
            "alter @vinj[acmag] = 0",
            "alter @iinj[acmag] = 1",
            "ac dec 100 1 1g",
            # With unit current injected into the tap, -i(Vinj) flows
            # into the gate. For unit series voltage gate_v - tap_v = 1.
            # Thus 1/(1+T) = gate_v - i(Vinj). Use -tap_v in the numerator
            # to avoid subtracting nearly equal voltages in dropout.
            "let lg = (i(Vinj) - tap_v)/(gate_v - i(Vinj))",
            "let lg_db = db(lg)",
            "let lg_ph = 180/pi*cph(lg)",
            "let lg_re = real(lg)",
            "let lg_im = imag(lg)",
            "set nobreak",
            f"echo BEGIN_LOOP {tag}",
            "print lg_re lg_im",
            f"echo END_LOOP {tag}",
            "let pm_v = (180 + lg_ph)*(lg_db ge 0) + 999*(lg_db lt 0)",
            "let fu_v = real(frequency)*(lg_db ge 0)",
            "let gm_v = lg_db*(lg_ph le -180) - 999*(lg_ph gt -180)",
            "let sens_v = db(1/(1 + lg))",
            f"meas ac {tag}_gain_db FIND lg_db AT=1",
            f"meas ac {tag}_fu_hz MAX fu_v",
            f"meas ac {tag}_pm_deg MIN pm_v",
            f"meas ac {tag}_g180_db MAX gm_v",
            f"meas ac {tag}_sens_db MAX sens_v",
        ]
        # each analysis makes its own plot: keep the scalars where every later
        # `let m_<name>` can see them
        lines += [f"let const.{tag}_{name} = {tag}_{name}"
                  for name in ("gain_db", "fu_hz", "pm_deg", "g180_db", "sens_db")]
        for name in ("rail_v", "ea_v", "gain_db", "fu_hz", "pm_deg", "g180_db", "sens_db"):
            exprs[f"{tag}_{name}"] = f"{tag}_{name}"
        checks[f"{tag}_pm_deg"] = {"min": AC_PM_MIN_DEG, "description": "loop-margin screen of this bench"}
        checks[f"{tag}_g180_db"] = {"max": -6.0, "description": "loop-margin screen: 6 dB gain margin"}
    netlist = (block.replace(*AC_BREAK).rstrip("\n") + "\n"
               + "* ---- testbench stimulus (sim/harness/vdrv.py) --------------------\n"
               + "\n".join(stimulus) + "\n").encode("utf-8")
    return _tb(
        directory=TESTBENCH_DIR,
        dut_source=source, dut_digest=hashlib.sha256(block.encode()).hexdigest(),
        name="vdrv-clamp-loop-ac-baseline" if baseline else "vdrv-clamp-loop-ac",
        netlist=TESTBENCH_DIR / "vdrv_loop_ac.spice",
        description="VDRV clamp: small-signal loop gain at three average loads, C-full",
        claim=(
            f"Small-signal loop gain of {source.relative_to(REPO_DIR)} at DC load currents of "
            + ", ".join(f"{a * 1e3:g} mA" for a in AC_LOADS_A.values())
            + " (no load, representative mean LS current, representative mean combined current). The DUT copy "
            "has one edit: M_IN1's gate is split from FB and reconnected by a 0 V DC source. "
            "Drive that series source with 1 V AC and measure tap_v and gate_v. Then short the "
            "source, inject 1 A AC into the tap, and measure i(Vinj) from gate to tap. "
            "T = (i(Vinj) - tap_v)/(gate_v - i(Vinj)), including port loading in both directions. "
            "Complex T is printed from 1 Hz to 1 GHz for crossing interpolation. The scalar "
            "pm_deg is a screening minimum over |T| >= 1 (999: no sampled gain >= 1, fu 0 Hz); "
            "g180_db the largest |T| where the "
            "phase is at or beyond -180 deg (-999: never reached); sens_db the peak of |1/(1+T)|. "
            "Recorded and graded pm_deg / g180_db are the worse of that sampled scalar and the "
            "value interpolated at each crossing (harness.vdrv_margins); the log keeps the sampled one. "
            "It does not model the pulsed, large-signal behaviour. "
            f"VREF is an ideal {VREF_V:g} V."
        ),
        netlist_provenance=f"schematic ({source.relative_to(REPO_DIR)} with M_IN1's gate split for injection)",
        nominal_supply_v=buck.NOMINAL_VIN_V,
        supply_tolerance=0.0,
        temperatures_c=buck.TEMPERATURES_C,
        corners=buck.PROCESS_CORNERS,
        analyses=tuple(lines),
        measure=exprs,
        params={},
        checks=checks,
        options=(),
        netlist_bytes=netlist,
    )


def _tb(*, dut_source: Path = DUT_PATH, dut_digest: str | None = None, **fields) -> Testbench:
    """A hand-built :class:`Testbench` with its manifest captured in memory
    (the harness freezes it beside the fragment; no live ``tb.json`` exists
    for these generated benches)."""
    source_name = str(dut_source.relative_to(REPO_DIR))
    digest = dut_digest or dut_sha256()
    manifest = {
        "name": fields["name"], "description": fields["description"], "claim": fields["claim"],
        "netlist_provenance": fields["netlist_provenance"],
        "netlist": fields["netlist"].name,
        "corners": list(fields["corners"]), "temperatures_c": list(fields["temperatures_c"]),
        "params": {k: v for k, v in fields["params"].items()},
        "measure": sorted(fields["measure"]), "checks": sorted(fields["checks"]),
        "dut": source_name, "dut_sha256": digest,
        "evidence": {
            "record_kind": "characterization",
            "data_provenance": "simulated: ngspice over sky130 models, design/vdrv_clamp.spice verbatim",
            "extra": {
                "dut_netlist": source_name,
                "dut_sha256": digest,
                "fragment_sha256_covers": "DUT block + stimulus: the frozen fragment is the DUT verbatim plus the bench",
            },
            "notes": [
                "VREF is an ideal 1.20 V source: the block's own reference is not designed yet (DR-0001 residual 1).",
            ],
        },
    }
    if fields["name"].startswith("vdrv-clamp-loop-ac"):
        manifest["evidence"]["data_provenance"] = "simulated: ngspice over sky130 models; " + fields["netlist_provenance"]
        manifest["evidence"]["extra"]["fragment_sha256_covers"] = (
            "DUT with M_IN1 gate split for double injection, plus stimulus")
    elif "vhs_lo_min_v" in fields["measure"]:
        manifest["evidence"]["notes"].append(
            "The high-side gate drive is reported as VIN minus the HS low rail, "
            "here the ideal level-shifted copy of VDRV (v(vin)-v(vdrv)).")
    if "vdrv_excess_v" in fields["measure"]:
        manifest["evidence"]["notes"].append(
            "The 5.5 V check uses the maximum of VDRV minus 5.5 V before ngspice "
            "rounds the scalar peak. A positive vdrv_excess_v fails even when "
            "vdrv_peak_v prints as 5.5 V.")
    if "point_params" in fields:
        manifest["point_params"] = fields["point_params"]
        manifest["evidence"]["extra"]["gate_charge_source"] = f"sim/powerstage/records/{POWERSTAGE_RECORD}.md"
    fields["evidence"] = evidence.from_manifest(manifest["evidence"])
    fields["manifest_bytes"] = (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode("utf-8")
    return Testbench(**fields)


#: Experiment slug -> builder. Declared in the order the records are run.
EXPERIMENTS = {
    "rail-dc": _dc_experiment,
    "rail-pulse": lambda: _pulse_experiment("both"),
    "rail-pulse-ls": lambda: _pulse_experiment("ls"),
    "vin-startup": lambda: _ramp_experiment("startup"),
    "vin-ready": lambda: _ramp_experiment("ready", READY_STEP_S),
    "vin-ready-10ns": lambda: _ramp_experiment("ready", READY_STEP_S / 2),
    "vin-step": lambda: _ramp_experiment("step"),
    "vin-startup-1ns": lambda: _ramp_experiment("startup", RAMP_COARSE_STEP_S),
    "vin-step-1ns": lambda: _ramp_experiment("step", RAMP_COARSE_STEP_S),
    "vin-startup-0p25ns": lambda: _ramp_experiment("startup", RAMP_STEP_S / 2),
    "vin-step-0p25ns": lambda: _ramp_experiment("step", RAMP_STEP_S / 2),
}

#: Small-signal benches, apart from EXPERIMENTS: their fragment is an edited
#: copy of the DUT (not verbatim) and they grade no device terminal.
LOOP_EXPERIMENTS = {
    "loop-ac": _ac_experiment,
    "loop-ac-baseline": lambda: _ac_experiment(baseline=True),
}

#: The grid each experiment is judged against: the VIN axis it must cover.
AXIS_VIN = {
    "rail-dc": buck.VIN_POINTS_V,
    "loop-ac": buck.VIN_POINTS_V,
    "loop-ac-baseline": buck.VIN_POINTS_V,
    "rail-pulse": buck.VIN_POINTS_V,
    "rail-pulse-ls": (3.0, 5.5),
    "vin-startup": buck.VIN_POINTS_V,
    "vin-ready": buck.VIN_POINTS_V,
    "vin-ready-10ns": buck.VIN_POINTS_V,
    "vin-step": (STEP_VIN_V,),
    "vin-startup-1ns": buck.VIN_POINTS_V,
    "vin-step-1ns": (STEP_VIN_V,),
    "vin-startup-0p25ns": buck.VIN_POINTS_V,
    "vin-step-0p25ns": (STEP_VIN_V,),
}


def grid_for(experiment: str, corners=None) -> list[PvtPoint]:
    """The experiment's grid: C-full points whose VIN lies on the experiment's
    axis, in the core's stable order."""
    resolved = resolve_corners(list(corners) if corners else list(buck.PROCESS_CORNERS))
    full = buck.build_pvt_grid([c.name for c in resolved])
    axis = AXIS_VIN[experiment]
    return [p for p in full if any(abs(p.vdd - v) < 1e-9 for v in axis)]


def crossing_state(coarse: float, fine: float, limit: float, *, previous: float | None = None) -> str:
    """Screen a maximum against an inclusive limit, at the finest resolution.

    Three matched steps give the minimum refinement uncertainty of spec §0.4.
    This empirical screen alone does not bound the remaining solver error.
    Two steps retain the preliminary, widened two-sample interval.
    """
    change = abs(fine - coarse)
    if previous is None:
        lo, hi = min(coarse, fine) - change, max(coarse, fine) + change
    else:
        radius = max(change, abs(coarse - previous))
        lo, hi = fine - radius, fine + radius
    if lo > limit:
        return "above"
    if hi <= limit:
        return "below"
    return "open"


def ramp_timing(deck: str) -> tuple[float, float]:
    """Return the maximum step and stop time of a retained VDRV ramp deck."""
    tran = re.search(r"^\s*tran (\S+) (\S+) 0 (\S+)$", deck, re.MULTILINE)
    if tran is None:
        raise ValueError("missing VDRV ramp analysis")
    step, end, max_step = map(float, tran.groups())
    if not (0 < step == max_step < end):
        raise ValueError("expected matching output and maximum steps on the VDRV ramp")
    return step, end


def crossings(coarse_dir: Path, fine_dir: Path, finest_dir: Path | None = None) -> dict[str, dict[str, list[str]]]:
    """Classify each rail and signed-terminal check at every matched ramp point.

    Pass the bundles in decreasing timestep order. Read the device terminals
    from the archived fragment so later design edits cannot change the set.
    """
    bundles = [coarse_dir, fine_dir]
    if finest_dir is not None:
        bundles.append(finest_dir)
    _, states = read_ramp_results(bundles)
    return states


def read_ramp_results(bundles: list[Path]) -> tuple[
    dict[str, list[dict[str, float]]], dict[str, dict[str, list[str]]],
]:
    """Read matched ramps in decreasing timestep order and classify their checks."""
    manifests = [json.loads((b / "frozen" / "tb.json").read_text()) for b in bundles]
    manifest = manifests[0]
    fragment = (bundles[0] / "frozen" / manifest["netlist"]).read_bytes()
    points = {p.stem for p in bundles[0].glob("*.log")}
    if not points:
        raise ValueError(f"{bundles[0]}: no point logs")
    runs = []
    for bundle, other in zip(bundles, manifests):
        if (bundle / INCOMPLETE_MARKER).exists() or {p.stem for p in bundle.glob("*.log")} != points:
            raise ValueError(f"{bundle}: incomplete or mismatched ramp grid")
        if (any(other[k] != manifest[k] for k in ("name", "params", "netlist", "checks"))
                or (bundle / "frozen" / other["netlist"]).read_bytes() != fragment):
            raise ValueError(f"{bundle}: ramp inputs differ")
        runs.append({point: values for point, _, values in read_bundle_logs(bundle, points, other["measure"])})

    checks = rail_checks() | terminal_checks(mos_devices(fragment.decode()))
    by_point = {point: [run[point] for run in runs] for point in sorted(points)}
    out: dict[str, dict[str, list[str]]] = {}
    for point, measurements in by_point.items():
        previous_step = None
        previous_end = None
        for bundle in bundles:
            deck = bundle / f"{point}.spice"
            step, end = ramp_timing(deck.read_text())
            if previous_step is not None and (2 * step != previous_step or end != previous_end):
                raise ValueError(f"{deck}: expected matched ramps at successive half steps")
            previous_step, previous_end = step, end

        for name in manifest["checks"]:
            row = checks[name]
            # Mirror a minimum into a maximum, preserving inclusivity.
            sign, limit = (1, row["max"]) if "max" in row else (-1, -row["min"])
            values = [sign * m[name] for m in measurements]
            previous = values[0] if len(values) == 3 else None
            state = crossing_state(values[-2], values[-1], limit, previous=previous)
            state = {"above": "outside", "below": "inside"}.get(state, state)
            out.setdefault(name, {}).setdefault(state, []).append(point)
    return by_point, out


def _fleet_unit_error(unit: dict) -> str:
    status = unit.get("status", "unknown")
    if status != "pass":
        return f"klt sim unit {status}"
    if unit.get("timed_out"):
        return "klt sim unit timed out"
    return ""


def read_bundle_logs(
    bundle: Path, points: set[str], measure: list[str],
) -> Iterator[tuple[str, str, dict[str, float]]]:
    """Read simulator output and measurements from successful retained points.

    The fleet report supplies unit status and exit codes. For local bundles,
    validity depends on the diagnostics and measurements in the log.
    Successful points that violate a circuit limit are valid evidence.
    """
    report = bundle / FLEET_REPORT
    units = None
    if report.exists():
        units = {}
        for unit in json.loads(report.read_text())["units"]:
            point = unit["id"]
            if point in units:
                raise ValueError(f"{report}: {point}: duplicate fleet unit")
            units[point] = unit
        if missing := sorted(points - units.keys()):
            raise ValueError(f"{report}: {', '.join(missing)}: missing fleet unit(s)")
        if extra := sorted(units.keys() - points):
            raise ValueError(f"{report}: {', '.join(extra)}: unexpected fleet unit(s)")

    required = set(measure)
    for point in sorted(points):
        path = bundle / f"{point}.log"
        output = path.read_text()
        returncode = 0
        if units is not None:
            unit = units[point]
            if error := _fleet_unit_error(unit):
                raise ValueError(f"{path}: {error}")
            returncode = unit.get("exit_code")
        values, _, error = inspect_output(measure, output, returncode)
        if error:
            raise ValueError(f"{path}: {error}")
        if values.keys() != required:
            raise ValueError(f"{path}: unexpected measurements: {', '.join(sorted(values.keys() - required))}")
        yield point, output, values


def _judge(tb, point, unit: dict, log: str, deck_path: Path, log_path: Path) -> PointResult:
    """A fleet unit must pass both the simulator checks and the fleet checks."""
    result = judge_output(tb, point, log, unit.get("exit_code"),
                          unit.get("duration_s") or 0.0, deck_path, log_path)
    if reason := _fleet_unit_error(unit):
        result.status = "failed"
        result.message = f"{reason}: {result.message}" if result.message else reason
    return result


def submit_batch(tb, pdk: Pdk, points, bundle: Path, workspace: Path,
                 capacity_wait_s: int) -> tuple[list[PointResult], dict]:
    """The grid on the Spot fleet: one composed deck per point in a ``klt sim``
    ``decks`` request. Logs, decks and the report land in ``bundle``."""
    deck_dir = workspace / "decks"
    deck_dir.mkdir(parents=True, exist_ok=True)
    fragment = tb.include_path.name
    shutil.copyfile(tb.include_path, deck_dir / fragment)
    names = {str(absolute_path(tb.include_path)): fragment}
    texts, decks = {}, []
    for point in points:
        text = powerstage._batch_deck(compose_deck(tb, pdk, point, num_threads=1), pdk, names)
        texts[point.corner_id] = text
        (deck_dir / f"{point.corner_id}.spice").write_text(text)
        decks.append({"id": point.corner_id, "deck": f"decks/{point.corner_id}.spice",
                      "timeout_s": 600})
    request_path = workspace / "vdrv.request.json"
    init = powerstage._spiceinit_lines()
    if not init:
        raise ValueError(f"{buck.SPICEINIT_FILE}: missing ngspice settings")
    request_path.write_text(json.dumps({
        "backend": "batch",
        "models": {"pdk": pdk.variant},
        "decks": decks,
        "options": {"ngspice_init": init, "require_pdk_match": True},
        "batch": {"capacity_wait_s": int(capacity_wait_s)},
    }, indent=2) + "\n")
    outdir = workspace / "klt-sim"
    proc = subprocess.run(
        ["klt", "sim", str(request_path), "--backend", "batch", "--format", "json",
         "--wait-for-capacity", str(capacity_wait_s), "-o", str(outdir),
         "--report-out", str(bundle / FLEET_REPORT)],
        capture_output=True, text=True, check=False)
    if proc.returncode not in (0, 3, 4):
        raise RuntimeError(f"klt sim exited {proc.returncode}:\n{(proc.stdout + proc.stderr)[-4000:]}")
    report = json.loads(proc.stdout)
    units = {u["id"]: u for u in report.get("units", [])}
    results = []
    for point in points:
        unit = units.get(point.corner_id, {"status": "absent"})
        log = ""
        for stream in ("stdout", "stderr"):
            if unit.get(stream):
                source = outdir / point.corner_id / Path(unit[stream]).name
                if source.is_file():
                    log += source.read_text(errors="replace") + "\n"
        log_path = bundle / f"{point.corner_id}.log"
        log_path.write_text(log)
        deck_path = bundle / f"{point.corner_id}.spice"
        deck_path.write_text(texts[point.corner_id])
        results.append(_judge(tb, point, unit, log, deck_path, log_path))
    return results, report


def run_experiment(
    experiment: str,
    *,
    jobs: int = 1,
    corners=None,
    no_write: bool = False,
    workdir: str | Path | None = None,
    allow_toolchain_drift: bool = False,
    backend: str = "batch",
    capacity_wait_s: int = 600,
    supersedes: str = "",
    subset_reason: str = "",
    out=None,
) -> int:
    """Run one experiment over its grid and write its append-only record.

    Exit 0: the record's status is ``pass`` (or a ``--no-write`` run with
    every point ok and every limit met); 1: a limit failed or the bench
    refused to run; 2: a bad selection; 3: toolchain drift.
    """
    out = out if out is not None else sys.stdout
    if backend not in ("local", "batch"):
        print(f"error: unknown backend {backend!r}", file=sys.stderr)
        return 2
    builders = {**EXPERIMENTS, **LOOP_EXPERIMENTS}
    if experiment not in builders:
        print(f"error: unknown experiment {experiment!r}; known: {', '.join(builders)}",
              file=sys.stderr)
        return 2
    try:
        points = grid_for(experiment, corners)
    except (KeyError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        tb = builders[experiment]()
    except (OSError, ValueError, KeyError, EOFError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    try:
        validate_netlist(tb)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    try:
        pdk, ngspice, toolchain = buck.resolve_environment(allow_toolchain_drift)
    except buck.SmokeSkip as exc:
        print(f"FAIL: simulation stage -- {exc}", file=out)
        return 1
    except buck.SmokeRefused as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code
    missing = buck.missing_corner_sections(pdk.model_lib.read_text(), [p.corner.name for p in points])
    if missing:
        print(f"error: {pdk.model_lib} declares no .lib section(s) {', '.join(missing)}", file=sys.stderr)
        return 1

    if not no_write and not subset_reason_ok(tb, points, subset_reason, AXIS_VIN[experiment]):
        return 2
    if supersedes and not record_exists(EXPERIMENT_DIR, supersedes):
        print(f"error: --supersedes {supersedes!r} names no record", file=sys.stderr)
        return 2
    started = _dt.datetime.now(_dt.timezone.utc)
    workspace = buck._allocate_workspace(workdir or EXPERIMENT_DIR / "_build")
    print(f"scratch workspace: {workspace}", file=out)
    print(f"grid: {len(points)} point(s) on {backend}; DUT {tb.evidence.extra['dut_netlist']} "
          f"sha256 {tb.evidence.extra['dut_sha256'][:12]}", file=out)
    bundle = workspace
    if not no_write:
        git = git_provenance(REPO_DIR)
        record_id, bundle = reserve_record_id(REPO_DIR, EXPERIMENT_DIR, started, git)
    try:
        freeze(tb, bundle / "frozen")
        if backend == "local":
            shutil.copyfile(buck.SPICEINIT_FILE, workspace / ".spiceinit")
            results = run_grid(tb, pdk, points, workspace, jobs=jobs, num_threads=1, log_dir=bundle)
        else:
            results, report = submit_batch(tb, pdk, points, bundle, workspace, capacity_wait_s)
            pins = toolchain_mod.load_pins(powerstage.SIM_DIR)
            worker_pdk, ngspice, drifts = powerstage.batch_environment(report, pins)
            toolchain = toolchain_mod.summary(drifts, pins, allowed=allow_toolchain_drift)
            if drifts and not allow_toolchain_drift:
                if not no_write:
                    mark_incomplete(bundle, "fleet toolchain drift: " + toolchain_mod.format_drifts(drifts))
                print(toolchain_mod.format_drifts(drifts), file=sys.stderr)
                return 3
            remote = (report.get("environment") or {}).get("remote") or {}
            tb.evidence.extra["fleet_job"] = (
                f"klt sim decks job {remote.get('job_id')} on {remote.get('instance_type')}; "
                f"report {FLEET_REPORT} in the bundle")
        if experiment in LOOP_EXPERIMENTS:
            from . import vdrv_margins  # imports this module

            vdrv_margins.grade_at_crossings(results)
        analysis = analyze_results(tb, points, results, allow_unswept_axes=True)
        _print(results, analysis, out)
        if no_write:
            print("--no-write: nothing recorded", file=out)
            ok = (analysis["reconciliation"]["complete"] and analysis["n_ok"] == len(points)
                  and not analysis["failures"])
            return 0 if ok else 1
        wall = (_dt.datetime.now(_dt.timezone.utc) - started).total_seconds()
        record = build_record(
            tb, pdk, points, results, ngspice, REPO_DIR, record_id,
            started.isoformat(), wall, claim=tb.claim, git=git, toolchain=toolchain,
            evidence_dir=bundle, required_supplies=AXIS_VIN[experiment],
            supersedes=supersedes, subset_reason=subset_reason.strip(),
        )
        if backend == "batch":
            record["environment"]["pdk"] = worker_pdk
        if "t_ready_s" in tb.measure:
            record["point_columns"] = {
                "Threshold (V)": "ready_v", "First rise (s)": "t_first_s",
                "Ready through end (s)": "t_ready_s", "End rail (V)": "vdrv_final_v",
            }
        if tb.point_params:
            record["point_columns"] = {
                "No-load VDRV (V)": "vdrv_dc_v", "No-load HS low (V)": "vhs_lo_noload_min_v",
                "VDRV min (V)": "vdrv_min_v", "VDRV max (V)": "vdrv_max_v",
                "HS low min (V)": "vhs_lo_min_v", "HS low max (V)": "vhs_lo_max_v",
                "Loaded peak (V)": "vdrv_loaded_peak_v",
            }
            for tag in ("hs", "ls"):
                if f"q_{tag}_target_pc" in tb.measure:
                    record["point_columns"][f"Q {tag.upper()} (pC)"] = f"q_{tag}_target_pc"
        write_netlist_snapshot(tb, EXPERIMENT_DIR, record_id)
        path = write_record(record, EXPERIMENT_DIR)
    except BaseException as exc:
        if not no_write:
            mark_incomplete(bundle, f"run aborted: {type(exc).__name__}: {exc}")
        if isinstance(exc, (OSError, RuntimeError, ValueError)):
            print(f"error: {exc}", file=sys.stderr)
            return 1
        raise
    finalize_bundle(bundle)
    print(f"wrote {path}", file=out)
    print(f"raw logs and decks: {bundle}", file=out)
    return 0 if record["status"] in ("pass", "characterized") else 1


def _print(results, analysis, out) -> None:
    print(f"{analysis['n_ok']}/{len(results)} points ok", file=out)
    for r in results:
        if r.status != "ok":
            print(f"  {r.point.corner_id}: {r.status}: {r.message}", file=out)
    rail = [f for f in analysis["failures"]
            if not f["measurement"].startswith("xm_")]
    for failure in rail:
        print(f"FAIL: {describe_failure(failure)}", file=out)
    other = len(analysis["failures"]) - len(rail)
    if other:
        print(f"  ({other} device-terminal limit failure(s) in all)", file=out)
