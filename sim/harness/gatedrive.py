"""Gate-driver characterization: design/gate_driver driving design/half_bridge
over the buck's C-full grid and a set of inductor-like load currents.

BLOCK-SPECIFIC EXTENSION of the generic core (README.md, "Extension
points"). One deck is one PVT point at one load current; the decks are
composed here and transported by ``klt sim`` (a ``decks`` request) or run by
the local ngspice. Each deck measures the power FETs' corner thresholds
(DC), then six switching periods (transient), and prints the signed terminal
extrema of every MOS device in both netlists.

    parse_devices / voltage_domain_violations
                        the MOS cards of the netlists, and the structural
                        rule that no 1.8 V terminal is on VIN, SW or a gate
    compose_deck        one deck
    analyze             one point: thresholds, dead time, overlap, charge,
                        edges, delays, rail, supply currents, excursions
    run_gatedrive       the run and its append-only record

A characterization, not a claim against a spec row (``DT``, ``DEV`` and
``VABS`` stay proposed). :data:`METHOD` states which parts of the DR-0001
section 3.1 / spec section 0.4 dead-time method are applied.
"""

from __future__ import annotations

import bisect
import datetime as _dt
import gzip
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import buck, buckmeas, powerstage, stressmeas
from . import toolchain as toolchain_mod
from .report import finalize_bundle, git_provenance, mark_incomplete, reserve_record_id
from .runner import absolute_path, parse_measurements

SIM_DIR = Path(__file__).resolve().parent.parent
REPO = SIM_DIR.parent
EXPERIMENT_DIR = SIM_DIR / "gatedrive"
FRAGMENT = EXPERIMENT_DIR / "testbench" / "gatedrive.spice"
DRIVER = REPO / "design" / "gate_driver" / "gate_driver.spice"
BASELINE_ID = "20261229-165932-11dc50a"
BRIDGE = REPO / "design" / "half_bridge" / "half_bridge.spice"
LOCAL_PDK = "gatedrive.pdk.json"

#: Load currents at SW in amperes (positive: out of the half bridge).
LOADS_A = (-0.25, -0.05, 0.0, 0.05, 0.25)
TPER = 500e-9
T_RISE = 100e-9      # first command edge (PWM low -> high)
T_CMD_EDGE = 0.1e-9
T_HIGH = 250e-9 - T_CMD_EDGE
PERIODS = 6
TAIL_PERIODS = 3
FIRST_WINDOW_START = T_RISE - 50e-9
TSTOP = T_RISE + PERIODS * TPER
TSTEP = 0.25e-9
FINE_STEP = 0.05e-9
CMD_RISE, CMD_FALL = T_RISE, T_RISE + T_CMD_EDGE + T_HIGH
EDGE_PRE, EDGE_POST = 5e-9, 100e-9
# Late-period repeatability screen, in V and W.
SETTLING_LIMITS = {"vssh_min_v": 0.010, "vssh_max_v": 0.010, "hs_drive_max_v": 0.010,
                   "p_drive_w": 0.000050}
#: DR-0001 section 4.3 gate-drive line, and spec row DT (proposed).
DR0001_DRIVE_W = 2.0e-3
DT_MIN_S, DT_MAX_S, DT_Q_MAX_C = 3e-9, 20e-9, 0.25e-9
DRIVE_MAX_V = 5.0
#: VSSH regulator capacitor: cap_mim_m3_1 50 x 50 um, MF 80.
CVSSH_AREA_MM2 = 0.2

#: Spec section 0.6 signed windows: (min, max) volts.
WINDOWS = {
    "sky130_fd_pr__nfet_g5v0d10v5": {"vds": (0.0, 11.0), "vgs": (0.0, 5.5), "vbs": (-5.5, 0.0)},
    "sky130_fd_pr__pfet_g5v0d10v5": {"vds": (-11.0, 0.0), "vgs": (-5.5, 0.0), "vbs": (0.0, 5.5)},
    "sky130_fd_pr__nfet_01v8": {"vds": (0.0, 1.95), "vgs": (0.0, 1.95), "vbs": (-1.95, 0.30)},
    "sky130_fd_pr__pfet_01v8": {"vds": (-1.95, 0.0), "vgs": (-1.95, 0.0), "vbs": (-0.10, 1.95)},
}
PORTS = {"PWM": "pwm", "VIN": "vin_drv", "VDRV": "vdrv", "VDD18": "vdd18", "VREF": "vref",
         "HG": "hg", "LG": "lg", "VSSH": "vssh", "VGND": "0"}
HS_ID = "@m.xbridge.xhs.msky130_fd_pr__pfet_g5v0d10v5[id]"
LS_ID = "@m.xbridge.xls.msky130_fd_pr__nfet_g5v0d10v5[id]"
WAVE = (("pwm", "v(pwm)"), ("hg", "v(hg)"), ("lg", "v(lg)"), ("sw", "v(sw)"), ("vin", "v(vin_pwr)"),
        ("vssh", "v(vssh)"), ("id_hs", HS_ID), ("id_ls", LS_ID), ("i_vin", "i(vvin_drv)"),
        ("i_vdrv", "i(vvdrv)"), ("i_vdd18", "i(vvdd18)"), ("i_vref", "i(vvref)"),
        ("i_dhs", "@dhs[id]"), ("i_dls", "@dls[id]"), ("vg_shunt", "v(xdrv.vg)"))
WAVE_NAMES = ("t",) + tuple(n for n, _ in WAVE)
VTH_NAMES = ("vg", "i_ls", "i_hs")
NGSPICE_INIT = powerstage.NGSPICE_INIT

METHOD = (
    ("applied", "Corner-Vth on-intervals (DR-0001 section 3.1): each power FET counts as on while its gate drive "
     "(VGS of the LS, VSG of the HS) exceeds the threshold read at the same process corner and temperature from a "
     "DC sweep of one finger group (|VDS| = 50 mV, |ID| = 100 nA x W/L, VBS = 0, which represents every segment "
     "because the netlist ties bulk to source and all fingers are identical)."),
    ("applied", "Zero-overlap test on those on-intervals, with interpolated crossings between samples."),
    ("applied", "Direct channel current, UPPER bound only: the integral of min(forward HS channel current, forward "
     "LS channel current) over each commutation window. It is I_hi of DR-0001 section 3.1 with F = +inf (shared "
     "drain); I_lo (which needs every other SW current) is not computed, so a value above the limit would be "
     "inconclusive, not a failure."),
    ("not applied", "The spec section 0.4 numerical interval: no crossing-time uncertainty, no charge tolerance and "
     f"no joint event allocation. Maximum step {TSTEP * 1e9:g} ns (gear); a {FINE_STEP * 1e9:g} ns rerun of "
     "six points gives a step-sensitivity check."),
    ("not applied", "Extracted routing, package, mismatch, C-rc / C-skew sections, the joint high-duty check, idle "
     "restart, and any controller-commanded timing (the input is an ideal 1.8 V edge)."),
)


class BenchError(ValueError):
    """The netlists or a run cannot be used as written."""


# ---------------------------------------------------------------- netlist ---

def parse_devices(text: str) -> list[dict]:
    """The MOS cards of a ``klt netlist`` subckt: name, model and d/g/s/b."""
    lines: list[str] = []
    for raw in text.splitlines():
        if raw.startswith("+") and lines:
            lines[-1] += " " + raw[1:]
        else:
            lines.append(raw)
    out = []
    for line in lines:
        parts = line.split()
        if len(parts) > 5 and parts[0].startswith("X") and ("__nfet" in parts[5] or "__pfet" in parts[5]):
            if parts[5] not in WINDOWS:
                raise BenchError(f"{parts[0]}: no signed window for model {parts[5]}")
            out.append({"name": parts[0], "d": parts[1], "g": parts[2], "s": parts[3], "b": parts[4],
                        "model": parts[5]})
    if not out:
        raise BenchError("the netlist has no MOS card")
    return out


