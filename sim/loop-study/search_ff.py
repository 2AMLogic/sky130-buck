#!/usr/bin/env python3
"""Seeded random search for the feedforward candidate of issue #40.

    python3 sim/loop-study/search_ff.py [--trials 60000] [--seed 40]

Ranks compensators on a simplified low-frequency loop (L-C-DCR-ESR plant, no
package; fitted amplifier; ideal VIN feedforward, so VIN drops out) over the
16 external-part endpoints plus typical (weighted 16x) at the three
setpoints. It is a
selection aid only: the grades come from ``run_study.py --candidate ff``.
"""
from __future__ import annotations

import argparse
import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from harness import ampfit as A  # noqa: E402

FREQS = [10 ** (3 + i / 25) for i in range(101)]        # 1 kHz .. 10 MHz
#: the all-typical plant counts this much against one endpoint plant
TYPICAL_WEIGHT = 16
SPACE = {"r1": (2e5, 2e7), "rz": (2e5, 3e7), "c1": (5e-13, 2e-11), "c2": (1e-13, 1e-12),
         "r3": (1e4, 2e6), "c3": (2e-13, 2e-11), "kff": (0.1, 0.4)}


def plants() -> list:
    parts = [(2.2e-6, 8e-6, 0.1, 3e-3)]
    parts += [(l, c, d, e) for l in (1.76e-6, 2.64e-6) for c in (5e-6, 12e-6)
              for d in (0.0, 0.18) for e in (0.0, 10e-3)]
    out = []
    for vout in (1.0, 1.8, 2.5):
        for l, c, dcr, esr in parts:
            h = []
            for f in FREQS:
                s = 2j * math.pi * f
                zc = esr + 1e-9 * s + 1.0 / (c * s)
                h.append(zc / (zc + dcr + 0.1 + l * s))
            out.append((vout, h, TYPICAL_WEIGHT if (l, c, dcr, esr) == parts[0] else 1))
    return out


def controller(x: dict, vout: float, amp: list) -> list:
    """Compensator and ramp, times the divider as loaded by the input network."""
    r_top, r_bot = {1.0: 400e3, 1.8: 1.2e6, 2.5: 1.9e6}[vout], 600e3
    out = []
    for f, a in zip(FREQS, amp):
        s = 2j * math.pi * f
        zi = 1.0 / (1.0 / x["r1"] + 1.0 / (x["r3"] + 1.0 / (s * x["c3"])))
        zf = 1.0 / (s * x["c2"] + 1.0 / (x["rz"] + 1.0 / (s * x["c1"])))
        y_in = (1.0 + a) / (zi * (1.0 + a) + zf)                  # into the input network
        tap = (1.0 / r_top) / (1.0 / r_top + 1.0 / r_bot + y_in + s * 0.5e-12)
        out.append(tap * a * zf / (zf + zi * (1.0 + a)) / x["kff"])
    return out


def margins(loop: list) -> tuple[list, list, list]:
    """(unity frequencies, phase margins, gain margins) from the grid."""
    fcs, pms, gms = [], [], []
    mags = [abs(v) for v in loop]
    for i in range(len(loop) - 1):
        a, b = loop[i], loop[i + 1]
        if (mags[i] > 1) != (mags[i + 1] > 1):
            t = math.log(mags[i]) / math.log(mags[i] / mags[i + 1])
            x = a + t * (b - a)
            fcs.append(FREQS[i] * (FREQS[i + 1] / FREQS[i]) ** t)
            pms.append(math.degrees(math.atan2(-x.imag, -x.real)))
        if (a.imag > 0) != (b.imag > 0):
            x = a + a.imag / (a.imag - b.imag) * (b - a)
            if x.real < 0:
                gms.append(-20 * math.log10(abs(x)))
    return fcs, pms, gms


def score(x: dict, ps: list, amp: list) -> tuple:
    g = {v: controller(x, v, amp) for v in {p[0] for p in ps}}
    full, partial = 0, 0.0
    for vout, h, weight in ps:
        fcs, pms, gms = margins([u * v for u, v in zip(g[vout], h)])
        checks = (bool(fcs) and 100e3 <= min(fcs) and max(fcs) <= 200e3,
                  bool(pms) and min(pms) >= 45, not gms or min(gms) >= 10)
        stable = bool(pms) and min(pms) > 0 and (not gms or min(gms) > 0)
        full += weight * (all(checks) and stable)
        partial += weight * (3 * stable + sum(checks))
    return full, partial


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--trials", type=int, default=60000)
    ap.add_argument("--seed", type=int, default=40)
    a = ap.parse_args()
    trace = A.read_trace(HERE.parent / A.TRACE)
    num, den = A.fit(trace, *A.ORDERS)
    amp = [A.value(num, den, f) for f in FREQS]
    ps = plants()
    quick = ps[0:51:5]
    rng = random.Random(a.seed)
    best, best_x, best_q = (-1, -1.0), None, -1.0
    for trial in range(a.trials):
        if best_x is None or trial < a.trials // 2:
            x = {k: lo * (hi / lo) ** rng.random() for k, (lo, hi) in SPACE.items()}
        else:                      # refine around the incumbent
            x = {k: min(hi, max(lo, best_x[k] * math.exp(rng.gauss(0, 0.15)))) for k, (lo, hi) in SPACE.items()}
        q = score(x, quick, amp)[1]
        if q < 0.85 * best_q:
            continue
        sc = score(x, ps, amp)
        if sc > best:
            best, best_x, best_q = sc, x, max(q, best_q)
            print(trial, sc, {k: float("%.3g" % v) for k, v in x.items()}, flush=True)
    print("plants", len(ps), "best", best, {k: float("%.3g" % v) for k, v in best_x.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
