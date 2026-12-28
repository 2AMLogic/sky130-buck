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
import hashlib
import json
import re
import sys
from pathlib import Path

from . import buck
from . import toolchain as toolchain_mod
from .corners import PvtPoint, resolve_corners
from .pdk import Pdk
from .report import (
    finalize_bundle,
    git_provenance,
    build_record,
    mark_incomplete,
    reserve_record_id,
    write_netlist_snapshot,
    write_record,
)
from .runner import run_grid
from .testbench import Testbench, freeze, validate_netlist

REPO_DIR = Path(__file__).resolve().parent.parent.parent
DUT_PATH = REPO_DIR / "design" / "vdrv_clamp.spice"
EXPERIMENT_DIR = REPO_DIR / "sim" / "vdrv-clamp"
TESTBENCH_DIR = EXPERIMENT_DIR / "testbench"
DUT_SUBCKT = "vdrv_clamp"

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
#: Gate-charge load of the pulsed benches (DR-0001 section 4.1 feasibility
#: sizing, HS 30 mm / LS 10 mm at L = 0.5 um: ~60 pF / ~20 pF): the charge
#: drawn per cycle is C_gate x VDRV, delivered as a rectangular current pulse
#: of Q / T_EDGE over the 5 ns edge. Issue #24 measures the real charge; its
#: numbers are not on ``main`` at the time of writing, so the section 4.1
#: capacitances are used and the record says so.
C_GATE_HS_F = 60e-12
C_GATE_LS_F = 20e-12
T_EDGE_S = 5e-9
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
RAMP_STEP_S = 2e-9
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

_MOS_RE = re.compile(
    r"^(XM_(\w+))\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+sky130_fd_pr__(n|p)fet_g5v0d10v5\b",
    re.MULTILINE,
)


def dut_sha256() -> str:
    return hashlib.sha256(dut_block().encode("utf-8")).hexdigest()


def dut_block() -> str:
    """The committed design netlist, verbatim (``klt netlist --block`` output
    of ``design/vdrv_clamp.sch``). A missing file is refused before any
    launch."""
    if not DUT_PATH.is_file():
        raise FileNotFoundError(f"design netlist {DUT_PATH} does not exist")
    return DUT_PATH.read_text(encoding="utf-8")


def mos_devices(block: str | None = None) -> list[dict]:
    """Every MOSFET instance of the DUT netlist in netlist order:
    ``{name, d, g, s, b, kind}`` with ``kind`` ``nfet`` / ``pfet`` and the
    name lower-cased (the measurement prefix)."""
    out = []
    for m in _MOS_RE.finditer(block if block is not None else dut_block()):
        out.append(
            {"name": m.group(1).lower(), "d": m.group(3), "g": m.group(4),
             "s": m.group(5), "b": m.group(6), "kind": m.group(7) + "fet"}
        )
    if not out:
        raise ValueError("the DUT netlist declares no *_g5v0d10v5 MOSFET")
    return out


#: The DUT's pins are the bench's own nodes (not inside ``xdut``); every
#: other DUT node is. Ground is the literal ``0``.
DUT_PORTS = {"vin": "vin", "vref": "vref", "vdrv": "vdrv"}


def _node(dev: dict, pin: str) -> str:
    node = dev[pin].lower()
    if node == "0":
        return "0"
    return f"v({DUT_PORTS.get(node, 'xdut.' + node)})"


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
        "vdrv_dc_v": {"max": VDRV_TARGET_V, "description": "spec DEV/VABS design target: VDRV <= 5.0 V at every VIN"},
        "vdrv_max_v": {"max": VGS_LIMIT_V, "description": "spec 0.6 power-gate window, upper end (5.5 V)"},
        "vdrv_min_v": {"min": 2.5, "description": "reported floor for the 3.0 V drive (the binding R_on point)"},
        "vdrv_peak_v": {"max": VGS_LIMIT_V, "description": "spec 0.6 power-gate window over the ramp, upper end (5.5 V)"},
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
        f"Xdut vin vref vdrv {DUT_SUBCKT}",
        f"Vref vref 0 {VREF_V:g}",
    ]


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

    def all(self) -> list[str]:
        """The control block: analysis, then every ``let`` (vector definitions
        go first so each has the analysis plot's own scale before any
        ``meas`` touches the current plot), then the ``meas`` lines."""
        return self.head + self.lets + self.lines