def voltage_domain_violations(devices: list[dict],
                              forbidden=("VIN", "SW", "HG", "LG", "VDRV", "VSSH")) -> list[str]:
    """1.8 V device terminals connected to VIN, SW, a power gate or a 5 V rail."""
    return [f"{d['name']}.{t} on {d[t]}" for d in devices if d["model"].endswith("_01v8")
            for t in "dgsb" if d[t] in forbidden]


def _node(net: str, instance: str, ports: dict[str, str]) -> str:
    return ports[net] if net in ports else f"{instance}.{net.lower()}"


def device_table(driver_text: str, bridge_text: str) -> list[dict]:
    """Every MOS device of the driver and the bridge with its deck nodes."""
    out = []
    bridge_ports = {"VIN": "vin_pwr", "SW": "sw", "HG": "hg", "LG": "lg", "VGND": "0"}
    for devices, instance, ports in ((parse_devices(driver_text), "xdrv", PORTS),
                                     (parse_devices(bridge_text), "xbridge", bridge_ports)):
        for d in devices:
            out.append({"name": d["name"], "model": d["model"],
                        **{t: _node(d[t], instance, ports) for t in "dgsb"}})
    return out


def plant_no_deadtime(text: str) -> str:
    """The negative control: the interlock inputs of both command NANDs tied
    high, so each gate is commanded straight from the input."""
    out, hits = [], 0
    for line in text.splitlines():
        parts = line.split(" ")
        if line.startswith(("XM_NDH_", "XM_NDL_")):
            for k in (1, 2, 3):
                if parts[k] in ("LG_OK", "HG_OK"):
                    parts[k] = "VDRV"
                    hits += 1
        out.append(" ".join(parts))
    if hits != 4:
        raise BenchError(f"expected 4 interlock connections to remove, found {hits}")
    return "\n".join(out) + "\n"


@dataclass(frozen=True)
class DeckInputs:
    """The staged bench and its indexed probes, keyed by driver include."""

    fragment: str
    devices: dict[str, list[dict]]


def stage_inputs(deck_dir: Path) -> DeckInputs:
    """Freeze the sources once, including the interlock-free control."""
    deck_dir.mkdir()
    shutil.copyfile(DRIVER, deck_dir / "gate_driver.spice")
    shutil.copyfile(BRIDGE, deck_dir / "half_bridge.spice")
    shutil.copyfile(FRAGMENT, deck_dir / "gatedrive.spice")
    driver = (deck_dir / "gate_driver.spice").read_text()
    bridge = (deck_dir / "half_bridge.spice").read_text()
    bad = voltage_domain_violations(parse_devices(driver))
    if bad:
        raise BenchError("1.8 V device on a high-voltage net: " + ", ".join(bad))
    control = plant_no_deadtime(driver)
    (deck_dir / "gate_driver_nodt.spice").write_text(control)
    return DeckInputs((deck_dir / "gatedrive.spice").read_text(),
                      {"gate_driver.spice": device_table(driver, bridge),
                       "gate_driver_nodt.spice": device_table(control, bridge)})


def _driver_name(spec: dict) -> str:
    return "gate_driver_nodt.spice" if spec["tag"] == "nodt" else "gate_driver.spice"


# ------------------------------------------------------------------- deck ---

def vdrv_at(vin: float) -> float:
    return min(float(vin), 5.0)


def deck_id(corner: str, temp: float, vin: float, load: float, tag: str = "") -> str:
    text = f"{corner}_{temp:g}C_{vin:g}V_{load * 1e3:g}mA" + (f"_{tag}" if tag else "")
    return text.replace("-", "m").replace(".", "p")


def compose_deck(spec: dict, lib: str, inputs: DeckInputs) -> str:
    """One deck: ``spec`` carries corner, temp, vin, load and tstep."""
    vin = spec["vin"]
    driver_name = _driver_name(spec)
    params = {"vin": vin, "vdrv": vdrv_at(vin), "i_load": spec["load"], "t_rise_cmd": T_RISE,
              "t_cmd_edge": T_CMD_EDGE, "t_high": T_HIGH, "tper": TPER}
    lines = [f"* gatedrive {spec['id']}", f'.lib "{lib}" {spec["corner"]}', f".temp {spec['temp']:g}",
             ".param " + " ".join(f"{k}={v!r}" for k, v in params.items()),
             '.include "half_bridge.spice"', f'.include "{driver_name}"', inputs.fragment.rstrip(),
             ".options method=gear", f".save all {HS_ID} {LS_ID} @dhs[id] @dls[id]", ".control", "set wr_singlescale",
             "dc Vprobe 0 2.5 0.005", "wrdata vth.txt i(vpls_d) i(vphs_d)",
             f"tran {spec['tstep']!r} {TSTOP!r} 0 {spec['tstep']!r}",
             "set numdgt=15", "wrdata wave.txt " + " ".join(v for _, v in WAVE),
             "echo Signed terminal extrema > extrema.txt"]
    volt = lambda node: "0" if node == "0" else f"v({node})"
    for i, d in enumerate(inputs.devices[driver_name]):
        for pair in ("vds", "vgs", "vbs"):
            hi, lo = d[pair[1]], d[pair[2]]
            if hi == lo:
                continue  # tied: identically zero
            lines.append(f"let pair_v = {volt(hi)}-{volt(lo)}")
            for stat, fn, at in (("lo", "vecmin", "MIN_AT"), ("hi", "vecmax", "MAX_AT")):
                name = f"m_w{i}_{pair}_{stat}"
                lines += [f"let {name} = {fn}(pair_v)", f"print {name} >> extrema.txt",
                          f"meas tran {name}_at {at} pair_v >> extrema.txt"]
    lines += [".endc", ".end"]
    return "\n".join(lines) + "\n"


def make_specs(quick: bool, plant_only: bool) -> list[dict]:
    """The decks of a run: the 60 x 5 grid, the negative control and the
    step-refinement spot check."""
    spot = (("tt", 27.0, 3.3), ("ss", 125.0, 3.0), ("ff", -40.0, 5.5))
    grid = [(c, t, v) for c in buck.PROCESS_CORNERS for t in buck.TEMPERATURES_C for v in buck.VIN_POINTS_V]

    def spec(point, load, tag="", tstep=TSTEP):
        c, t, v = point
        return {"id": deck_id(c, t, v, load, tag), "corner": c, "temp": t, "vin": v, "load": load,
                "tag": tag, "tstep": tstep}

    if quick:
        return [spec(p, i, "nodt" if plant_only else "") for p in spot for i in (-0.25, 0.25)]
    control = [spec(p, i, "nodt") for p in spot for i in LOADS_A]
    if plant_only:
        return control
    fine = [spec(p, i, "fine", FINE_STEP) for p in spot for i in (-0.25, 0.25)]
    return [spec(p, i) for p in grid for i in LOADS_A] + control + fine


# --------------------------------------------------------------- analysis ---

def threshold(vg: list[float], current: list[float], level: float) -> float:
    """Gate drive at which ``|current|`` first reaches ``level``."""
    mag = [abs(x) for x in current]
    xs = buckmeas.crossings(vg, mag, level, True)
    if not xs:
        raise BenchError(f"threshold probe never reaches {level:g} A")
    return xs[0]


#: 100 nA x W/L of one probed finger group (W = 100 um, L = 0.5 um).
PROBE_LEVEL_A = 100e-9 * 100 / 0.5


def _first(xs: list[float]) -> float | None:
    return xs[0] if xs else None


def _slice(t, y, t0, t1):
    tt, (yy,) = buckmeas.window(t, [y], t0, t1)
    return tt, yy


def edge_crossings(t: list[float], y: list[float]) -> tuple[float | None, float | None]:
    """Absolute 10% and 90% crossing times relative to the window-end levels."""
    a, b = y[0], y[-1]
    if abs(b - a) < 0.5:
        return None, None
    rising = b > a
    first = _first(buckmeas.crossings(t, y, a + 0.1 * (b - a), rising))
    last = _first(buckmeas.crossings(t, y, a + 0.9 * (b - a), rising))
    return first, last


