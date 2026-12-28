#!/usr/bin/env python3
"""Screen all 3480 cases, and run the reference and amplifier checks (#26).

    python3 sim/loop-study/screen.py [--workers 2]

SCREENING, not the spec 0.4 contact analysis: each case uses the verified
L(s) polynomials and the exact Routh test on the reclosed circuit, but finds
contacts by sampling 1 kHz..100 GHz (100 points per decade). Tangencies and
resonances narrower than the grid can be missed, so a "pass" here is not a
pass; ``run_study.py`` does the root-isolated analysis.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from harness import loopstudy as L  # noqa: E402
from harness import rational as R  # noqa: E402
from run_study import candidate, json_safe  # noqa: E402

INBAND_HZ = 10e6
GRID_HZ = [10 ** (3 + i / 100) for i in range(801)]


def screen(fx: L.Fixture, op: L.OperatingPoint, comp: L.Compensator, amp: L.Amplifier = L.IDEAL_AMP) -> dict:
    out = {"vout": op.vout, "vin": op.vin, "iload": op.iload, "fixture": fx.name}
    try:
        rm = L.AveragedBuck(fx, op, comp, amp).rational()
        rhp = R.routh_rhp_count(R.poly_to_fractions(rm.closed))
    except (ValueError, ArithmeticError) as exc:
        return {**out, "error": str(exc)}
    v = [rm.value(2j * math.pi * f) for f in GRID_HZ]
    fcs, pms, gms = [], [], []
    low_pm, low_gm = [], []      # contacts below INBAND_HZ only (diagnostic)
    for f0, f1, a, b in zip(GRID_HZ, GRID_HZ[1:], v, v[1:]):
        if (abs(a) - 1) * (abs(b) - 1) < 0:
            t = math.log(abs(a)) / math.log(abs(a) / abs(b))
            x = rm.value(2j * math.pi * f0 * (f1 / f0) ** t)
            fcs.append(f0 * (f1 / f0) ** t)
            pms.append(math.degrees(math.atan2(-x.imag, -x.real)))
            if f1 <= INBAND_HZ:
                low_pm.append(pms[-1])
        if a.imag * b.imag < 0:
            t = a.imag / (a.imag - b.imag)
            x = rm.value(2j * math.pi * (f0 + t * (f1 - f0)))
            if x.real < 0:
                gms.append(-20 * math.log10(abs(x)))
                if f1 <= INBAND_HZ:
                    low_gm.append(gms[-1])
    return {**out, "stable": rhp == 0, "fc_min_hz": min(fcs, default=None), "fc_max_hz": max(fcs, default=None),
            "pm_min_deg": min(pms, default=None), "gm_min_db": min(gms, default=None), "verify": rm.verify,
            "inband_pm_min_deg": min(low_pm, default=None), "inband_gm_min_db": min(low_gm, default=None)}


def _job(args):
    return screen(*args)


def meets(r: dict) -> dict:
    return {
        "stable": r.get("stable") is True,
        "crossover_band": r.get("fc_min_hz") is not None and r["fc_min_hz"] >= 100e3 and r["fc_max_hz"] <= 200e3,
        "phase_margin": r.get("pm_min_deg") is not None and r["pm_min_deg"] >= 45,
        "gain_margin": "error" not in r and (r["gm_min_db"] is None or r["gm_min_db"] >= 10),
    }


def inband_ok(r: dict) -> bool:
    return (r["stable"] and r["inband_pm_min_deg"] is not None and r["inband_pm_min_deg"] >= 45
            and (r["inband_gm_min_db"] is None or r["inband_gm_min_db"] >= 10))


def reference_checks(comp: L.Compensator) -> dict:
    """All-typical fixture, 1.8 V / 3.3 V / 250 mA.

    LC: with package, ESR and winding parasitics removed the power filter's
    |H| from the switch node to VOUT peaks where 1/(2 pi sqrt(LC)) says.
    DC plant gain d(VOUT)/d(vc) = vin_d / vramp less the resistive drops; the
    closed form neglects nothing at DC except the second-order duty terms.
    """
    fx = L.fixtures()[128]
    op = L.OperatingPoint(1.8, 3.3, 0.25)
    b = L.AveragedBuck(fx, op, comp)
    dc = b.operating_point()
    f_closed = fx.lc_resonance_hz()
    # undamped series L, shunt C: admittance determinant 1 - w^2 LC
    net = L._Net(("sw", "out"))
    net.voltage_source("V", "sw", "0", 1.0)
    net.impedance_branch("Ll", "sw", "out", 0.0, fx.l_ind)
    net.capacitor("out", "0", fx.c_out)

    def mag(f):
        x, _ = L.lu_solve(*net.assemble(2j * math.pi * f))
        return abs(x[net.node_index["out"]])

    f_num = max((f_closed * (0.9 + 0.2 * i / 2000) for i in range(2001) if i != 1000), key=mag)
    # DC gain: perturb the duty in the linear closed-loop circuit at fixed source
    d = dc.lin.duty
    h = 1e-6
    hi, _ = b._solve_given_duty(d + h, dc.vsource)
    lo, _ = b._solve_given_duty(d - h, dc.vsource)
    g_num = (hi["out"] - lo["out"]) / (2 * h) / comp.vramp
    # closed form: vout = d (Vs - Ri d I) - (dcr + rw/2 (sw, gnd)) I
    i = dc.branches["L_sw"]
    r_in = fx.r_feed + fx.r_wire / fx.wires_per_net
    g_cf = (dc.vsource - 2 * d * i * r_in) / comp.vramp
    out = {
        "lc_resonance": {"closed_hz": f_closed, "model_hz": f_num, "rel_tol": 1e-3,
                         "ok": abs(f_num / f_closed - 1) <= 1e-3},
        "dc_plant_gain": {"closed_v_per_v": g_cf, "model_v_per_v": g_num, "rel_tol": 1e-2,
                          "ok": abs(g_num / g_cf - 1) <= 1e-2},
    }
    base = screen(fx, op, comp)
    moved = screen(fx, op, comp.with_zero_moved(1e6))
    out["displaced_zero"] = {"fz1_hz": 1e6, "base": base, "moved": moved,
                             "ok": inband_ok(base) and not inband_ok(moved),
                             "basis": "stability and contacts below 10 MHz (the ideal amplifier's GHz "
                                      "package contacts fail both networks)"}
    return out


def amplifier_sweep(comp: L.Compensator) -> list:
    fx = L.fixtures()[128]
    op = L.OperatingPoint(1.8, 3.3, 0.25)
    out = []
    for db in (60, 70, 80):
        for gbw in (10e6, 20e6, 30e6, 100e6, 300e6):
            a0 = 10 ** (db / 20)
            out.append({"a0_db": db, "gbw_hz": gbw, **screen(fx, op, comp, L.Amplifier(a0=a0, fp_hz=gbw / a0))})
    return out


def amplifier_dc(comp: L.Compensator) -> dict:
    """Output level needed (vc at DC) over every operating point, all-typical."""
    vc = {op.name: L.AveragedBuck(L.fixtures()[128], op, comp).operating_point().lin.vc_dc
          for op in L.operating_points()}
    return {"vc_min_v": min(vc.values()), "vc_max_v": max(vc.values()), "vc_by_point_v": vc}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    comp = candidate()
    record = {"kind": "screening (sampled contacts, exact Routh); simulated averaged model",
              "compensator": comp.describe(), "reference_checks": reference_checks(comp),
              "amplifier_sweep": amplifier_sweep(comp), "amplifier_dc": amplifier_dc(comp)}
    print(json.dumps(json_safe({k: record[k] for k in ("reference_checks", "amplifier_dc")})), flush=True)
    jobs = [(f, op, comp) for op in L.operating_points() for f in L.fixtures()]
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        cases = list(pool.map(_job, jobs, chunksize=8))
    flags = [meets(r) for r in cases]
    record["summary"] = {
        "cases": len(cases), "errors": sum("error" in r for r in cases),
        "meet_all": sum(all(f.values()) for f in flags),
        "failing": {k: sum(not f[k] for f in flags) for k in flags[0]},
    }
    for key, pick in (("fc_min_hz", min), ("fc_max_hz", max), ("pm_min_deg", min), ("gm_min_db", min)):
        record["summary"]["limiting_" + key] = pick((r for r in cases if r.get(key) is not None), key=lambda r: r[key])
    record["summary"]["inband_meet_all_margins"] = sum("error" not in r and inband_ok(r) for r in cases)
    record["summary"]["unstable"] = sum(r.get("stable") is False for r in cases)
    record["cases"] = cases
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = HERE / "records" / f"{stamp}-screen.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(json_safe(record), sort_keys=True, allow_nan=False, separators=(",", ":")))
    print(json.dumps(json_safe(record["summary"])), path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