def _pulse_load(cg: str, cmd: str, td: float) -> list[str]:
    """One gate-charge load: a rectangular current pulse of Q / T_EDGE with
    Q = C_gate x VDRV (the charge of charging that gate to the rail), shaped
    by a PULSE voltage so the timing is the deck's own."""
    return [
        f"Vcmd_{cmd} cmd_{cmd} 0 PULSE(0 1 {{td_{cmd}}} 1p 1p {{tedge}} {{1/fsw}})",
        f"B_{cmd} vdrv 0 I = {cg}*v(vdrv)/tedge*v(cmd_{cmd})",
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
    t_noload0 = T_LOAD_START_S - 1.0e-6
    td_hs = T_LOAD_START_S
    td_ls = T_LOAD_START_S + 0.5 * period
    params = {
        "fsw": FSW_HZ, "tedge": T_EDGE_S, "td_hs": td_hs, "td_ls": td_ls,
        "cg_hs": C_GATE_HS_F if both else 0.0, "cg_ls": C_GATE_LS_F,
    }
    stimulus = [
        f"Vvin vin 0 {{vdd_val}}",
        *_dut_and_reference(),
        "B_hsl vhs_lo 0 V = v(vin) - v(vdrv)",
        f".param td_hs={td_hs:g} td_ls={td_ls:g} fsw={FSW_HZ:g} tedge={T_EDGE_S:g}",
        f".param cg_hs={C_GATE_HS_F if both else 0.0:g} cg_ls={C_GATE_LS_F:g}",
        *_pulse_load("cg_hs", "hs", td_hs),
        *_pulse_load("cg_ls", "ls", td_ls),
    ]
    devices = mos_devices()
    lines = _Lines("set wr_singlescale", f"tran {T_EDGE_S / 10:g} {t_end:g} 0 {T_EDGE_S / 10:g}")
    lines.add(*_meas("vdrv_dc_v", "FIND", "v(vdrv)", T_LOAD_START_S))
    lines.add(*_meas("iq_a", "AVG", "i(Vvin)", t_noload0, T_LOAD_START_S, sign=-1.0))
    lines.add(*_meas("vdrv_noload_min_v", "MIN", "v(vdrv)", t_noload0, T_LOAD_START_S))
    lines.add(*_meas("vdrv_noload_max_v", "MAX", "v(vdrv)", t_noload0, T_LOAD_START_S))
    lines.add(*_meas("vdrv_min_v", "MIN", "v(vdrv)", t_meas0, t_end))
    lines.add(*_meas("vdrv_max_v", "MAX", "v(vdrv)", t_meas0, t_end))
    lines.add(*_meas("vdrv_mean_v", "AVG", "v(vdrv)", t_meas0, t_end))
    lines.add(*_meas("iq_switch_a", "AVG", "i(Vvin)", t_meas0, t_end, sign=-1.0))
    lines.let("hs_drive", "v(vin) - v(vhs_lo)")
    lines.add(*_meas("hs_drive_min_v", "MIN", "hs_drive", t_meas0, t_end))
    lines.add(*_meas("hs_drive_max_v", "MAX", "hs_drive", t_meas0, t_end))
    for dev in devices:
        lines.add(*terminal_lines(dev, "tran", None, None))
    charge = (C_GATE_HS_F if both else 0.0) + C_GATE_LS_F
    claim = (
        f"VDRV rail of design/vdrv_clamp.sch under a 2 MHz pulsed load modelling "
        f"{'both power-gate charges (HS 60 pF + LS 20 pF, DR-0001 sec. 4.1)' if both else 'the low-side gate charge alone (20 pF, DR-0001 sec. 4.1)'}, "
        f"each as a rectangular pulse of C x VDRV over {T_EDGE_S * 1e9:g} ns "
        f"({charge * 1e12:g} pF of gate in all). Rail min/max over the last "
        f"{NCYCLES_MEAS} of {NCYCLES} cycles after the load starts at "
        f"{T_LOAD_START_S * 1e6:g} us; no-load rail and quiescent current over "
        f"the 1 us before it; every clamp device's signed terminals over the "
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
        checks=_checks_for(lines, devices),
        options=(),
        netlist_bytes=_fragment(stimulus),
    )


def _checks_for(lines: _Lines, devices: list[dict]) -> dict[str, dict]:
    """The rail rows an experiment measures (a row nothing measures would be
    skipped silently by the grader) plus every device's terminal rows."""
    measured = set(lines.exprs)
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
        ("ea_out_v", "v(xdut.ea_out)"), ("vdrv_max_v", "v(vdrv)"), ("vdrv_min_v", "v(vdrv)"),
    ):
        lines.exprs[name] = expr
    for dev in devices:
        lines.add(*terminal_lines(dev, "op", None, None))
    stimulus = [f"Vvin vin 0 {{vdd_val}}", *_dut_and_reference()]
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


