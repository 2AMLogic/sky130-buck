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
    a = ap.parse_args(argv)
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