def commutation(data: dict, vth: dict, cmd: float, turn_on: str) -> dict:
    """One commutation: ``turn_on`` is the switch the command turns on."""
    off = "ls" if turn_on == "hs" else "hs"
    t = data["t"]
    t0, t1 = cmd - EDGE_PRE, cmd + EDGE_POST
    hs = [v - g for v, g in zip(data["vin"], data["hg"])]
    drive = {"hs": _slice(t, hs, t0, t1), "ls": _slice(t, data["lg"], t0, t1)}
    t_off = buckmeas.crossings(drive[off][0], drive[off][1], vth[off], False)
    t_on = buckmeas.crossings(drive[turn_on][0], drive[turn_on][1], vth[turn_on], True)
    valid = (bool(t_off and t_on)
             and drive[off][1][0] > vth[off] > drive[off][1][-1]
             and drive[turn_on][1][0] < vth[turn_on] < drive[turn_on][1][-1])
    over = stressmeas.dead_time(drive["hs"][0], drive["hs"][1], drive["ls"][1], vth["hs"], vth["ls"], t0, t1)
    fwd = [min(max(h, 0.0), max(l, 0.0)) for h, l in zip(data["fwd_hs"], data["fwd_ls"])]
    tq, fq = _slice(t, fwd, t0, t1)
    out = {
        "t_off_s": t_off[-1] - cmd if t_off else None,
        "t_on_s": t_on[0] - cmd if t_on else None,
        "overlap_s": over["overlap_s"],
        "q_hi_c": buckmeas.window_mean(tq, fq, t0, t1) * (t1 - t0),
        "valid": valid,
    }
    out["dead_s"] = None if not (t_off and t_on) else t_on[0] - t_off[-1]
    for name, side in (("on", turn_on), ("off", off)):
        first, last = edge_crossings(*_slice(t, data["hg" if side == "hs" else "lg"], t0, t1))
        out[f"edge_{name}_10_s"], out[f"edge_{name}_90_s"] = first, last
        out[f"edge_{name}_s"] = None if first is None or last is None else last - first
    return out


def signed_windows(measures: dict, devices: list[dict]) -> tuple[dict, list[dict]]:
    """Signed extrema and every measured excursion, without a noise floor."""
    extrema, excursions = {}, []
    for i, d in enumerate(devices):
        pairs = extrema[d["name"]] = {}
        for pair, (lo, hi) in WINDOWS[d["model"]].items():
            values = pairs[pair] = {}
            for bound, stat, limit in (("min", "lo", lo), ("max", "hi", hi)):
                key = f"w{i}_{pair}_{stat}"
                value, when = (0.0, 0.0) if d[pair[1]] == d[pair[2]] else (
                    measures.get(key, math.nan), measures.get(f"{key}_at", math.nan))
                if not math.isfinite(value) or not 0 <= when <= TSTOP:
                    raise BenchError(f"{d['name']}: missing or invalid {pair} {bound} extremum in extrema.txt")
                values[f"{bound}_v"], values[f"{bound}_at_s"] = value, when
                excess = limit - value if bound == "min" else value - limit
                if excess > 0:
                    excursions.append({"device": d["name"], "model": d["model"], "pair": pair, "bound": bound,
                                       "value_v": value, "at_s": when, "limit_v": limit, "excess_v": excess})
    return extrema, excursions


def drive_excursions(extrema: dict) -> list[dict]:
    """Compare the power devices' signed gate extrema to the tighter drive limit."""
    excursions = []
    for device, bound, sign in (("XHS", "min", -1), ("XLS", "max", 1)):
        gate = extrema[device]["vgs"]
        peak = sign * gate[f"{bound}_v"]
        if peak > DRIVE_MAX_V:
            excursions.append({"device": device, "pair": "vsg" if sign < 0 else "vgs",
                               "bound": "max", "value_v": peak, "at_s": gate[f"{bound}_at_s"],
                               "limit_v": DRIVE_MAX_V, "excess_v": peak - DRIVE_MAX_V})
    return excursions


def is_reverse_vds(x: dict) -> bool:
    return x["device"] in ("XHS", "XLS") and x["pair"] == "vds" and x["limit_v"] == 0


def reverse_intervals(data: dict, vth: dict, side: str) -> list[dict]:
    """Power-switch VDS reversals, including those while the channel is off.

    Interpolate the zero crossings. Record the gate and both current paths
    at the peak, using the bench diode in place of the absent junction.
    """
    t = data["t"]
    hs = side == "hs"
    reverse = ([sw - v for sw, v in zip(data["sw"], data["vin"])] if hs
               else [-sw for sw in data["sw"]])
    channel, diode = data[f"id_{side}"], data[f"i_d{side}"]

    def crossing(k):
        return buckmeas.lerp_crossing(t[k - 1], t[k], reverse[k - 1], reverse[k], 0.0)

    intervals = []
    k = 0
    while k < len(t):
        if reverse[k] <= 0:
            k += 1
            continue
        start = crossing(k) if k else t[0]
        peak = k
        while k < len(t) and reverse[k] > 0:
            if reverse[k] > reverse[peak]:
                peak = k
            k += 1
        stop = crossing(k) if k < len(t) else t[-1]
        drive = data["vin"][peak] - data["hg"][peak] if hs else data["lg"][peak]
        intervals.append({
            "start_s": start, "duration_s": stop - start, "peak_at_s": t[peak],
            "peak_vds_v": reverse[peak] if hs else -reverse[peak],
            "gate_drive_at_peak_v": drive, "gate_on_at_peak": drive > vth[side],
            "channel_abs_at_peak_a": abs(channel[peak]), "standin_diode_at_peak_a": diode[peak],
        })
    return intervals


def measure_period(data: dict, vth: dict, vin: float, load: float, index: int) -> dict:
    """Reduce one complete PWM period, including both command transitions."""
    start = FIRST_WINDOW_START + index * TPER
    end = start + TPER
    names = tuple(name for name in data if name != "t")
    t, columns = buckmeas.window(data["t"], [data[name] for name in names], start, end)
    data = {"t": t, **dict(zip(names, columns))}
    rise, fall = CMD_RISE + index * TPER, CMD_FALL + index * TPER
    res: dict = {"number": index + 1}
    failures = []
    # Integrity: late in each on-time the conducting channel carries the load,
    # and SW sits on the side of its rail that the load's direction requires.
    hs_win = (rise + 200e-9, rise + 240e-9)
    ls_win = (fall + 150e-9, fall + 190e-9)
    on_hs = buckmeas.window_mean(t, [abs(i) for i in data["id_hs"]], *hs_win)
    on_ls = buckmeas.window_mean(t, [abs(i) for i in data["id_ls"]], *ls_win)
    res["i_hs_on_a"], res["i_ls_on_a"] = on_hs, on_ls
    if abs(on_hs - abs(load)) > 0.01 or abs(on_ls - abs(load)) > 0.01:
        failures.append(f"HS/LS on-current {on_hs:.3g}/{on_ls:.3g} A")
    if load:
        drop_hs = vin - buckmeas.window_mean(t, data["sw"], *hs_win)
        rise_ls = buckmeas.window_mean(t, data["sw"], *ls_win)
        if drop_hs * load <= 0 or rise_ls * load >= 0:
            failures.append("SW on-state polarity")
    res["rise"] = commutation(data, vth, rise, "hs")
    res["fall"] = commutation(data, vth, fall, "ls")
    for edge in ("rise", "fall"):
        if not res[edge]["valid"]:
            failures.append(f"invalid PWM {edge} commutation")
        elif res[edge]["edge_on_s"] is None or res[edge]["edge_off_s"] is None:
            failures.append(f"missing PWM {edge} transition time")
    for name in ("vssh", "sw", "hg", "lg"):
        res[f"{name}_min_v"], res[f"{name}_max_v"] = min(data[name]), max(data[name])
    res["hs_drive_max_v"] = max(v - g for v, g in zip(data["vin"], data["hg"]))
    supply = {"vin": vin, "vdrv": vdrv_at(vin), "vdd18": 1.8, "vref": 1.2}
    for name, volts in supply.items():
        amps = -buckmeas.window_mean(t, data[f"i_{name}"], start, end)
        res[f"i_{name}_a"] = amps
        res[f"p_{name}_w"] = volts * amps
        res[f"i_{name}_peak_a"] = max(abs(x) for x in data[f"i_{name}"])
    res["p_drive_w"] = sum(res[f"p_{n}_w"] for n in supply)
    # A divider current or a rail far below ground marks the spurious DC solution.
    if abs(res["i_vref_a"]) >= 100e-6 or res["vssh_min_v"] <= -0.2 or res["vssh_max_v"] >= vin:
        failures.append(f"nonphysical rail (VSSH {res['vssh_min_v']:.3g} to {res['vssh_max_v']:.3g} V, "
                        f"I VREF {res['i_vref_a']:.3g} A)")
    res["integrity_failures"] = failures
    return res