def _ramp_experiment(mode: str) -> Testbench:
    """VIN start-up (0 -> VIN at 1 V/us) or the line step (3.0 -> 5.5 V at
    1 V/us). Peak rail and the time above 5.0 V and above 5.5 V over the whole
    run; every device terminal over the whole run."""
    devices = mos_devices()
    if mode == "startup":
        t_ramp0 = STARTUP_DELAY_S
        t_end = STARTUP_DELAY_S + STEP_TO_V / VSLEW_V_PER_S + RAMP_TAIL_S
        pwl = f"Vvin vin 0 pwl(0 0 {STARTUP_DELAY_S:g} 0 {{t_ramp0 + vdd_val/vslew}} {{vdd_val}} {t_end:g} {{vdd_val}})"
        params = {"vslew": VSLEW_V_PER_S, "t_ramp0": STARTUP_DELAY_S}
        claim = (
            "VDRV rail of design/vdrv_clamp.sch through VIN start-up: 0 V to the "
            f"point's VIN at {VSLEW_V_PER_S / 1e6:g} V/us (spec sec. 0.4 power-on "
            f"slew), held for {RAMP_TAIL_S * 1e6:g} us after the ramp. Peak rail "
            "and time above 5.0 V and above 5.5 V over the whole run (0 s = never); "
            "every clamp device's signed terminals against spec sec. 0.6. "
            f"VREF is an ideal {VREF_V:g} V."
        )
        name, desc = "vdrv-clamp-vin-startup", "VDRV clamp: VIN start-up ramp, C-full"
        netlist = "vdrv_vin_startup.spice"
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
            "and time above 5.0 V and above 5.5 V over the whole run (0 s = never); "
            "every clamp device's signed terminals against spec sec. 0.6. "
            f"VREF is an ideal {VREF_V:g} V."
        )
        name, desc = "vdrv-clamp-vin-step", "VDRV clamp: 3.0 -> 5.5 V line step at 1 V/us"
        netlist = "vdrv_vin_step.spice"
    lines = _Lines("set wr_singlescale", f"tran {RAMP_STEP_S:g} {t_end:g} 0 {RAMP_STEP_S:g}")
    lines.add(*_meas("vdrv_settled_v", "FIND", "v(vdrv)", t_ramp0 - 0.1e-6))
    lines.add(*_meas("vdrv_peak_v", "MAX", "v(vdrv)", 0.0, t_end))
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
    return _tb(
        directory=TESTBENCH_DIR,
        name=name,
        netlist=TESTBENCH_DIR / netlist,
        description=desc,
        claim=claim,
        netlist_provenance="schematic (design/vdrv_clamp.spice, klt netlist of design/vdrv_clamp.sch, copied verbatim into the fragment)",
        nominal_supply_v=buck.NOMINAL_VIN_V,
        supply_tolerance=0.0,
        temperatures_c=buck.TEMPERATURES_C,
        corners=buck.PROCESS_CORNERS,
        analyses=tuple(lines.all()),
        measure=dict(lines.exprs),
        params=params,
        checks=_checks_for(lines, devices),
        options=(),
        netlist_bytes=_fragment(stimulus),
    )


