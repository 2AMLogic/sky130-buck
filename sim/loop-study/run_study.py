#!/usr/bin/env python3
"""Run the type-III compensation study (issue #26) and write its record.

    python3 sim/loop-study/run_study.py [--quick] [--workers 2] [--out DIR]

Every case is one (operating point, fixture) pair: the exact rational loop
gain of ``sim/harness/loopstudy.py`` (40-digit interpolation, Sturm-isolated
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


def candidate() -> L.Compensator:
    """The candidate network of the study (see README.md)."""
    return L.Compensator(r1=1.0e6, rz=14.0e6, c1=10e-12, c2=0.5e-12, r3=200e3, c3=15e-12, vramp=1.0)


def run_case(args) -> dict:
    op, fixture, comp = args
    out = {"operating_point": {"vout": op.vout, "vin": op.vin, "iload": op.iload}, "fixture": fixture.name,
           "fixture_values": fixture.values(), "f0_hz": fixture.lc_resonance_hz()}
    for tag, amp in (("ideal", L.IDEAL_AMP), ("deck", L.DECK_AMP)):
        b = L.AveragedBuck(fixture, op, comp, amp, cut="vc")
        try:
            dc = b.operating_point()
            rm = b.rational(exact=True)
            an = rm.analyze()
            out[tag] = {"dc": dc.as_dict(), "summary": an.summary(), "unity": [c.as_dict() for c in an.unity],
                        "negative_real": [c.as_dict() for c in an.negative_real], "dc_limit": str(an.dc_limit),
                        "inf_limit": an.inf_limit, "poles": an.poles, "verify": rm.verify,
                        "deg": [an.deg_n, an.deg_d], "max_pole_re": an.max_pole_re,
                        "pole_uncertainty": an.min_pole_re_uncertainty}
        except ValueError as exc:
            out[tag] = {"error": str(exc)}
    # grading against the LOOP targets (proposed row used as design target)
    s = out["ideal"].get("summary", {})
    unity_hz = [c["hz"] for c in out["ideal"].get("unity", [])]
    pms = [c["pm_deg"] for c in out["ideal"].get("unity", []) if c["pm_deg"] is not None]
    gms = [c["gm_db"] for c in out["ideal"].get("negative_real", []) if c["gm_db"] is not None]
    out["grade"] = {
        "crossover_band": all(FC_BAND[0] <= f <= FC_BAND[1] for f in unity_hz) if unity_hz else False,
        "phase_margin": all(p >= PM_MIN for p in pms) if pms else False,
        "gain_margin": (min(gms) >= GM_MIN) if gms else None,
        "stable_poles": out["ideal"].get("summary", {}).get("stable") == "stable",
    }
    out["pass"] = all(v is True for v in out["grade"].values())
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--out", default=str(HERE / "records"))
    ap.add_argument("--zero", type=float, default=None, help="negative control: displace fz1 to this Hz")
    a = ap.parse_args(argv)
    comp = candidate()
    if a.zero:
        comp = comp.with_zero_moved(a.zero)
    fxs = L.fixtures()
    if a.quick:
        fxs = [f for f in fxs if f.kind in ("typical", "ext")]
        jobs = [(op, fxs[-1], comp) for op in L.operating_points()]
        jobs += [(L.OperatingPoint(1.8, 3.3, 0.25), f, comp) for f in fxs if f.kind == "ext"]
    else:
        jobs = [(op, f, comp) for op in L.operating_points() for f in fxs]
    started = time.time()
    with ProcessPoolExecutor(max_workers=max(1, a.workers)) as pool:
        results = list(pool.map(run_case, jobs, chunksize=4))
    passed = sum(1 for r in results if r["pass"])
    band = sum(1 for r in results if r["grade"]["crossover_band"])
    pm = sum(1 for r in results if r["grade"]["phase_margin"])
    gm = sum(1 for r in results if r["grade"]["gain_margin"])
    st = sum(1 for r in results if r["grade"]["stable_poles"])
    fcs = [c["hz"] for r in results for c in r["ideal"].get("unity", [])]
    pms = [c["pm_deg"] for r in results for c in r["ideal"].get("unity", []) if c["pm_deg"] is not None]
    gms = [c["gm_db"] for r in results for c in r["ideal"].get("negative_real", []) if c["gm_db"] is not None]
    record = {
        "schema": 1,
        "kind": "type-iii compensation study (simulated averaged model, not measured)",
        "generated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        "compensator": comp.describe(), "amplifier": {"ideal": "nullor", "deck": "flat 1e6 VCVS"},
        "modulator": {"vramp_v": comp.vramp, "km": "vin_d / vramp"},
        "quick": a.quick, "case_count": len(results), "seconds": round(time.time() - started, 1),
        "targets": {"fc_band_hz": FC_BAND, "pm_min_deg": PM_MIN, "gm_min_db": GM_MIN},
        "summary": {"pass_all": passed, "crossover_band_pass": band, "phase_margin_pass": pm,
                    "gain_margin_pass": gm, "stable_poles_pass": st,
                    "fc_min_hz": min(fcs) if fcs else None, "fc_max_hz": max(fcs) if fcs else None,
                    "pm_min_deg": min(pms) if pms else None, "gm_min_db": min(gms) if gms else None},
        "cases": results,
    }
    sha = hashlib.sha256(json.dumps(results, sort_keys=True).encode()).hexdigest()[:12]
    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{record['generated_utc']}-{sha}.json"
    path.write_text(json.dumps(record, indent=1, sort_keys=True))
    s = record["summary"]
    print(f"cases {len(results)}  pass {passed}  band {band}  pm {pm}  gm {gm}  stable {st}")
    print(f"fc {s['fc_min_hz']}..{s['fc_max_hz']} Hz  PM min {s['pm_min_deg']} deg  GM min {s['gm_min_db']} dB  -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