def settling_spreads(periods: list[dict]) -> dict:
    tail = periods[-TAIL_PERIODS:]
    return {key: max(p[key] for p in tail) - min(p[key] for p in tail) for key in SETTLING_LIMITS}


def trace_extrema(data: dict) -> dict:
    extrema = {f"{name}_{stat}_v": op(data[name]) for name in ("vssh", "sw", "hg", "lg")
               for stat, op in (("min", min), ("max", max))}
    extrema["hs_drive_max_v"] = max(v - g for v, g in zip(data["vin"], data["hg"]))
    return extrema


def analyze(spec: dict, vth_data: dict, data: dict, measures: dict, devices: list[dict]) -> dict:
    vth = {"ls": threshold(vth_data["vg"], vth_data["i_ls"], PROBE_LEVEL_A),
           "hs": threshold(vth_data["vg"], vth_data["i_hs"], PROBE_LEVEL_A)}
    t = data["t"]
    if t[0] != 0 or t[-1] < TSTOP * (1 - 1e-6):
        raise BenchError(f"transient must cover startup through {TSTOP:g} s, got {t[0]:g} to {t[-1]:g} s")
    # BSIM4 reports the channel-current magnitude. Use VDS to keep only
    # forward conduction (VIN -> SW in the HS, SW -> ground in the LS).
    data = dict(data,
                fwd_hs=[abs(i) if sw < v else 0.0 for i, sw, v in zip(data["id_hs"], data["sw"], data["vin"])],
                fwd_ls=[abs(i) if sw > 0 else 0.0 for i, sw in zip(data["id_ls"], data["sw"])])
    periods = [measure_period(data, vth, spec["vin"], spec["load"], i) for i in range(PERIODS)]
    spreads = settling_spreads(periods)
    varying = [key for key, limit in SETTLING_LIMITS.items() if spreads[key] > limit]
    full_trace = trace_extrema(data)
    startup_names = ("vssh", "sw", "hg", "lg", "vin")
    _, startup = buckmeas.window(t, [data[name] for name in startup_names], 0, FIRST_WINDOW_START + TPER)
    failures = [f"period {p['number']}: {', '.join(p['integrity_failures'])}"
                for p in periods if p["integrity_failures"]]
    if not failures and (full_trace["vssh_min_v"] <= -0.2 or full_trace["vssh_max_v"] >= spec["vin"]):
        failures.append("nonphysical VSSH during startup or after the last complete period")
    extrema, excursions = signed_windows(measures, devices)
    for x in excursions:
        x["reverse_vds"] = is_reverse_vds(x)
    reverse = {"XHS": reverse_intervals(data, vth, "hs"), "XLS": reverse_intervals(data, vth, "ls")}
    res = {**spec, **periods[-1], "vth_hs_v": vth["hs"], "vth_ls_v": vth["ls"],
           "periods": periods, "full_trace": full_trace, "startup": trace_extrema(dict(zip(startup_names, startup))),
           "settling_spreads": spreads, "varying": varying,
           "integrity_failures": failures, "integrity_ok": not failures,
           "device_extrema": extrema, "excursions": excursions,
           "drive_excursions": drive_excursions(extrema) if devices else [],
           "reverse_intervals": reverse}
    return res


def overlap_failed(res: dict) -> bool:
    return res["integrity_ok"] and any(p[e]["overlap_s"] > 0.0 for p in res["periods"] for e in ("rise", "fall"))


# -------------------------------------------------------------- execution ---

def _read(outdir: Path, spec: dict, devices: list[dict]) -> dict:
    vth_data = buckmeas.read_wrdata(outdir / "vth.txt", VTH_NAMES)
    data = buckmeas.read_wrdata(outdir / "wave.txt", WAVE_NAMES)
    buckmeas.validate_columns(data, WAVE_NAMES)
    # ngspice's MIN_AT/MAX_AT lines print a trailing "with=" value. Use
    # the separate full-precision scalar for the voltage itself.
    lines = (outdir / "extrema.txt").read_text().splitlines()
    measures = parse_measurements("\n".join(line.split(" with=", 1)[0] for line in lines))
    return analyze(spec, vth_data, data, measures, devices)


def _excerpt(path: Path, dest: Path, commands: tuple[float, ...]) -> None:
    """Keep the samples bracketing both endpoints used to define each swing."""
    data = buckmeas.read_wrdata(path, WAVE_NAMES)
    t = data["t"]
    with gzip.open(dest, "wt") as fh:
        fh.write(" ".join(WAVE_NAMES) + "\n")
        for cmd in commands:
            start = bisect.bisect_right(t, cmd - EDGE_PRE) - 1
            end = bisect.bisect_left(t, cmd + EDGE_POST)
            if start < 0 or end >= len(t):
                raise BenchError(f"missing samples around command at {cmd:g} s")
            for k in range(start, end + 1):
                fh.write(" ".join(f"{data[n][k]:.15e}" for n in WAVE_NAMES) + "\n")


def run_local(pdk, specs, inputs: DeckInputs, workspace: Path) -> dict[str, Path]:
    out = {}
    lib = str(absolute_path(pdk.model_lib))
    # One thread: OpenMP spin-waiting is pathological on a shared host.
    init = (SIM_DIR / "spiceinit").read_text() + "set num_threads=1\n"
    for spec in specs:
        d = workspace / spec["id"]
        shutil.copytree(workspace / "decks", d)
        (d / ".spiceinit").write_text(init)
        (d / "deck.spice").write_text(compose_deck(spec, lib, inputs))
        proc = subprocess.run(["ngspice", "-b", "deck.spice"], cwd=d, capture_output=True, text=True,
                              timeout=3600, check=False)
        (d / "ngspice.log").write_text(proc.stdout + "\n" + proc.stderr)
        if proc.returncode == 0:
            out[spec["id"]] = d
    return out


