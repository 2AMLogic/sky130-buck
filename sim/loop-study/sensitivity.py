#!/usr/bin/env python3
"""Parasitic sensitivity of the issue #40 candidate's small capacitors.

    python3 sim/loop-study/sensitivity.py [--out DIR]

All-typical fixture, fitted amplifier, 250 mA at VIN 3.0 and 5.5 V for each
setpoint (6 cases per variation). Varies c2, adds a capacitance from the
inverting input to die ground, and moves c1 and c3 by +/-20 %.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from harness import loopstudy as L  # noqa: E402
import run_study as S  # noqa: E402


def variations(c: L.Compensator) -> list:
    out = [("candidate", c)]
    out += [(f"c2={v:g}", replace(c, c2=v * 1e-15)) for v in (100, 150, 200, 250, 360, 600)]
    out += [(f"c_fbn={v:g}fF", replace(c, c_fbn=v * 1e-15)) for v in (20, 50, 100, 300)]
    out += [(f"{n}{f:+.0%}", replace(c, **{n: getattr(c, n) * (1 + f)})) for n in ("c1", "c3")
            for f in (-0.2, 0.2)]
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(HERE / "records"))
    a = ap.parse_args(argv)
    amp, _ = S.fitted_amplifier()
    fx = next(f for f in L.fixtures() if f.kind == "typical")
    rows = []
    for name, comp in variations(S.candidate_ff()):
        cases = [S.compact_case((L.OperatingPoint(vout, vin, 0.25), fx, comp, amp))
                 for vout in L.VOUTS for vin in (3.0, 5.5)]
        row = {"variation": name, "compensator": comp.describe(), "c_fbn_f": comp.c_fbn,
               **S.tallies(cases), "within_amplifier_data": S.within_fit(cases),
               "limiting": S.limiting(cases)}
        rows.append(row)
        print(name, {k: v["pass"] for k, v in row["grades"].items()},
              row["within_amplifier_data"]["meet"], flush=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = Path(a.out) / f"{stamp}-ff-sensitivity.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(S.json_safe({"kind": "parasitic sensitivity (simulated averaged model)",
                                            "generated_utc": stamp, "fixture": fx.name, "rows": rows}),
                               indent=1, sort_keys=True, allow_nan=False) + "\n")
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
