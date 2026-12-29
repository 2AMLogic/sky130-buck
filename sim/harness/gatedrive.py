"""Gate-driver characterization: design/gate_driver driving design/half_bridge
over the buck's C-full grid and a set of inductor-like load currents.

BLOCK-SPECIFIC EXTENSION of the generic core (README.md, "Extension
points"). One deck is one PVT point at one load current; the decks are
composed here and transported by ``klt sim`` (a ``decks`` request) or run by
the local ngspice for a single-point probe. Each deck measures the power
FETs' corner thresholds (DC), then two switching periods (transient), and
prints the signed terminal extrema of every MOS device in both netlists.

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

import datetime as _dt
import gzip
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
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
BRIDGE = REPO / "design" / "half_bridge" / "half_bridge.spice"

#: Load currents at SW in amperes (positive: out of the half bridge).
LOADS_A = (-0.25, -0.05, 0.0, 0.05, 0.25)
TPER = 500e-9
T_RISE = 100e-9      # first command edge (PWM low -> high)
T_CMD_EDGE = 0.1e-9
T_HIGH = 250e-9 - T_CMD_EDGE
TSTOP = 1100e-9
TSTEP = 0.1e-9
#: The measured period: the second one, one rising and one falling command.
CMD_RISE, CMD_FALL = 600e-9, 850e-9
WINDOW = (550e-9, 1050e-9)
EDGE_PRE, EDGE_POST = 5e-9, 100e-9
#: DR-0001 section 4.3 gate-drive line, and spec row DT (proposed).
DR0001_DRIVE_W = 2.0e-3
DT_MIN_S, DT_MAX_S, DT_Q_MAX_C = 3e-9, 20e-9, 0.25e-9
#: VSSH regulator capacitor: cap_mim_m3_1 50 x 50 um, MF 80.
CVSSH_AREA_MM2 = 0.2

#: Spec section 0.6 signed windows: (min, max) volts.
WINDOWS = {
    "sky130_fd_pr__nfet_g5v0d10v5": {"vds": (0.0, 11.0), "vgs": (0.0, 5.5), "vbs": (-5.5, 0.0)},
    "sky130_fd_pr__pfet_g5v0d10v5": {"vds": (-11.0, 0.0), "vgs": (-5.5, 0.0), "vbs": (0.0, 5.5)},
    "sky130_fd_pr__nfet_01v8": {"vds": (0.0, 1.95), "vgs": (0.0, 1.95), "vbs": (-1.95, 0.30)},
    "sky130_fd_pr__pfet_01v8": {"vds": (-1.95, 0.0), "vgs": (-1.95, 0.0), "vbs": (-0.10, 1.95)},
}
#: Excursions smaller than this are solver noise and are not listed.
EXCURSION_FLOOR_V = 1e-3

PORTS = {"PWM": "pwm", "VIN": "vin_drv", "VDRV": "vdrv", "VDD18": "vdd18", "VREF": "vref",
         "HG": "hg", "LG": "lg", "VSSH": "vssh", "VGND": "0"}
HS_ID = "@m.xbridge.xhs.msky130_fd_pr__pfet_g5v0d10v5[id]"
LS_ID = "@m.xbridge.xls.msky130_fd_pr__nfet_g5v0d10v5[id]"
WAVE = (("pwm", "v(pwm)"), ("hg", "v(hg)"), ("lg", "v(lg)"), ("sw", "v(sw)"), ("vin", "v(vin_pwr)"),
        ("vssh", "v(vssh)"), ("id_hs", HS_ID), ("id_ls", LS_ID), ("i_vin", "i(vvin_drv)"),
        ("i_vdrv", "i(vvdrv)"), ("i_vdd18", "i(vvdd18)"), ("i_vref", "i(vvref)"))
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
     "no joint event allocation. One fixed maximum step (0.1 ns, gear); a 0.05 ns rerun of a few points is "
     "reported below as a spot check, not a convergence proof."),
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


def device_table(driver_text: str | None = None) -> list[dict]:
    """Every MOS device of the driver and the bridge with its deck nodes."""
    driver_text = DRIVER.read_text() if driver_text is None else driver_text
    out = []
    bridge_ports = {"VIN": "vin_pwr", "SW": "sw", "HG": "hg", "LG": "lg", "VGND": "0"}
    for devices, instance, ports in ((parse_devices(driver_text), "xdrv", PORTS),
                                     (parse_devices(BRIDGE.read_text()), "xbridge", bridge_ports)):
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


# ------------------------------------------------------------------- deck ---

def vdrv_at(vin: float) -> float:
    return min(float(vin), 5.0)


def deck_id(corner: str, temp: float, vin: float, load: float, tag: str = "") -> str:
    text = f"{corner}_{temp:g}C_{vin:g}V_{load * 1e3:g}mA" + (f"_{tag}" if tag else "")
    return text.replace("-", "m").replace(".", "p")


def compose_deck(spec: dict, lib: str, driver_name: str, bridge_name: str,
                 devices: list[dict]) -> str:
    """One deck: ``spec`` carries corner, temp, vin, load and tstep."""
    vin = spec["vin"]
    params = {"vin": vin, "vdrv": vdrv_at(vin), "i_load": spec["load"], "t_rise_cmd": T_RISE,
              "t_cmd_edge": T_CMD_EDGE, "t_high": T_HIGH, "tper": TPER}
    lines = [f"* gatedrive {spec['id']}", f'.lib "{lib}" {spec["corner"]}', f".temp {spec['temp']:g}",
             ".param " + " ".join(f"{k}={v!r}" for k, v in params.items()),
             f'.include "{bridge_name}"', f'.include "{driver_name}"', FRAGMENT.read_text().rstrip(),
             ".options method=gear", f".save all {HS_ID} {LS_ID}", ".control", "set wr_singlescale",
             "dc Vprobe 0 2.5 0.005", "wrdata vth.txt i(vpls_d) i(vphs_d)",
             f"tran {spec['tstep']!r} {TSTOP!r} 0 {spec['tstep']!r}",
             "wrdata wave.txt " + " ".join(v for _, v in WAVE)]
    volt = lambda node: "0" if node == "0" else f"v({node})"
    for i, d in enumerate(devices):
        for pair in ("vds", "vgs", "vbs"):
            hi, lo = d[pair[1]], d[pair[2]]
            if hi == lo:
                continue  # tied: identically zero
            for stat, fn in (("lo", "vecmin"), ("hi", "vecmax")):
                name = f"m_w{i}_{pair}_{stat}"
                lines += [f"let {name} = {fn}({volt(hi)}-{volt(lo)})", f"print {name}"]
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
    fine = [spec(p, i, "fine", TSTEP / 2) for p in spot for i in (-0.25, 0.25)]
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


def edge_time(t: list[float], y: list[float]) -> float | None:
    """10-90 % time of the single transition in ``(t, y)``, between the values
    at the window ends."""
    a, b = y[0], y[-1]
    if abs(b - a) < 0.5:
        return None
    rising = b > a
    first = _first(buckmeas.crossings(t, y, a + 0.1 * (b - a), rising))
    last = _first(buckmeas.crossings(t, y, a + 0.9 * (b - a), rising))
    return None if first is None or last is None else last - first


def commutation(data: dict, vth: dict, cmd: float, turn_on: str) -> dict:
    """One commutation: ``turn_on`` is the switch the command turns on."""
    off = "ls" if turn_on == "hs" else "hs"
    t = data["t"]
    t0, t1 = cmd - EDGE_PRE, cmd + EDGE_POST
    hs = [v - g for v, g in zip(data["vin"], data["hg"])]
    drive = {"hs": _slice(t, hs, t0, t1), "ls": _slice(t, data["lg"], t0, t1)}
    t_off = buckmeas.crossings(drive[off][0], drive[off][1], vth[off], False)
    t_on = buckmeas.crossings(drive[turn_on][0], drive[turn_on][1], vth[turn_on], True)
    over = stressmeas.dead_time(drive["hs"][0], drive["hs"][1], drive["ls"][1], vth["hs"], vth["ls"], t0, t1)
    fwd = [min(max(h, 0.0), max(l, 0.0)) for h, l in zip(data["fwd_hs"], data["fwd_ls"])]
    tq, fq = _slice(t, fwd, t0, t1)
    out = {
        "t_off_s": t_off[-1] - cmd if t_off else None,
        "t_on_s": t_on[0] - cmd if t_on else None,
        "overlap_s": over["overlap_s"],
        "q_hi_c": buckmeas.window_mean(tq, fq, t0, t1) * (t1 - t0),
    }
    out["dead_s"] = None if not (t_off and t_on) else t_on[0] - t_off[-1]
    out["edge_on_s"] = edge_time(*_slice(t, data["hg" if turn_on == "hs" else "lg"], t0, t1))
    out["edge_off_s"] = edge_time(*_slice(t, data["hg" if off == "hs" else "lg"], t0, t1))
    return out


def excursions(measures: dict, devices: list[dict]) -> list[dict]:
    """Every signed window of spec section 0.6 that a device leaves, and by
    how much. A missing trace is a :class:`BenchError`: it is ungraded, not a
    pass."""
    out = []
    for i, d in enumerate(devices):
        for pair, (lo, hi) in WINDOWS[d["model"]].items():
            if d[pair[1]] == d[pair[2]]:
                continue
            try:
                got_lo, got_hi = measures[f"w{i}_{pair}_lo"], measures[f"w{i}_{pair}_hi"]
            except KeyError as exc:
                raise BenchError(f"{d['name']}: no {pair} extrema in the log") from exc
            for bound, value, over in (("min", got_lo, lo - got_lo), ("max", got_hi, got_hi - hi)):
                if over > EXCURSION_FLOOR_V:
                    out.append({"device": d["name"], "model": d["model"], "pair": pair, "bound": bound,
                                "value_v": value, "excess_v": over})
    return out


def analyze(spec: dict, vth_data: dict, data: dict, measures: dict, devices: list[dict]) -> dict:
    vth = {"ls": threshold(vth_data["vg"], vth_data["i_ls"], PROBE_LEVEL_A),
           "hs": threshold(vth_data["vg"], vth_data["i_hs"], PROBE_LEVEL_A)}
    t = data["t"]
    load, vin = spec["load"], spec["vin"]
    # Forward = VIN -> SW in the HS, SW -> ground in the LS. BSIM4's channel
    # current is a magnitude in either conduction direction (it reads positive
    # for the freewheeling, reverse-conducting switch too), so the direction
    # is taken from the sign of VDS, which a MOSFET channel current follows.
    data = dict(data,
                fwd_hs=[abs(i) if sw < v else 0.0 for i, sw, v in zip(data["id_hs"], data["sw"], data["vin"])],
                fwd_ls=[abs(i) if sw > 0 else 0.0 for i, sw in zip(data["id_ls"], data["sw"])])
    res: dict = {"id": spec["id"], "corner": spec["corner"], "temp": spec["temp"], "vin": vin,
                 "load": load, "tag": spec["tag"], "vth_hs_v": vth["hs"], "vth_ls_v": vth["ls"]}
    # Integrity: late in each on-time the conducting channel carries the load,
    # and SW sits on the side of its rail that the load's direction requires.
    hs_win = (CMD_RISE + 200e-9, CMD_RISE + 240e-9)
    ls_win = (CMD_FALL + 150e-9, CMD_FALL + 190e-9)
    on_hs = buckmeas.window_mean(t, [abs(i) for i in data["id_hs"]], *hs_win)
    on_ls = buckmeas.window_mean(t, [abs(i) for i in data["id_ls"]], *ls_win)
    res["i_hs_on_a"], res["i_ls_on_a"] = on_hs, on_ls
    res["integrity_ok"] = abs(on_hs - abs(load)) <= 0.01 and abs(on_ls - abs(load)) <= 0.01
    if load:
        drop_hs = vin - buckmeas.window_mean(t, data["sw"], *hs_win)
        rise_ls = buckmeas.window_mean(t, data["sw"], *ls_win)
        res["integrity_ok"] = res["integrity_ok"] and drop_hs * load > 0 and rise_ls * load < 0
    res["rise"] = commutation(data, vth, CMD_RISE, "hs")
    res["fall"] = commutation(data, vth, CMD_FALL, "ls")
    res["integrity_ok"] = res["integrity_ok"] and all(
        res[e][k] is not None for e in ("rise", "fall") for k in ("dead_s", "t_on_s", "t_off_s"))
    for name in ("vssh", "sw", "hg", "lg"):
        _, y = _slice(t, data[name], *WINDOW)
        res[f"{name}_min_v"], res[f"{name}_max_v"] = min(y), max(y)
    supply = {"vin": vin, "vdrv": vdrv_at(vin), "vdd18": 1.8, "vref": 1.2}
    for name, volts in supply.items():
        amps = -buckmeas.window_mean(t, data[f"i_{name}"], *WINDOW)
        res[f"i_{name}_a"] = amps
        res[f"p_{name}_w"] = volts * amps
        res[f"i_{name}_peak_a"] = max(abs(x) for x in _slice(t, data[f"i_{name}"], *WINDOW)[1])
    res["p_drive_w"] = sum(res[f"p_{n}_w"] for n in supply)
    # A divider current or a rail far below ground marks the spurious DC solution.
    res["integrity_ok"] = res["integrity_ok"] and abs(res["i_vref_a"]) < 100e-6 and res["vssh_min_v"] > -0.2
    res["excursions"] = excursions(measures, devices)
    return res


def overlap_failed(res: dict) -> bool:
    return any(res[e]["overlap_s"] > 0.0 for e in ("rise", "fall"))


# -------------------------------------------------------------- execution ---

def _read(outdir: Path, log: str, spec: dict, devices: list[dict]) -> dict:
    vth_data = buckmeas.read_wrdata(outdir / "vth.txt", VTH_NAMES)
    data = buckmeas.read_wrdata(outdir / "wave.txt", WAVE_NAMES)
    buckmeas.validate_columns(data, WAVE_NAMES)
    return analyze(spec, vth_data, data, parse_measurements(log), devices)


def _excerpt(path: Path, dest: Path) -> None:
    """The two commutation windows of a waveform, at full resolution."""
    data = buckmeas.read_wrdata(path, WAVE_NAMES)
    with gzip.open(dest, "wt") as fh:
        fh.write(" ".join(WAVE_NAMES) + "\n")
        for k, t in enumerate(data["t"]):
            if any(c - EDGE_PRE <= t <= c + EDGE_POST for c in (CMD_RISE, CMD_FALL)):
                fh.write(" ".join(f"{data[n][k]:.6e}" for n in WAVE_NAMES) + "\n")


def _inputs(deck_dir: Path) -> None:
    shutil.copyfile(DRIVER, deck_dir / "gate_driver.spice")
    shutil.copyfile(BRIDGE, deck_dir / "half_bridge.spice")
    (deck_dir / "gate_driver_nodt.spice").write_text(plant_no_deadtime(DRIVER.read_text()))


def _driver_name(spec: dict) -> str:
    return "gate_driver_nodt.spice" if spec["tag"] == "nodt" else "gate_driver.spice"


def run_local(pdk, specs, devices, workspace: Path) -> dict[str, tuple[Path, str]]:
    out = {}
    lib = str(absolute_path(pdk.model_lib))
    for spec in specs:
        d = workspace / spec["id"]
        d.mkdir()
        _inputs(d)
        # One thread: OpenMP spin-waiting is pathological on a shared host.
        (d / ".spiceinit").write_text((SIM_DIR / "spiceinit").read_text() + "set num_threads=1\n")
        (d / "deck.spice").write_text(compose_deck(spec, lib, _driver_name(spec), "half_bridge.spice", devices))
        proc = subprocess.run(["ngspice", "-b", "deck.spice"], cwd=d, capture_output=True, text=True,
                              timeout=3600, check=False)
        out[spec["id"]] = (d, proc.stdout + "\n" + proc.stderr)
    return out


def run_batch(pdk, specs, devices, workspace: Path, capacity_wait_s: int) -> tuple[dict, dict]:
    deck_dir = workspace / "decks"
    deck_dir.mkdir()
    _inputs(deck_dir)
    lib = f"$PDK_ROOT/{pdk.variant}/{pdk.model_lib_rel}"
    decks = []
    for spec in specs:
        name = f"{spec['id']}.spice"
        (deck_dir / name).write_text(compose_deck(spec, lib, _driver_name(spec), "half_bridge.spice", devices))
        decks.append({"id": spec["id"], "deck": f"decks/{name}", "outputs": ["vth.txt", "wave.txt"],
                      "timeout_s": 1800})
    request = {"backend": "batch", "models": {"pdk": pdk.variant}, "decks": decks,
               "options": {"ngspice_init": list(NGSPICE_INIT), "require_pdk_match": True},
               "batch": {"capacity_wait_s": int(capacity_wait_s)}}
    path = workspace / "gatedrive.request.json"
    path.write_text(json.dumps(request, indent=2) + "\n")
    outdir = workspace / "klt-sim"
    report_path = workspace / "klt-sim-report.json"
    argv = ["klt", "sim", str(path), "--backend", "batch", "--format", "json", "--wait-for-capacity",
            str(capacity_wait_s), "--budget-s", "3600", "-o", str(outdir), "--report-out", str(report_path)]
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    if proc.returncode not in (0, 3, 4):
        raise BenchError(f"klt sim exited {proc.returncode}:\n{(proc.stdout + proc.stderr).strip()[-4000:]}")
    report = json.loads(proc.stdout)
    out = {}
    for unit in report.get("units", []):
        d = outdir / unit["id"]
        log = ""
        for stream in ("stdout", "stderr"):
            if unit.get(stream) and (d / Path(unit[stream]).name).is_file():
                log += (d / Path(unit[stream]).name).read_text(errors="replace") + "\n"
        if unit["status"] == "pass":
            out[unit["id"]] = (d, log)
    return out, report


def run_gatedrive(*, backend: str = "batch", quick: bool = False, plant: bool = False,
                  workdir: str = "", allow_toolchain_drift: bool = False,
                  capacity_wait_s: int = 600, out=None) -> int:
    """Exit 0: every point completed, passed the integrity check and (in a
    record run or ``plant``) the negative control showed overlap. 1 otherwise;
    3 on toolchain drift. Only a full batch run writes a record."""
    out = out if out is not None else sys.stdout
    try:
        devices = device_table()
        bad = voltage_domain_violations(parse_devices(DRIVER.read_text()))
        specs = make_specs(quick, plant)
        pdk, ngspice, toolchain = buck.resolve_environment(allow_toolchain_drift)
    except (BenchError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except buck.SmokeSkip as exc:
        print(f"SKIP: simulation stage -- {exc}", file=out)
        return 0
    except buck.SmokeRefused as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code
    if bad:
        print("error: 1.8 V device on a high-voltage net: " + ", ".join(bad), file=sys.stderr)
        return 1
    record_it = backend == "batch" and not quick and not plant
    started = _dt.datetime.now(_dt.timezone.utc)
    git = git_provenance(REPO)
    parent = Path(workdir) if workdir else EXPERIMENT_DIR / "_build"
    parent.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp(prefix="gatedrive-", dir=parent))
    print(f"{len(specs)} deck(s) on backend {backend}; workspace {workspace}", file=out, flush=True)
    report = None
    try:
        if backend == "local":
            raw = run_local(pdk, specs, devices, workspace)
        else:
            raw, report = run_batch(pdk, specs, devices, workspace, capacity_wait_s)
            provenance, ngspice, drifts = powerstage.batch_environment(report, toolchain_mod.load_pins(SIM_DIR))
            if drifts and not allow_toolchain_drift:
                print(toolchain_mod.format_drifts(drifts), file=sys.stderr)
                return 3
    except (BenchError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    results, errors = [], []
    for spec in specs:
        if spec["id"] not in raw:
            errors.append(f"{spec['id']}: did not complete")
            continue
        d, log = raw[spec["id"]]
        try:
            results.append(_read(d, log, spec, devices))
        except ValueError as exc:
            errors.append(f"{spec['id']}: {exc}")
    for r in results:
        if not r["integrity_ok"] and r["tag"] != "nodt":
            errors.append(f"{r['id']}: integrity check failed (HS/LS on-current {r['i_hs_on_a']:.3g}/"
                          f"{r['i_ls_on_a']:.3g} A, or a commutation crossing is missing)")
        if not record_it:
            print(format_point(r), file=out)
    control = [r for r in results if r["tag"] == "nodt"]
    control_points = {(r["corner"], r["temp"], r["vin"], r["load"]) for r in control if overlap_failed(r)}
    if control:
        print(f"negative control (dead time removed): {len(control_points)}/{len(control)} decks fail the "
              "overlap check", file=out)
        if len(control_points) < len(control):
            errors.append("negative control: some decks without dead time show no overlap")
    for e in errors:
        print("ERROR " + e, file=out)
    if record_it:
        record_id, bundle = reserve_record_id(REPO, EXPERIMENT_DIR, started, git)
        write_bundle(bundle, workspace, specs, raw, results, report)
        record = EXPERIMENT_DIR / "records" / f"{record_id}.md"
        record.parent.mkdir(parents=True, exist_ok=True)
        meta = {"record_id": record_id, "git": git, "pdk": provenance, "ngspice": ngspice,
                "job": (report.get("environment") or {}).get("remote") or {}, "errors": errors,
                "started": started.isoformat()}
        with open(record, "x", encoding="utf-8") as fh:
            fh.write(render(meta, results))
        finalize_bundle(bundle)
        (record.parent / "LATEST").write_text(record_id + "\n")
        print(f"wrote {record}", file=out)
    return 1 if errors else 0


def write_bundle(bundle: Path, workspace: Path, specs, raw, results, report) -> None:
    for name in ("gate_driver.spice", "half_bridge.spice", "gate_driver_nodt.spice"):
        shutil.copyfile(workspace / "decks" / name, bundle / name)
    shutil.copyfile(FRAGMENT, bundle / "gatedrive.spice")
    shutil.copyfile(workspace / "klt-sim-report.json", bundle / "klt-sim-report.json")
    with gzip.open(bundle / "results.json.gz", "wt") as fh:
        json.dump(results, fh)
    # One deck and log in full; the others differ only in corner, temperature,
    # VIN, load and step. Waveforms at the spot points for both load signs.
    first = specs[0]["id"]
    shutil.copyfile(workspace / "decks" / f"{first}.spice", bundle / f"{first}.spice")
    if first in raw:
        with gzip.open(bundle / f"{first}.log.gz", "wt") as fh:
            fh.write(raw[first][1])
    for c, t, v in (("tt", 27.0, 3.3), ("ss", 125.0, 3.0), ("ff", -40.0, 5.5)):
        for load in (-0.25, 0.25):
            key = deck_id(c, t, v, load)
            if key in raw:
                _excerpt(raw[key][0] / "wave.txt", bundle / f"wave-{key}.txt.gz")


# ----------------------------------------------------------------- report ---

def _ns(x):
    return "n/a" if x is None else f"{x * 1e9:.2f}"


def _span(values, scale=1e9, digits=2):
    vals = [v for v in values if v is not None]
    if not vals:
        return "n/a"
    lo, hi = min(vals) * scale, max(vals) * scale
    return f"{lo:.{digits}f} … {hi:.{digits}f}"


def format_point(r: dict) -> str:
    a, b = r["rise"], r["fall"]
    return (f"{r['id']:36s} dead(HSon/LSon)={_ns(a['dead_s'])}/{_ns(b['dead_s'])}ns "
            f"ovl={_ns(a['overlap_s'])}/{_ns(b['overlap_s'])} q={a['q_hi_c'] * 1e12:.1f}/{b['q_hi_c'] * 1e12:.1f}pC "
            f"edge on={_ns(a['edge_on_s'])}/{_ns(b['edge_on_s'])} off={_ns(a['edge_off_s'])}/{_ns(b['edge_off_s'])} "
            f"tpd={_ns(a['t_on_s'])}/{_ns(b['t_on_s'])} vssh={r['vssh_min_v']:.2f}..{r['vssh_max_v']:.2f} "
            f"P={r['p_drive_w'] * 1e3:.2f}mW exc={len(r['excursions'])} int={r['integrity_ok']}")


def render(meta: dict, results: list[dict]) -> str:
    """The record: what was run, the method, DT comparison, per-corner tables,
    rail, power, device windows, control and step check."""
    main = [r for r in results if not r["tag"]]
    edges = [(r, e, r[k]) for r in main for k, e in (("rise", "HS on"), ("fall", "LS on"))]
    job = meta["job"]
    md = [f"# Gate-driver characterization {meta['record_id']}", "",
          "Status: characterized. **Not a spec claim**: `DT`, `DEV` and `VABS` stay proposed.", "",
          "## Provenance", "",
          f"- Commit `{meta['git']['commit']}`{' (dirty tree)' if meta['git']['dirty'] else ''}; started {meta['started']}",
          f"- PDK {meta['pdk'].get('version')}; {meta['ngspice']}; klt sim job `{job.get('job_id')}` on "
          f"{job.get('instance_type')}",
          f"- Driver netlist sha256 `{hashlib.sha256(DRIVER.read_bytes()).hexdigest()}`",
          f"- Half-bridge netlist sha256 `{hashlib.sha256(BRIDGE.read_bytes()).hexdigest()}`",
          f"- Bundle: `corners/{meta['record_id']}/` (netlists, bench, one deck and log, "
          "`results.json.gz` with every per-deck number, waveform excerpts)", "",
          "## Stimulus", "",
          "- Grid: tt, ff, ss, fs, sf × −40, 27, 125 °C × VIN 3.0, 3.3, 5.0, 5.5 V (60 points) × load "
          + ", ".join(f"{i * 1e3:+g}" for i in LOADS_A) + f" mA (ideal sink at SW): {len(main)} decks.",
          "- PWM 0/1.8 V, 2 MHz, 50 % duty, 0.1 ns edges; VDRV = min(VIN, 5 V), 1.8 V and 1.2 V ideal. "
          "The second period is measured.",
          "- Body-diode stand-ins: ideal diodes LS (ground→SW) and HS (SW→VIN).",
          f"- Maximum step {TSTEP * 1e9:g} ns, gear. Driver devices carry the PDK symbol's junction geometry; "
          "the power FETs none. No routing, package or external LC.", "",
          "## DT method: applied and not applied", ""]
    md += [f"- **{s.capitalize()}**: {text}" for s, text in METHOD]
    dead = [c["dead_s"] for _, _, c in edges]
    ovl = sum(1 for _, _, c in edges if c["overlap_s"] > 0)
    qmax = max(c["q_hi_c"] for _, _, c in edges)
    low = [(r, e) for r, e, c in edges if c["dead_s"] is not None and c["dead_s"] < DT_MIN_S]
    high = [(r, e) for r, e, c in edges if c["dead_s"] is not None and c["dead_s"] > DT_MAX_S]
    md += ["", "## Comparison with row `DT` (screen, not a grade)", "",
           "| Quantity | Measured over all decks and both edges | Row `DT` | Edges outside |", "|---|---|---|---|",
           f"| Dead time (ns) | {_span(dead)} | 3 to 20 | {len(low)} below 3, {len(high)} above 20, of {len(edges)} |",
           f"| Gate overlap | worst {max(c['overlap_s'] for _, _, c in edges) * 1e9:.2f} ns | zero | {ovl} |",
           f"| Shoot-through charge, upper bound (pC) | max {qmax * 1e12:.1f} | ≤ 250 | "
           f"{sum(1 for _, _, c in edges if c['q_hi_c'] > DT_Q_MAX_C)} |", ""]
    md += ["Thresholds read: HS " + _span([r["vth_hs_v"] for r in main], 1, 3) + " V, LS "
           + _span([r["vth_ls_v"] for r in main], 1, 3) + " V.", "",
           "## Per corner (min … max over the five loads)", "",
           "Times in ns. `dead` is gate-off to gate-on; `Q` the channel-current upper bound in pC; `tpd on` / "
           "`tpd off` run from the PWM edge to the power gate crossing its threshold; edges are 10–90 % of the "
           "gate swing. **HS on** follows a rising PWM edge, **LS on** a falling one.", ""]
    keys = [(c, t, v) for c in buck.PROCESS_CORNERS for t in buck.TEMPERATURES_C for v in buck.VIN_POINTS_V]
    for k, label in (("rise", "PWM rising: LS off, then HS on"), ("fall", "PWM falling: HS off, then LS on")):
        md += [f"### {label}", "",
               "| Point | dead | overlap | Q (pC) | tpd off | tpd on | off edge | on edge |",
               "|---|---|---|---|---|---|---|---|"]
        for c, t, v in keys:
            rows = [r[k] for r in main if (r["corner"], r["temp"], r["vin"]) == (c, t, v)]
            md.append(f"| {c} {t:g} °C {v:g} V | " + " | ".join(
                [_span([x["dead_s"] for x in rows]), _span([x["overlap_s"] for x in rows]),
                 _span([x["q_hi_c"] for x in rows], 1e12, 1), _span([x["t_off_s"] for x in rows]),
                 _span([x["t_on_s"] for x in rows]), _span([x["edge_off_s"] for x in rows]),
                 _span([x["edge_on_s"] for x in rows])]) + " |")
        md.append("")
    md += ["## VSSH = VIN − VDRV rail at 2 MHz", "",
           f"On-die MIM from VIN to VSSH, 400 pF nominal, about {CVSSH_AREA_MM2:g} mm² at 2 fF/µm² "
           "(not laid out). Target VIN − VSSH = 4.9 V; below that VIN the shunt device holds VSSH at ground.", "",
           "| VIN (V) | VSSH min (V) | VSSH max (V) | VIN − VSSH, smallest (V) | HG min (V) |", "|---|---|---|---|---|"]
    for v in buck.VIN_POINTS_V:
        rows = [r for r in main if r["vin"] == v]
        md.append(f"| {v:g} | {min(r['vssh_min_v'] for r in rows):.3f} | {max(r['vssh_max_v'] for r in rows):.3f} "
                  f"| {v - max(r['vssh_max_v'] for r in rows):.3f} | {min(r['hg_min_v'] for r in rows):.3f} |")
    md += ["", "## Drive power at 2 MHz", "",
           f"Next to the {DR0001_DRIVE_W * 1e3:g} mW gate-drive line of DR-0001 §4.3 (computed there at 3.3 V). "
           "Average over one period of each ideal source; includes level shifters, interlock, regulator bias and "
           "dividers. It excludes the VDRV clamp's own loss: with VDRV drawn from VIN through a series pass, "
           "`VIN × I(VDRV)` replaces `VDRV × I(VDRV)` (last column).", "",
           "| VIN (V) | I VIN (mA) | I VDRV (mA) | I 1.8 V (µA) | I VREF (µA) | P total (mW) | P with VDRV from VIN (mW) |",
           "|---|---|---|---|---|---|---|"]
    for v in buck.VIN_POINTS_V:
        rows = [r for r in main if r["vin"] == v]
        md.append(f"| {v:g} | {_span([r['i_vin_a'] for r in rows], 1e3)} | {_span([r['i_vdrv_a'] for r in rows], 1e3)} "
                  f"| {_span([r['i_vdd18_a'] for r in rows], 1e6, 3)} | {_span([r['i_vref_a'] for r in rows], 1e6)} "
                  f"| {_span([r['p_drive_w'] for r in rows], 1e3)} | "
                  f"{_span([r['p_drive_w'] + (v - vdrv_at(v)) * r['i_vdrv_a'] for r in rows], 1e3)} |")
    md += ["", "Peak supply current (mA), largest over all decks: " + ", ".join(
        f"{n} {max(r[f'i_{n}_peak_a'] for r in main) * 1e3:.0f}" for n in ("vin", "vdrv")) + ".", "",
        "## Signed device windows (spec §0.6)", "",
        "Every MOS device of the driver and the half bridge, VDS, VGS and VBS, over the whole run of every deck "
        "(tied pairs are identically zero; resistors and capacitors have no window). Excursions beyond "
        f"{EXCURSION_FLOOR_V * 1e3:g} mV, none waived. Time of occurrence and numerical interval are not recorded.", ""]
    worst: dict = {}
    for r in main:
        for x in r["excursions"]:
            key = (x["device"], x["model"].split("__")[1], x["pair"], x["bound"])
            cur = worst.setdefault(key, {"excess": 0.0, "value": 0.0, "at": "", "n": 0})
            cur["n"] += 1
            if x["excess_v"] > cur["excess"]:
                cur.update(excess=x["excess_v"], value=x["value_v"], at=r["id"])
    if worst:
        md += ["| Device | Model | Pair | Bound | Worst value (V) | Excess (V) | Decks | Worst deck |",
               "|---|---|---|---|---|---|---|---|"]
        md += [f"| {k[0]} | {k[1]} | {k[2].upper()} | {k[3]} | {w['value']:.3f} | {w['excess']:.3f} | {w['n']} | "
               f"{w['at']} |" for k, w in sorted(worst.items(), key=lambda kv: -kv[1]["excess"])]
    else:
        md.append("None.")
    md += ["", f"Switch node over all decks: {min(r['sw_min_v'] for r in main):.3f} to "
           f"{max(r['sw_max_v'] for r in main):.3f} V (no package, so not the spec's die-pad measurement). "
           "No `*_01v8` terminal is on VIN, SW, a power gate or a 5 V rail (structural check of the netlist).", "",
           "## Negative control: dead time removed", "",
           "The same decks with the interlock inputs of both command gates tied high on a scratch copy "
           "(`gate_driver_nodt.spice`).", "",
           "| Deck | overlap HS on (ns) | overlap LS on (ns) | Q HS on (pC) | Q LS on (pC) | Overlap check |",
           "|---|---|---|---|---|---|"]
    for r in results:
        if r["tag"] == "nodt":
            a, b = r["rise"], r["fall"]
            md.append(f"| {r['id']} | {_ns(a['overlap_s'])} | {_ns(b['overlap_s'])} | {a['q_hi_c'] * 1e12:.1f} | "
                      f"{b['q_hi_c'] * 1e12:.1f} | {'FAILS (as it must)' if overlap_failed(r) else 'passes'} |")
    md += ["", "## Step spot check (0.05 ns against 0.1 ns)", "",
           "| Deck | dead HS on (ns) | dead LS on (ns) | Q HS on (pC) | Q LS on (pC) | P (mW) |",
           "|---|---|---|---|---|---|"]
    by_id = {r["id"]: r for r in results}
    for r in results:
        if r["tag"] == "fine":
            base = by_id.get(r["id"][: -len("_fine")])
            if base:
                md.append(f"| {base['id']} | " + " | ".join(
                    f"{x} → {y}" for x, y in (
                        (_ns(base["rise"]["dead_s"]), _ns(r["rise"]["dead_s"])),
                        (_ns(base["fall"]["dead_s"]), _ns(r["fall"]["dead_s"])),
                        (f"{base['rise']['q_hi_c'] * 1e12:.1f}", f"{r['rise']['q_hi_c'] * 1e12:.1f}"),
                        (f"{base['fall']['q_hi_c'] * 1e12:.1f}", f"{r['fall']['q_hi_c'] * 1e12:.1f}"),
                        (f"{base['p_drive_w'] * 1e3:.2f}", f"{r['p_drive_w'] * 1e3:.2f}"))) + " |")
    md += ["", "## Run errors", ""] + ([f"- {e}" for e in meta["errors"]] or ["None."]) + [""]
    return "\n".join(md)