def run_klt(pdk, specs, inputs: DeckInputs, workspace: Path, backend: str, capacity_wait_s: int,
            jobs: int | None = None, resume: str | None = None, *, pdk_version: str) -> tuple[dict, dict]:
    deck_dir = workspace / "decks"
    lib = f"$PDK_ROOT/{pdk.variant}/{pdk.model_lib_rel}"
    decks = []
    for spec in specs:
        name = f"{spec['id']}.spice"
        (deck_dir / name).write_text(compose_deck(spec, lib, inputs))
        decks.append({"id": spec["id"], "deck": f"decks/{name}", "outputs": ["vth.txt", "wave.txt", "extrema.txt"],
                      "timeout_s": 1800})
    request = {"backend": backend, "models": {"pdk": pdk.variant}, "decks": decks,
               "options": {"ngspice_init": list(NGSPICE_INIT), "threads_per_worker": 1}}
    path = workspace / "gatedrive.request.json"
    outdir = workspace / "klt-sim"
    report_path = workspace / "klt-sim-report.json"
    argv = ["klt", "sim", str(path), "--backend", backend, "--format", "json",
            "-o", str(outdir), "--report-out", str(report_path)]
    env = os.environ.copy()
    if backend == "batch":
        request["options"]["require_pdk_match"] = True
        request["batch"] = {"capacity_wait_s": capacity_wait_s}
        argv += ["--wait-for-capacity", str(capacity_wait_s)]
    else:
        env["PDK_ROOT"] = str(pdk.path.parent)
        # klt resolves .lib on the host. Bind the revision and library entry
        # point to every unit's input hashes, even if the run is interrupted.
        identity = {"variant": pdk.variant, "version": pdk_version,
                    "model_lib_sha256": hashlib.sha256(pdk.model_lib.read_bytes()).hexdigest()}
        (workspace / LOCAL_PDK).write_text(json.dumps(identity, indent=2) + "\n")
        for deck in decks:
            deck["inputs"] = [LOCAL_PDK]
        if jobs is not None:
            argv += ["--max-workers", str(jobs)]
        if resume:
            # Keep the source workspace intact. klt verifies each checkpoint
            # against the newly composed deck and includes before reusing it.
            prior = Path(resume)
            previous = json.loads((prior / path.name).read_text())
            if previous != request:
                raise BenchError("checkpoint request differs from the local deck set or simulator options")
            saved = prior / LOCAL_PDK
            if not saved.is_file() or json.loads(saved.read_text()) != identity:
                raise BenchError("missing or mismatched checkpoint PDK provenance")
            for spec in specs:
                unit = prior / outdir.name / spec["id"]
                if (unit / "unit.json").is_file():
                    shutil.copytree(unit, outdir / spec["id"])
            argv.append("--resume")
    path.write_text(json.dumps(request, indent=2) + "\n")
    proc = subprocess.run(argv, env=env, capture_output=True, text=True, check=False)
    (workspace / "klt-sim.stderr").write_text(proc.stderr)
    if proc.returncode not in (0, 3, 4):
        raise BenchError(f"klt sim exited {proc.returncode}:\n{(proc.stdout + proc.stderr).strip()[-4000:]}")
    report = json.loads(report_path.read_text())
    return collected_units(outdir, report), report


def collected_units(outdir: Path, report: dict) -> dict[str, Path]:
    """Locate the declared outputs of successful klt sim deck units."""
    out = {}
    for unit in report["units"]:
        if unit["status"] != "pass":
            continue
        if unit["id"] in out:
            raise BenchError(f"duplicate result for {unit['id']}")
        out[unit["id"]] = outdir / unit["id"]
    return out


def run_gatedrive(*, backend: str = "batch", quick: bool = False, plant: bool = False,
                  workdir: str = "", resume: str | None = None, allow_toolchain_drift: bool = False,
                  capacity_wait_s: int = 600, jobs: int | None = None, out=None) -> int:
    """Exit 0: every point completed, passed the integrity check and (in a
    record run or ``plant``) the negative control showed overlap. 1 on a
    failed run; 2 if the bench inputs cannot be read; 3 on toolchain drift. A full klt sim run writes a record."""
    out = out if out is not None else sys.stdout
    if resume and (backend != "local-parallel" or allow_toolchain_drift):
        print("error: --resume requires local-parallel and the pinned toolchain", file=sys.stderr)
        return 2
    try:
        specs = make_specs(quick, plant)
        pdk, ngspice, _ = buck.resolve_environment(allow_toolchain_drift)
    except (BenchError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except buck.SmokeSkip as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except buck.SmokeRefused as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code
    record_it = backend != "local" and not quick and not plant
    started = _dt.datetime.now(_dt.timezone.utc)
    git = git_provenance(REPO)
    parent = Path(workdir) if workdir else EXPERIMENT_DIR / "_build"
    parent.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp(prefix="gatedrive-", dir=parent))
    print(f"{len(specs)} deck(s) on backend {backend}; workspace {workspace}", file=out, flush=True)
    provenance, job, resumed = pdk.provenance(), {}, 0
    try:
        inputs = stage_inputs(workspace / "decks")
        if backend == "local":
            raw = run_local(pdk, specs, inputs, workspace)
        else:
            raw, report = run_klt(pdk, specs, inputs, workspace, backend, capacity_wait_s, jobs, resume,
                                  pdk_version=provenance["version"])
            resumed = sum(bool(unit.get("resumed")) for unit in report["units"])
            if backend == "batch" and raw:
                provenance, ngspice, drifts = powerstage.batch_environment(report, toolchain_mod.load_pins(SIM_DIR))
                if drifts and not allow_toolchain_drift:
                    print(toolchain_mod.format_drifts(drifts), file=sys.stderr)
                    return 3
                job = (report.get("environment") or {}).get("remote") or {}
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}\nDiagnostics directory: {workspace}", file=sys.stderr)
        return 1
    meta = {"git": git, "pdk": provenance, "ngspice": ngspice, "backend": backend,
            "job": job, "resumed": resumed, "started": started.isoformat()}
    return finish_run(workspace, specs, raw, inputs, meta, started, record_it, out)


def finish_run(workspace: Path, specs, raw, inputs: DeckInputs, meta: dict, started: _dt.datetime,
               record_it: bool, out) -> int:
    results, errors = collect_results(specs, raw, inputs)
    if not record_it:
        for r in results:
            print(format_point(r), file=out)
    control = [r for r in results if r["tag"] == "nodt"]
    if control:
        count = sum(overlap_failed(r) for r in control)
        print(f"negative control (dead time removed): {count}/{len(control)} decks show valid overlap", file=out)
    if errors:
        diagnostics = workspace / "incomplete.json"
        diagnostics.write_text(json.dumps({"errors": errors, "results": results}, indent=2) + "\n")
        for error in errors:
            print(f"ERROR {error}", file=out)
        print(f"Diagnostics: {diagnostics}", file=out)
        return 1
    if record_it:
        try:
            record = publish_record(workspace, specs, raw, results, meta, started)
        except (ValueError, OSError) as exc:
            print(f"error: {exc}\nDiagnostics directory: {workspace}", file=sys.stderr)
            return 1
        print(f"wrote {record}", file=out)
    return 0


def collect_results(specs, raw, inputs: DeckInputs) -> tuple[list[dict], list[str]]:
    results, errors = [], []
    for spec in specs:
        if spec["id"] not in raw:
            errors.append(f"{spec['id']}: did not complete")
            continue
        try:
            r = _read(raw[spec["id"]], spec, inputs.devices[_driver_name(spec)])
        except (ValueError, OSError) as exc:
            errors.append(f"{spec['id']}: {exc}")
            continue
        results.append(r)
        if not r["integrity_ok"]:
            errors.append(f"{r['id']}: " + "; ".join(r["integrity_failures"]))
        elif r["tag"] == "nodt" and not overlap_failed(r):
            errors.append(f"{r['id']}: negative control shows no overlap")
    return results, errors


def publish_record(workspace: Path, specs, raw, results, meta: dict, started: _dt.datetime) -> Path:
    record_id, bundle = reserve_record_id(REPO, EXPERIMENT_DIR, started, meta["git"])
    record = EXPERIMENT_DIR / "records" / f"{record_id}.md"
    try:
        baseline = matched_baseline(results, workspace / "decks")
        write_bundle(bundle, workspace, specs, raw, results, baseline)
        content = render(dict(meta, record_id=record_id), results, baseline, bundle)
        record.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=record.parent) as stage:
            staged_record = Path(stage) / record.name
            staged_record.write_text(content, encoding="utf-8")
            finalize_bundle(bundle)
            os.link(staged_record, record)
    except (ValueError, OSError) as exc:
        mark_incomplete(bundle, str(exc))
        raise
    with tempfile.TemporaryDirectory(dir=record.parent) as stage:
        latest = Path(stage) / "LATEST"
        latest.write_text(record_id + "\n")
        latest.replace(record.parent / "LATEST")
    return record


