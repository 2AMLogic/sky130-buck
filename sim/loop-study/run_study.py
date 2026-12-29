#!/usr/bin/env python3
"""Run the type-III compensation study (issue #26) and write its record.

    python3 sim/loop-study/run_study.py [--quick] [--workers 2] [--out DIR]

Every case is one (operating point, fixture) pair: the exact rational loop
gain of ``sim/harness/loopstudy.py`` (70-digit interpolation, Sturm-isolated
contacts, Routh pole test) for the ideal amplifier and for the deck's
10^6 stand-in. ``--quick`` runs the all-typical fixture at the 24 operating
points plus the 128 endpoint fixtures at 3.3 V -> 1.8 V, 250 mA; the full run
is 24 x 145 = 3480 cases. The record (JSON, append-only) lands in
``sim/loop-study/records/``.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIM = HERE.parent
sys.path.insert(0, str(SIM))

from harness import ampfit as A  # noqa: E402
from harness import loopstudy as L  # noqa: E402

FC_BAND = (100e3, 200e3)
PM_MIN = 45.0
GM_MIN = 10.0
GRADES = ("crossover_band", "phase_margin", "gain_margin", "stable_poles")
INJECTION = ("error summing junction (FB pad -> compensator input network); "
             "L = -returned / injected FB-pad voltage")


def candidate() -> L.Compensator:
    """The study's candidate: picked by random search for the all-typical
    case. It misses the targets over the endpoint fixtures (see README.md)."""
    return L.Compensator(r1=7.0e6, rz=10.4e6, c1=6.2e-12, c2=54e-15, r3=284e3, c3=1.3e-12, vramp=1.0)


def candidate_ff() -> L.Compensator:
    """Issue #40's candidate, VIN-proportional ramp. r1, rz, c1, r3, c3 and
    kff come from ``search_ff.py`` (seed 40, simplified low-frequency loop);
    c2 was then raised by hand from 121 fF to 300 fF, which made the
    package-resonance poles of all 24 typical cases stable."""
    return L.Compensator(r1=4.5e6, rz=617e3, c1=14.8e-12, c2=300e-15, r3=29.3e3, c3=1.15e-12, kff=0.1)


def fitted_amplifier(orders=A.ORDERS) -> tuple[L.Amplifier, dict]:
    """The sectioned amplifier model and the description of its fit."""
    trace = A.read_trace(SIM / A.TRACE)
    num, den = A.fit(trace, *orders)
    sec = A.sections(num, den) if len(num) < len(den) else None
    if sec is None:
        raise ValueError("the fit must be strictly proper")
    info = {"trace": "sim/" + A.TRACE, "trace_sha256": hashlib.sha256((SIM / A.TRACE).read_bytes()).hexdigest(),
            "orders": list(orders), "sections_gain_pole_hz": [list(x) for x in sec],
            "dc_gain": sum(g for g, _ in sec), "numerator_p": list(num), "denominator_p": list(den),
            "p": "s / (2 pi 1e6)", "max_error": A.errors(trace, num, den),
            "frequency_limit_hz": [trace[0][0], trace[-1][0]],
            "load_limit": "voltage gain into the trace's representative load (14 Mohm in series with 10 pF, "
                          "parallel 0.5 pF); ideal (zero) output impedance, no swing or slew limit, "
                          "one PVT point (tt, 27 C, 1.80 V), no supply coupling"}
    return L.Amplifier(a0=info["dc_gain"], sections=sec), info


def compact_case(args) -> dict:
    """One feedforward-candidate case, reduced to what the record keeps."""
    op, fixture, comp, amp = args
    out = {"vout": op.vout, "vin": op.vin, "iload": op.iload, "fixture": fixture.name}
    try:
        b = L.AveragedBuck(fixture, op, comp, amp)
        dc = b.operating_point()
        rm = b.rational()
        an = b.analyze(rm)
    except (ValueError, ArithmeticError) as exc:
        grades = dict.fromkeys(GRADES)
        return {**out, "error": str(exc), "grade": grades, "pass": None}
    grades = an.grade(fc_band=FC_BAND, pm_min=PM_MIN, gm_min=GM_MIN)

    def r(v, n=6):
        return float("%.*g" % (n, v)) if v is not None and math.isfinite(v) else json_safe(v)

    out.update(grade=grades, stable=an.stable, max_pole_re=r(an.max_pole_re),
               unity=[[r(c.hz, 8), r(c.pm_deg), c.direction] for c in an.unity],
               negative_real=[[r(c.hz, 8), r(c.gm_db)] for c in an.negative_real],
               dc_limit=r(an.dc_limit["limit"]) if an.dc_limit["limit"] != "pole" else "pole",
               inf_limit=an.inf_limit["limit"], duty=r(dc.lin.duty), vc_v=r(dc.lin.vc_dc),
               verify=r(rm.verify, 3), unresolved=an.unresolved)
    out["pass"] = overall(grades)
    return json_safe(out)


def tallies(results: list) -> dict:
    return {"cases": {label: sum(1 for r in results if r["pass"] is value)
                      for label, value in (("pass", True), ("fail", False), ("ungraded", None))},
            "grades": {name: {label: sum(1 for r in results if r["grade"][name] is value)
                              for label, value in (("pass", True), ("fail", False), ("ungraded", None))}
                       for name in GRADES}}


def limiting(results: list) -> dict:
    """The worst case of each graded quantity, by name."""
    def who(r, value):
        return {"value": value, **{k: r[k] for k in ("vout", "vin", "iload", "fixture")}}

    out = {}
    for name, key, col, pick in (("fc_min_hz", "unity", 0, min), ("fc_max_hz", "unity", 0, max),
                                 ("pm_min_deg", "unity", 1, min), ("gm_min_db", "negative_real", 1, min),
                                 ("max_pole_re", None, None, max)):
        if key is None:
            vals = [(r["max_pole_re"], i) for i, r in enumerate(results)
                    if isinstance(r.get("max_pole_re"), float)]
        else:
            vals = [(c[col], i) for i, r in enumerate(results) for c in r.get(key, [])
                    if isinstance(c[col], (int, float))]
        if vals:
            value, i = pick(vals)
            out[name] = who(results[i], value)
    return out


def within_fit(results: list, f_max: float = 1e8) -> dict:
    """Diagnostic, not a grade: the margin tallies with contacts above the
    amplifier data (``f_max``) left out."""
    def ok(r):
        u = [c for c in r.get("unity", []) if c[0] <= f_max]
        n = [c for c in r.get("negative_real", []) if isinstance(c[0], float) and c[0] <= f_max]
        return {"crossover_band": bool(u) and all(FC_BAND[0] <= c[0] <= FC_BAND[1] for c in u),
                "phase_margin": bool(u) and all(c[1] >= PM_MIN for c in u),
                "gain_margin": all(c[1] >= GM_MIN for c in n), "stable_poles": r.get("stable") == "stable"}

    flags = [ok(r) for r in results if "error" not in r]
    beyond = sum(any(isinstance(c[0], float) and c[0] > f_max
                     for c in r.get("unity", []) + r.get("negative_real", [])) for r in results)
    return {"f_max_hz": f_max, "cases_with_contacts_above": beyond,
            "cases_with_unity_above": sum(any(c[0] > f_max for c in r.get("unity", [])) for r in results),
            "meet": {k: sum(f[k] for f in flags) for k in GRADES},
            "meet_all": sum(all(f.values()) for f in flags)}


def run_ff(a) -> int:
    """The feedforward candidate: compact record, checkpointed per case."""
    comp = candidate_ff()
    amp, fit = fitted_amplifier()
    fxs = L.fixtures()
    if a.typical:
        fxs = [f for f in fxs if f.kind == "typical"]
    elif a.quick:
        fxs = [f for f in fxs if f.kind == "typical"]
    jobs = [(op, f, comp, amp) for op in L.operating_points() for f in fxs]
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    done: dict = {}
    key = lambda d: (d["vout"], d["vin"], d["iload"], d["fixture"])
    if a.checkpoint and Path(a.checkpoint).exists():
        for line in Path(a.checkpoint).read_text().splitlines():
            d = json.loads(line)
            done[key(d)] = d
    todo = [j for j in jobs if (j[0].vout, j[0].vin, j[0].iload, j[1].name) not in done]
    started = time.time()
    ck = open(a.checkpoint, "a") if a.checkpoint else None
    with ProcessPoolExecutor(max_workers=max(1, a.workers)) as pool:
        for i, res in enumerate(pool.map(compact_case, todo, chunksize=1)):
            done[key(res)] = res
            if ck:
                ck.write(json.dumps(res, allow_nan=False) + "\n")
                ck.flush()
            if i % 100 == 99:
                print(f"{i + 1}/{len(todo)} in {time.time() - started:.0f} s", flush=True)
    results = [done[(j[0].vout, j[0].vin, j[0].iload, j[1].name)] for j in jobs]
    record = {
        "schema": 2,
        "kind": "type-iii compensation study, VIN-feedforward candidate (simulated averaged model, not measured)",
        "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        "python": sys.version.split()[0],
        "source_sha256": {p: hashlib.sha256((SIM / p).read_bytes()).hexdigest() for p in
                          ("harness/loopstudy.py", "harness/rational.py", "harness/ampfit.py",
                           "loop-study/run_study.py")},
        "compensator": comp.describe(), "amplifier_fit": fit,
        "modulator": {"ramp": "kff * lagged die VIN", "kff_v_per_v": comp.kff,
                      "sensed_node": "vin_d - gnd_d (die pads)", "ff_sense_corner_hz": comp.ff_hz,
                      "linearized": "dvsw = D dvin + (dvc / kff) - D dvff; dvff = dvin / (1 + s / wff); "
                                    "di(vin) = D di(Lsw) + I_L (dvc / (kff VIN) - D dvff / VIN)"},
        "fixtures": {f.name: {"kind": f.kind, **f.values()} for f in fxs},
        "model_constants": {"c_wind_f": fxs[0].c_wind, "c_wind_nodes": ["board sw", "vout"],
                            "c_pad_f": fxs[0].c_pad,
                            "c_pad_nodes": ["vin_d", "sw_d", "gnd_d", "fbd", "each to board ground"]},
        "inert_dimensions": ["c_vddc", "esr_vddc (the amplifier model has no supply pin, so the 16 VDDC "
                             "fixtures repeat the four package cases with typical external parts)"],
        "injection": INJECTION,
        "targets": {"fc_band_hz": FC_BAND, "pm_min_deg": PM_MIN, "gm_min_db": GM_MIN},
        "case_count": len(results), "typical_only": a.typical or a.quick, "seconds": round(time.time() - started, 1),
        "workers": a.workers,
        "summary": {**tallies(results), "limiting": limiting(results), "within_amplifier_data": within_fit(results)},
        "cases": results,
    }
    sha = hashlib.sha256(json.dumps(results, sort_keys=True, allow_nan=False).encode()).hexdigest()[:12]
    path = out_dir / f"{record['generated_utc']}-ff-{sha}.json"
    head = json.dumps({k: v for k, v in record.items() if k != "cases"}, indent=1, sort_keys=True, allow_nan=False)
    lines = ",\n".join(json.dumps(c, sort_keys=True, allow_nan=False, separators=(",", ":")) for c in results)
    path.write_text(head[:-2] + ',\n "cases": [\n' + lines + "\n]\n}\n")
    print(json.dumps(record["summary"]), "->", path)
    return 0


def run_case(args) -> dict:
    op, fixture, comp, amps = args
    out = {"operating_point": {"vout": op.vout, "vin": op.vin, "iload": op.iload}, "fixture": fixture.name,
           "fixture_values": fixture.values(), "f0_hz": fixture.lc_resonance_hz()}
    for tag, amp in (("ideal", L.IDEAL_AMP), ("deck", L.DECK_AMP))[:amps]:
        b = L.AveragedBuck(fixture, op, comp, amp, cut="junction")
        try:
            dc = b.operating_point()
            rm = b.rational(exact=True)
            an = b.analyze(rm)
        except (ValueError, ArithmeticError) as exc:
            out[tag] = {"error": str(exc)}
            grades = dict.fromkeys(GRADES)
        else:
            grades = an.grade(fc_band=FC_BAND, pm_min=PM_MIN, gm_min=GM_MIN)
            out[tag] = {"dc": dc.as_dict(), "summary": an.summary(), "unity": [c.as_dict() for c in an.unity],
                        "negative_real": [c.as_dict() for c in an.negative_real], "dc_limit": an.dc_limit,
                        "inf_limit": an.inf_limit, "poles": an.poles, "verify": rm.verify,
                        "deg": [an.deg_n, an.deg_d], "max_pole_re": an.max_pole_re,
                        "pole_uncertainty": an.min_pole_re_uncertainty, "unresolved": an.unresolved,
                        "injection": INJECTION}
        out[tag]["grade"] = grades
    # grading against the LOOP targets (proposed row used as design target)
    out["grade"] = out["ideal"]["grade"]
    out["pass"] = overall(out["grade"])
    return json_safe(out)


def overall(grades: dict):
    """False if any failure is established, True if all pass, else None."""
    if any(v is False for v in grades.values()):
        return False
    return True if all(v is True for v in grades.values()) else None


def json_safe(value):
    """Strict JSON: an unresolved (nan) number is null, infinity a string."""
    if isinstance(value, dict):
        return {k: json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None if math.isnan(value) else ("inf" if value > 0 else "-inf")
    return value


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--typical", action="store_true", help="all-typical fixture, 24 operating points")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--out", default=str(HERE / "records"))
    ap.add_argument("--zero", type=float, default=None, help="negative control: displace fz1 to this Hz")
    ap.add_argument("--ideal-only", action="store_true", help="skip the 1e6 deck stand-in")
    ap.add_argument("--candidate", choices=("fixed", "ff"), default="fixed",
                    help="fixed: the #26 baseline (1 V ramp, nullor); ff: #40 (VIN feedforward, fitted amplifier)")
    ap.add_argument("--checkpoint", default=None, help="ff only: resumable per-case JSON lines file")
    a = ap.parse_args(argv)
    if a.candidate == "ff":
        return run_ff(a)
    amps = 1 if a.ideal_only else 2
    comp = candidate()
    if a.zero:
        comp = comp.with_zero_moved(a.zero)
    fxs = L.fixtures()
    if a.typical:
        jobs = [(op, f, comp, amps) for op in L.operating_points() for f in fxs if f.kind == "typical"]
    elif a.quick:
        fxs = [f for f in fxs if f.kind in ("typical", "ext")]
        jobs = [(op, fxs[-1], comp, amps) for op in L.operating_points()]
        jobs += [(L.OperatingPoint(1.8, 3.3, 0.25), f, comp, amps) for f in fxs if f.kind == "ext"]
    else:
        jobs = [(op, f, comp, amps) for op in L.operating_points() for f in fxs]
    started = time.time()
    with ProcessPoolExecutor(max_workers=max(1, a.workers)) as pool:
        results = list(pool.map(run_case, jobs, chunksize=1))
    tally = {name: {label: sum(1 for r in results if r["grade"][name] is value)
                    for label, value in (("pass", True), ("fail", False), ("ungraded", None))}
             for name in GRADES}
    verdicts = {label: sum(1 for r in results if r["pass"] is value)
                for label, value in (("pass", True), ("fail", False), ("ungraded", None))}
    fcs = [c["hz"] for r in results for c in r["ideal"].get("unity", []) if isinstance(c["hz"], float)]
    pms = [c["pm_deg"] for r in results for c in r["ideal"].get("unity", []) if c["pm_deg"] is not None]
    gms = [c["gm_db"] for r in results for c in r["ideal"].get("negative_real", []) if isinstance(c["gm_db"], float)]
    record = {
        "schema": 1,
        "kind": "type-iii compensation study (simulated averaged model, not measured)",
        "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        "compensator": comp.describe(),
        "amplifier": {"ideal": "nullor"} if a.ideal_only else {"ideal": "nullor", "deck": "flat 1e6 VCVS"},
        "modulator": {"vramp_v": comp.vramp, "km": "vin_d / vramp"},
        "quick": a.quick, "typical_only": a.typical, "case_count": len(results), "seconds": round(time.time() - started, 1),
        "targets": {"fc_band_hz": FC_BAND, "pm_min_deg": PM_MIN, "gm_min_db": GM_MIN},
        "injection": INJECTION,
        "summary": {"cases": verdicts, "grades": tally,
                    "fc_min_hz": min(fcs) if fcs else None, "fc_max_hz": max(fcs) if fcs else None,
                    "pm_min_deg": min(pms) if pms else None, "gm_min_db": min(gms) if gms else None},
        "cases": results,
    }
    sha = hashlib.sha256(json.dumps(results, sort_keys=True, allow_nan=False).encode()).hexdigest()[:12]
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{record['generated_utc']}-{sha}.json"
    path.write_text(json.dumps(record, indent=1, sort_keys=True, allow_nan=False))
    s = record["summary"]
    print(f"cases {len(results)}  {verdicts}")
    print(f"grades {tally}")
    print(f"fc {s['fc_min_hz']}..{s['fc_max_hz']} Hz  PM min {s['pm_min_deg']} deg  GM min {s['gm_min_db']} dB  -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