def _tb(**fields) -> Testbench:
    """A hand-built :class:`Testbench` with its manifest captured in memory
    (the harness freezes it beside the fragment; no live ``tb.json`` exists
    for these generated benches)."""
    manifest = {
        "name": fields["name"], "description": fields["description"], "claim": fields["claim"],
        "netlist_provenance": fields["netlist_provenance"],
        "netlist": fields["netlist"].name,
        "corners": list(fields["corners"]), "temperatures_c": list(fields["temperatures_c"]),
        "params": {k: v for k, v in fields["params"].items()},
        "measure": sorted(fields["measure"]), "checks": sorted(fields["checks"]),
        "dut": "design/vdrv_clamp.spice", "dut_sha256": dut_sha256(),
        "evidence": {
            "record_kind": "characterization",
            "data_provenance": "simulated: ngspice over the pinned sky130 models, design/vdrv_clamp.spice verbatim",
            "extra": {
                "dut_netlist": "design/vdrv_clamp.spice (klt netlist --block of design/vdrv_clamp.sch)",
                "dut_sha256": dut_sha256(),
                "fragment_sha256_covers": "DUT block + stimulus: the frozen fragment is the DUT verbatim plus the bench",
            },
            "notes": [
                "VREF is an ideal 1.20 V source: the block's own reference is not designed yet (DR-0001 residual 1).",
                "Gate-charge load uses the DR-0001 sec. 4.1 capacitances (HS 60 pF, LS 20 pF); issue #24's measured charge is not on main.",
                "The high-side gate drive is reported as VIN minus the HS low rail, here the ideal level-shifted copy of VDRV (v(vin)-v(vdrv)).",
            ],
        },
    }
    fields["manifest_bytes"] = (json.dumps(manifest, indent=1, sort_keys=True) + "\n").encode("utf-8")
    return Testbench(**fields)


#: Experiment slug -> builder. Declared in the order the records are run.
EXPERIMENTS = {
    "rail-dc": _dc_experiment,
    "rail-pulse": lambda: _pulse_experiment("both"),
    "rail-pulse-ls": lambda: _pulse_experiment("ls"),
    "vin-startup": lambda: _ramp_experiment("startup"),
    "vin-step": lambda: _ramp_experiment("step"),
}

#: The grid each experiment is judged against: the VIN axis it must cover.
AXIS_VIN = {
    "rail-dc": buck.VIN_POINTS_V,
    "rail-pulse": buck.VIN_POINTS_V,
    "rail-pulse-ls": (3.0, 5.5),
    "vin-startup": buck.VIN_POINTS_V,
    "vin-step": (STEP_VIN_V,),
}


def grid_for(experiment: str, corners=None) -> list[PvtPoint]:
    """The experiment's grid: C-full points whose VIN lies on the experiment's
    axis, in the core's stable order."""
    resolved = resolve_corners(list(corners) if corners else list(buck.PROCESS_CORNERS))
    full = buck.build_pvt_grid([c.name for c in resolved])
    axis = AXIS_VIN[experiment]
    return [p for p in full if any(abs(p.vdd - v) < 1e-9 for v in axis)]


