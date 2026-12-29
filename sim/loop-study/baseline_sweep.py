#!/usr/bin/env python3
"""The #26 baseline (fixed 1 V ramp, nullor amplifier) over all 3480 cases
with the spec 0.4 contact analysis and the compact record of the #40 sweep,
so the two candidates are compared by one method.

    python3 sim/loop-study/baseline_sweep.py [--workers 2]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from harness import loopstudy as L  # noqa: E402
import run_study as S  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--out", default=str(HERE / "records"))
    a = ap.parse_args(argv)
    comp = S.candidate()
    jobs = [(op, f, comp, L.IDEAL_AMP) for op in L.operating_points() for f in L.fixtures()]
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        cases = []
        for i, res in enumerate(pool.map(S.compact_case, jobs, chunksize=4)):
            cases.append(res)
            if i % 200 == 199:
                print(i + 1, flush=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    record = {"schema": 2, "kind": "fixed-ramp / nullor baseline (simulated averaged model, not measured)",
              "generated_utc": stamp, "python": sys.version.split()[0], "compensator": comp.describe(),
              "amplifier": "nullor", "injection": S.INJECTION,
              "source_sha256": {p: hashlib.sha256((HERE.parent / p).read_bytes()).hexdigest() for p in
                                ("harness/loopstudy.py", "harness/rational.py", "loop-study/run_study.py")},
              "targets": {"fc_band_hz": S.FC_BAND, "pm_min_deg": S.PM_MIN, "gm_min_db": S.GM_MIN},
              "case_count": len(cases),
              "summary": {**S.tallies(cases), "limiting": S.limiting(cases),
                          "within_amplifier_data": S.within_fit(cases)}}
    head = json.dumps(record, indent=1, sort_keys=True, allow_nan=False)
    lines = ",\n".join(json.dumps(c, sort_keys=True, allow_nan=False, separators=(",", ":")) for c in cases)
    path = Path(a.out) / f"{stamp}-baseline-{hashlib.sha256(lines.encode()).hexdigest()[:12]}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(head[:-2] + ',\n "cases": [\n' + lines + "\n]\n}\n")
    print(json.dumps(record["summary"]), "->", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