def matched_baseline(results: list[dict], deck_dir: Path) -> list[dict]:
    """Compare only identical fixtures and complete matched runs."""
    if not results:
        raise BenchError("a characterization needs the main deck grid")
    base = EXPERIMENT_DIR / "corners" / BASELINE_ID
    if any((base / name).read_bytes() != (deck_dir / name).read_bytes()
           for name in ("half_bridge.spice", "gatedrive.spice")):
        raise BenchError("bridge or stimulus differs from the comparison record")
    with gzip.open(base / "results.json.gz", "rt") as fh:
        rows = json.load(fh)

    def keys(points):
        return sorted((r["id"], r["tag"], r["corner"], r["temp"], r["vin"], r["load"], r["tstep"],
                       tuple(p["number"] for p in r["periods"])) for r in points)

    if keys(rows) != keys(results):
        raise BenchError("deck grid or periods differ from the comparison record")
    return [r for r in rows if not r["tag"]]


def worst_hs(rows: list[dict]) -> tuple[str, dict]:
    """Slowest measured turn-on in the main grid, including interior periods."""
    candidates = ((r["id"], p) for r in rows if not r["tag"] for p in r["periods"])
    return max(candidates, key=lambda item: item[1]["rise"]["edge_on_s"])


def write_bundle(bundle: Path, workspace: Path, specs, raw, results, baseline) -> None:
    for name in ("gate_driver.spice", "half_bridge.spice", "gate_driver_nodt.spice", "gatedrive.spice"):
        shutil.copyfile(workspace / "decks" / name, bundle / name)
    if (workspace / LOCAL_PDK).is_file():
        shutil.copyfile(workspace / LOCAL_PDK, bundle / LOCAL_PDK)
    shutil.copyfile(workspace / "klt-sim-report.json", bundle / "klt-sim-report.json")
    shutil.copyfile(workspace / "gatedrive.request.json", bundle / "gatedrive.request.json")
    with gzip.open(bundle / "results.json.gz", "wt") as fh:
        json.dump(results, fh)
    # A resumed unit's diagnostic streams have no content hashes. Archive
    # only the declared measurements for a reused example deck.
    first = specs[0]["id"]
    shutil.copyfile(workspace / "decks" / f"{first}.spice", bundle / f"{first}.spice")
    shutil.copyfile(raw[first] / "extrema.txt", bundle / f"{first}.extrema.txt")
    report = json.loads((bundle / "klt-sim-report.json").read_text())
    sample, = (unit for unit in report["units"] if unit["id"] == first)
    if not sample.get("resumed"):
        with gzip.open(bundle / f"{first}.log.gz", "wt") as fh:
            for stream in ("stdout", "stderr"):
                if sample.get(stream):
                    fh.write((raw[first] / Path(sample[stream]).name).read_text(errors="replace") + "\n")
    commands = tuple(cmd + i * TPER for i in (0, PERIODS - 1) for cmd in (CMD_RISE, CMD_FALL))
    for c, t, v in (("tt", 27.0, 3.3), ("ss", 125.0, 3.0), ("ff", -40.0, 5.5)):
        for load in (-0.25, 0.25):
            key = deck_id(c, t, v, load)
            _excerpt(raw[key] / "wave.txt", bundle / f"wave-{key}.txt.gz", commands)
    for label, rows in (("worst", results), ("matched", baseline)):
        key, period = worst_hs(rows)
        cmd = CMD_RISE + (period["number"] - 1) * TPER
        _excerpt(raw[key] / "wave.txt", bundle / f"wave-{label}-hs.txt.gz", (cmd,))


# ----------------------------------------------------------------- report ---

def _ns(x):
    return "n/a" if x is None else f"{x * 1e9:.2f}"


def _span(values, scale=1e9, digits=2):
    vals = [v for v in values if v is not None]
    if not vals:
        return "n/a"
    lo, hi = min(vals) * scale, max(vals) * scale
    return f"{lo:.{digits}f} … {hi:.{digits}f}"


def _rail_range(rows):
    return f"{min(x['vssh_min_v'] for x in rows):.4g} … {max(x['vssh_max_v'] for x in rows):.4g}"


def format_point(r: dict) -> str:
    a, b = r["rise"], r["fall"]
    return (f"{r['id']:36s} dead(HSon/LSon)={_ns(a['dead_s'])}/{_ns(b['dead_s'])}ns "
            f"ovl={_ns(a['overlap_s'])}/{_ns(b['overlap_s'])} q={a['q_hi_c'] * 1e12:.1f}/{b['q_hi_c'] * 1e12:.1f}pC "
            f"edge on={_ns(a['edge_on_s'])}/{_ns(b['edge_on_s'])} off={_ns(a['edge_off_s'])}/{_ns(b['edge_off_s'])} "
            f"tpd={_ns(a['t_on_s'])}/{_ns(b['t_on_s'])} vssh={r['vssh_min_v']:.2f}..{r['vssh_max_v']:.2f} "
            f"P={r['p_drive_w'] * 1e3:.2f}mW exc={len(r['excursions'])} "
            f"repeatable={not r['varying']} integrity={r['integrity_ok']}")


def comparison(record_id: str, main: list[dict], baseline: list[dict]) -> list[str]:
    """Matched first-six-period timing and whole-transient voltage comparisons."""
    md = ["## Change from the original driver", "",
          f"[Baseline {BASELINE_ID}]({BASELINE_ID}.md) and this run use the same bridge, bench fragment, "
          "deck grid, period numbers and step sizes. The following comparisons exclude controls and refinements.",
          "", "| Run | PWM | Dead time (ns) | Outside 3–20 ns | Overlaps | Max overlap (ns) | "
          "Max Q upper bound (pC) | Above 250 pC |", "|---|---|---|---|---|---|---|---|"]
    runs = (("Baseline", baseline), ("Revised", main))
    for name, points in runs:
        for direction in ("rise", "fall"):
            edges = [p[direction] for r in points for p in r["periods"]]
            dead = [e["dead_s"] for e in edges]
            overlap = [e["overlap_s"] for e in edges]
            charge = [e["q_hi_c"] for e in edges]
            md.append(f"| {name} | {direction} | {_span(dead)} | "
                      f"{sum(not DT_MIN_S <= x <= DT_MAX_S for x in dead)} | {sum(x > 0 for x in overlap)} | "
                      f"{max(overlap)*1e9:.4g} | {max(charge)*1e12:.4g} | {sum(x > DT_Q_MAX_C for x in charge)} |")
    misses = [(r["id"], p["number"], direction, p[direction]) for r in main for p in r["periods"]
              for direction in ("rise", "fall") if not DT_MIN_S <= p[direction]["dead_s"] <= DT_MAX_S
              or p[direction]["overlap_s"] or p[direction]["q_hi_c"] > DT_Q_MAX_C]
    if misses:
        md += ["", "| Revised deck | Period | PWM | Dead (ns) | Overlap (ns) | Q upper bound (pC) |",
               "|---|---|---|---|---|---|"]
        for key, n, direction, e in misses:
            md.append(f"| {key} | {n} | {direction} | {e['dead_s']*1e9:.9g} | "
                      f"{e['overlap_s']*1e9:.9g} | {e['q_hi_c']*1e12:.9g} |")
    md += ["", "Voltage counts below are one extremum per deck, device, pair and violated bound. "
           "Reverse VDS is separated from the other signed excursions. Peak gate drive uses the power "
           "devices’ full-transient VGS extrema with the HS sign reversed.", "",
           "| Run | HS peak (V) | LS peak (V) | Decks >5 V HS / LS | Reverse VDS | Other VGS / VDS / VBS | "
           "Worst other excess (V) | Varying decks |", "|---|---|---|---|---|---|---|---|"]
    for name, points in runs:
        hs = [-r["device_extrema"]["XHS"]["vgs"]["min_v"] for r in points]
        ls = [r["device_extrema"]["XLS"]["vgs"]["max_v"] for r in points]
        all_exc = [x for r in points for x in r["excursions"]]
        other = [x for x in all_exc if not is_reverse_vds(x)]
        counts = " / ".join(str(sum(x["pair"] == key for x in other)) for key in ("vgs", "vds", "vbs"))
        md.append(f"| {name} | {max(hs):.7f} | {max(ls):.7f} | {sum(x > DRIVE_MAX_V for x in hs)} / "
                  f"{sum(x > DRIVE_MAX_V for x in ls)} | {len(all_exc)-len(other)} | {counts} | "
                  f"{max((x['excess_v'] for x in other), default=0):.7f} | {sum(bool(r['varying']) for r in points)} |")
    md += ["", "### High-side turn-on", "",
           "The threshold delay is measured from the rising command. The 10% and 90% levels refer to the "
           "HG swing between command −5 and +100 ns. Crossing times are absolute. Both linked traces show "
           "the revised circuit, with the samples bracketing the window endpoints.", "",
           "| Case | Deck | Period | Delay (ns) | 10–90% (ns) | 10% at (ns) | 90% at (ns) |",
           "|---|---|---|---|---|---|---|"]
    old_key, old = worst_hs(baseline)
    matched = next(p for r in main if r["id"] == old_key for p in r["periods"] if p["number"] == old["number"])
    md.append(f"| Baseline maximum | {old_key} | {old['number']} | {_ns(old['rise']['t_on_s'])} | "
              f"{_ns(old['rise']['edge_on_s'])} | — | — |")
    for label, key, p in (("matched", old_key, matched), ("worst", *worst_hs(main))):
        e = p["rise"]
        md.append(f"| [Revised {label}](../corners/{record_id}/wave-{label}-hs.txt.gz) | {key} | "
                  f"{p['number']} | {_ns(e['t_on_s'])} | {_ns(e['edge_on_s'])} | "
                  f"{e['edge_on_10_s']*1e9:.6f} | {e['edge_on_90_s']*1e9:.6f} |")
    return md