def run_experiment(
    experiment: str,
    *,
    jobs: int = 1,
    corners=None,
    no_write: bool = False,
    workdir: str | Path | None = None,
    allow_toolchain_drift: bool = False,
    out=None,
) -> int:
    """Run one experiment over its grid and write its append-only record.

    Exit 0: the record's status is ``pass`` (or a ``--no-write`` run with
    every point ok and every limit met); 1: a limit failed or the bench
    refused to run; 2: a bad selection; 3: toolchain drift.
    """
    out = out if out is not None else sys.stdout
    if experiment not in EXPERIMENTS:
        print(f"error: unknown experiment {experiment!r}; known: {', '.join(EXPERIMENTS)}",
              file=sys.stderr)
        return 2
    try:
        points = grid_for(experiment, corners)
    except (KeyError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        tb = EXPERIMENTS[experiment]()
    except (FileNotFoundError, ValueError) as exc:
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
        print(f"SKIP: simulation stage -- {exc}", file=out)
        return 0 if no_write else 1
    except buck.SmokeRefused as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code
    missing = buck.missing_corner_sections(pdk.model_lib.read_text(), [p.corner.name for p in points])
    if missing:
        print(f"error: {pdk.model_lib} declares no .lib section(s) {', '.join(missing)}", file=sys.stderr)
        return 1

    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    started = _dt.datetime.now(_dt.timezone.utc)
    git = git_provenance(REPO_DIR)
    workspace = buck._allocate_workspace(workdir or EXPERIMENT_DIR / "_build")
    print(f"scratch workspace: {workspace}", file=out)
    print(f"grid: {len(points)} point(s); DUT {DUT_PATH.name} sha256 {dut_sha256()[:12]}", file=out)
    if no_write:
        freeze(tb, workspace / "frozen")
        results = run_grid(tb, pdk, points, workspace, jobs=jobs, num_threads=1)
        _print(results, tb, points, out)
        print("--no-write: nothing recorded", file=out)
        ok = all(r.status == "ok" for r in results) and not _failures(tb, results, points)
        return 0 if ok else 1

    record_id, bundle = reserve_record_id(REPO_DIR, EXPERIMENT_DIR, started, git)
    try:
        freeze(tb, bundle / "frozen")
        results = run_grid(tb, pdk, points, workspace, jobs=jobs, num_threads=1, log_dir=bundle)
        _print(results, tb, points, out)
        wall = (_dt.datetime.now(_dt.timezone.utc) - started).total_seconds()
        record = build_record(
            tb, pdk, points, results, ngspice, REPO_DIR, record_id,
            started.isoformat(), wall, claim=tb.claim, git=git, toolchain=toolchain,
            evidence_dir=bundle, required_supplies=AXIS_VIN[experiment],
        )
        record["evidence"]["extra"]["dut_sha256"] = dut_sha256()
        write_netlist_snapshot(tb, EXPERIMENT_DIR, record_id)
        path = write_record(record, EXPERIMENT_DIR)
    except BaseException as exc:
        mark_incomplete(bundle, f"run aborted: {type(exc).__name__}: {exc}")
        raise
    finalize_bundle(bundle)
    print(f"wrote {path}", file=out)
    print(f"raw logs and decks: {bundle}", file=out)
    return 0 if record["status"] in ("pass", "characterized") else 1


def _failures(tb, results, points):
    from .report import analyze_results
    analysis = analyze_results(tb, points, results, allow_unswept_axes=True)
    return analysis["failures"] or (
        [] if analysis["reconciliation"]["complete"] and analysis["n_ok"] == len(results)
        else [{"measurement": "reconciliation", "kind": "incomplete", "value": None}]
    )


def _print(results, tb, points, out) -> None:
    from .report import analyze_results, describe_failure
    analysis = analyze_results(tb, points, results, allow_unswept_axes=True)
    print(f"{analysis['n_ok']}/{len(results)} points ok", file=out)
    for r in results:
        if r.status != "ok":
            print(f"  {r.point.corner_id}: {r.status}: {r.message}", file=out)
    rail = [f for f in analysis["failures"]
            if not f["measurement"].startswith(("m_", "t_")) or "above" in f["measurement"]]
    for failure in rail:
        print(f"FAIL: {describe_failure(failure)}", file=out)
    other = len(analysis["failures"]) - len(rail)
    if other:
        print(f"  ({other} device-terminal limit failure(s) in all)", file=out)