def render(meta: dict, results: list[dict], baseline: list[dict], bundle: Path) -> str:
    """Report the complete grid, both commutations, and the late-period screen."""
    main = [r for r in results if not r["tag"]]
    if not main:
        raise BenchError("a characterization needs the main deck grid")
    edges = [p[edge] for r in main for p in r["periods"] for edge in ("rise", "fall")]
    backend = meta["backend"]
    job = meta["job"]
    execution = f"`{backend}`"
    if backend == "batch":
        execution += f", job `{job.get('job_id')}` on {job.get('instance_type')}"
    if meta.get("resumed"):
        execution += f", {meta['resumed']} matching units resumed (listed in `klt-sim-report.json`)"
    md = [f"# Gate-driver characterization {meta['record_id']}", "",
          "Status: characterized. `DT`, `DEV` and `VABS` remain proposed.", "",
          "## Provenance", "",
          f"- Commit `{meta['git']['commit']}`{' (dirty tree)' if meta['git']['dirty'] else ''}; started {meta['started']}",
          f"- PDK {meta['pdk']['version']}, {meta['ngspice']}, klt sim backend {execution}.",
          f"- Driver netlist sha256 `{hashlib.sha256((bundle / 'gate_driver.spice').read_bytes()).hexdigest()}`",
          f"- Control netlist sha256 `{hashlib.sha256((bundle / 'gate_driver_nodt.spice').read_bytes()).hexdigest()}`",
          f"- Half-bridge netlist sha256 `{hashlib.sha256((bundle / 'half_bridge.spice').read_bytes()).hexdigest()}`",
          f"- [Evidence bundle](../corners/{meta['record_id']}/) with the request, simulator report, netlists, "
          "one deck with its extrema, all measurements in `results.json.gz`, and spot waveforms for periods 1 and "
          f"{PERIODS}.", "",
          "## Stimulus", "",
          "- Grid: tt, ff, ss, fs, sf × −40, 27, 125 °C × VIN 3.0, 3.3, 5.0, 5.5 V (60 points) × load "
          + ", ".join(f"{i * 1e3:+g}" for i in LOADS_A) + f" mA (ideal sink at SW), {len(main)} decks.",
          "- PWM 0/1.8 V, 2 MHz, 50% duty, 0.1 ns input transitions. Ideal supplies for VIN, "
          "VDRV = min(VIN, 5 V), VDD18 = 1.8 V and VREF = 1.2 V.",
          f"- {PERIODS} complete PWM periods starting 50 ns before the first rising command. Startup extrema "
          "cover time zero through the end of period 1. Full-trace extrema cover the entire transient.",
          "- Body-diode stand-ins from ground to SW and SW to VIN for the two load directions.",
          f"- Maximum step {TSTEP * 1e9:g} ns, gear. The driver devices use the PDK symbol's junction geometry. "
          "The half-bridge power FETs have zero junction area. The fixture omits routing, package and external LC.", "",
          "## Dead-time measurement method", ""]
    md += [f"- **{status.capitalize()}** {description}" for status, description in METHOD]
    md += [""] + comparison(meta["record_id"], main, baseline)
    dead = [edge["dead_s"] for edge in edges if edge["dead_s"] is not None]
    overlap = [edge["overlap_s"] for edge in edges]
    charge = [edge["q_hi_c"] for edge in edges]
    md += ["", "## Comparison with proposed row `DT`", "",
           "| Quantity | Across all periods, corners and loads | Proposed `DT` | Edges outside |",
           "|---|---|---|---|",
           f"| Dead time (ns) | {_span(dead)} | 3 to 20 | {sum(x < DT_MIN_S for x in dead)} below 3, "
           f"{sum(x > DT_MAX_S for x in dead)} above 20, of {len(edges)} |",
           f"| Gate overlap | worst {max(overlap) * 1e9:.3g} ns | zero | {sum(x > 0 for x in overlap)} |",
           f"| Shoot-through charge upper bound (pC) | max {max(charge) * 1e12:.3g} | ≤ 250 | "
           f"{sum(x > DT_Q_MAX_C for x in charge)} upper bounds above 250 |", "",
           "DC probe thresholds: HS " + _span([r["vth_hs_v"] for r in main], 1, 3) + " V, LS "
           + _span([r["vth_ls_v"] for r in main], 1, 3) + " V.", "",
           "## Both commutations by corner", "",
           "Each cell spans all six periods and five loads at that corner. Times are in ns. Propagation delays "
           "run from the PWM edge to the on or off threshold crossing. Edge times span 10–90% of the swing.", ""]
    by_corner = {(c, t, v): [r for r in main if (r["corner"], r["temp"], r["vin"]) == (c, t, v)]
                 for c in buck.PROCESS_CORNERS for t in buck.TEMPERATURES_C for v in buck.VIN_POINTS_V}
    for edge, label in (("rise", "PWM rising, LS off then HS on"), ("fall", "PWM falling, HS off then LS on")):
        md += [f"### {label}", "",
               "| Point | Dead time | Overlap | Q upper bound (pC) | Delay off | Delay on | Off edge | On edge |",
               "|---|---|---|---|---|---|---|---|"]
        for (c, t, v), decks in by_corner.items():
            rows = [p[edge] for r in decks for p in r["periods"]]
            metrics = ("dead_s", "overlap_s", "q_hi_c", "t_off_s", "t_on_s", "edge_off_s", "edge_on_s")
            cells = [_span([x[name] for x in rows], 1e12 if name == "q_hi_c" else 1e9) for name in metrics]
            md.append(f"| {c} {t:g} °C {v:g} V | " + " | ".join(cells) + " |")
        md.append("")

    md += ["## VSSH rail and power-gate drive", "",
           f"The VIN-to-VSSH MIM capacitor is 400 pF nominal and about {CVSSH_AREA_MM2:g} mm² at 2 fF/µm². "
           "The divider nominally sets VIN − VSSH near 4.58 V before loading and local feedback.", "",
           "| VIN (V) | VSSH startup range (V) | VSSH full-trace range (V) | Peak VIN − HG, startup / full (V) | "
           "Decks reaching above 5.0 V, HS / LS |",
           "|---|---|---|---|---|"]
    for v in buck.VIN_POINTS_V:
        rows = [r for r in main if r["vin"] == v]
        startup = [r["startup"] for r in rows]
        full = [r["full_trace"] for r in rows]
        md.append(f"| {v:g} | {_rail_range(startup)} | {_rail_range(full)} | "
                  f"{max(r['hs_drive_max_v'] for r in startup):.4f} / {max(r['hs_drive_max_v'] for r in full):.4f} | "
                  f"{sum(r['hs_drive_max_v'] > 5 for r in full)} / {sum(r['lg_max_v'] > 5 for r in full)} |")

    md += ["", "## Late-period rail, current and drive power by corner", "",
           f"Cells span periods {PERIODS - TAIL_PERIODS + 1}–{PERIODS} and all five loads at each corner. "
           "A deck is marked varying if either VSSH extremum or peak VIN − HG spans more than 10 mV across "
           "those periods, or mean drive power spans more than 0.050 mW. These thresholds describe repeatability "
           "within the recorded interval. The bundle retains each period and identifies the varying metrics by deck.", "",
           f"The {DR0001_DRIVE_W * 1e3:g} mW line in DR-0001 §4.3 is calculated at 3.3 V. Total drive power "
           "sums the four ideal supplies and includes the shifters, interlock, regulator bias and dividers. "
           "The PWM is an ideal command source outside that supply total. A series-pass VDRV source would "
           "replace VDRV × I(VDRV) with VIN × I(VDRV).", "",
           "| Corner | VSSH range (V) | I VIN (mA) | I VDRV (mA) | I VDD18 (µA) | I VREF (µA) | "
           "P total (mW) | P with VDRV from VIN (mW) | Varying decks / 5 |",
           "|---|---|---|---|---|---|---|---|---|"]
    for (c, t, v), decks in by_corner.items():
        tail = [p for r in decks for p in r["periods"][-TAIL_PERIODS:]]
        md.append(f"| {c} {t:g} °C {v:g} V | {_rail_range(tail)} | "
                  f"{_span([r['i_vin_a'] for r in tail], 1e3)} | {_span([r['i_vdrv_a'] for r in tail], 1e3)} | "
                  f"{_span([r['i_vdd18_a'] for r in tail], 1e6, 3)} | {_span([r['i_vref_a'] for r in tail], 1e6)} | "
                  f"{_span([r['p_drive_w'] for r in tail], 1e3)} | "
                  f"{_span([r['p_drive_w'] + (v - vdrv_at(v)) * r['i_vdrv_a'] for r in tail], 1e3)} | "
                  f"{sum(bool(r['varying']) for r in decks)} |")
    md += ["", f"Varying decks: {sum(bool(r['varying']) for r in main)}/{len(main)}.", "",
           "Maximum final-three-period spreads across the grid in mV (power in mW)", "",
           *[f"- `{key}` {max(r['settling_spreads'][key] for r in main)*1e3:.6g} (limit {limit*1e3:g})"
             for key, limit in SETTLING_LIMITS.items()], "",
           "## Signed device windows (spec §0.6)", "",
           "The bundle contains the minimum, maximum and times of VDS, VGS and VBS for every MOS device "
           "over each complete transient, including startup. Tied pairs are zero by construction. All measured "
           "excursions are retained. Numerical uncertainty is unbounded here because the §0.4 convergence "
           "procedure was not run. In particular, small measured excursions remain unresolved as physical violations. "
           "The step-sensitivity table gives the observed change at the six refined points.", ""]
    md += ["The per-deck `excursions` in `results.json.gz` flag reverse VDS separately. "
           "`drive_excursions` compares HS VSG and LS VGS with 5 V. Each entry includes the limit, "
           "value and time. In `reverse_intervals` each contiguous VDS reversal has a start, duration "
           "and peak with gate state, channel current magnitude and signed stand-in diode current. "
           "The diode models cannot qualify the switches for reverse operation.", "",
           "| Reverse VDS | Decks | Intervals | Longest (ns) | Peak signed VDS (V) |",
           "|---|---|---|---|---|"]
    for device in ("XHS", "XLS"):
        events = [r["reverse_intervals"][device] for r in main]
        flat = [event for group in events for event in group]
        if flat:
            md.append(f"| {device} | {sum(bool(group) for group in events)} | {len(flat)} | "
                      f"{max(e['duration_s'] for e in flat)*1e9:.6g} | "
                      f"{max((e['peak_vds_v'] for e in flat), key=abs):.8g} |")
    md += ["", "The table below includes the reverse VDS extrema as well as every other affected pair.", ""]
    worst: dict = {}
    for r in main:
        for x in r["excursions"]:
            key = (x["device"], x["model"].split("__")[1], x["pair"], x["bound"])
            count, previous, deck = worst.get(key, (0, x, r["id"]))
            if x["excess_v"] > previous["excess_v"]:
                previous, deck = x, r["id"]
            worst[key] = count + 1, previous, deck
    md += ["| Device | Model | Pair | Bound (V) | Worst value (V) | Excess (V) | Time (ns) | Decks | Worst deck |",
           "|---|---|---|---|---|---|---|---|---|"]
    for key, (count, x, deck) in sorted(worst.items(), key=lambda item: -item[1][1]["excess_v"]):
        dev, model, pair, bound = key
        md.append(f"| {dev} | {model} | {pair.upper()} | {bound} {x['limit_v']:g} | {x['value_v']:.8g} | "
                  f"{x['excess_v']:.8g} | {x['at_s'] * 1e9:.5g} | {count} | {deck} |")
    md += ["", f"SW spans {min(r['full_trace']['sw_min_v'] for r in main):.3f} to "
           f"{max(r['full_trace']['sw_max_v'] for r in main):.3f} V at the unpackaged switch node. The structural "
           "check confines both `*_01v8` devices to the logic domain.", "",
           "## Negative control with the interlock removed", "",
           "Each control must make both commanded transitions and pass the same physical integrity checks. "
           "Overlap and charge columns show the largest of each measurement over all periods.", "",
           "| Deck | HS-on overlap (ns) | LS-on overlap (ns) | HS-on Q upper bound (pC) | LS-on Q upper bound (pC) |",
           "|---|---|---|---|---|"]
    for r in results:
        if r["tag"] == "nodt":
            peak = [max(p[edge][field] for p in r["periods"]) * scale
                    for field, scale in (("overlap_s", 1e9), ("q_hi_c", 1e12)) for edge in ("rise", "fall")]
            md.append(f"| {r['id']} | " + " | ".join(f"{x:.3g}" for x in peak) + " |")
    md += ["", f"## Step sensitivity ({TSTEP * 1e9:g} ns to {FINE_STEP * 1e9:g} ns)", "",
           "Dead time and power refer to the final period. The terminal delta is the largest absolute change "
           "in any signed minimum or maximum anywhere in the transient.", "",
           "| Deck | HS-on dead time (ns) | LS-on dead time (ns) | Drive power (mW) | Largest terminal delta (mV) |",
           "|---|---|---|---|---|"]
    by_id = {r["id"]: r for r in main}
    for r in results:
        if r["tag"] != "fine":
            continue
        base = by_id[r["id"].removesuffix("_fine")]
        delta = max(abs(pairs[pair][stat] - r["device_extrema"][dev][pair][stat])
                    for dev, pairs in base["device_extrema"].items()
                    for pair in pairs for stat in ("min_v", "max_v"))
        md.append(f"| {base['id']} | {_ns(base['rise']['dead_s'])} → {_ns(r['rise']['dead_s'])} | "
                  f"{_ns(base['fall']['dead_s'])} → {_ns(r['fall']['dead_s'])} | "
                  f"{base['p_drive_w'] * 1e3:.3f} → {r['p_drive_w'] * 1e3:.3f} | {delta * 1e3:.3g} |")
    return "\n".join(md) + "\n"
