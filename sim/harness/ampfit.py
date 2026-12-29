"""Rational fit of the committed error-amplifier AC trace (issue #40).

Standard library only. H(s) = N(s)/D(s) is fitted to an ``f re im`` table by
Sanathanan-Koerner iterated linear least squares on the relative error.
The fit describes the amplifier **into the load the trace was taken with**
(about 0.5 pF parallel 14 Mohm near 1 MHz) and only up to the last sample.
"""
from __future__ import annotations

import math
from pathlib import Path

#: frequency normalisation of the fit variable p = s / W0
W0 = 2.0 * math.pi * 1e6


def read_trace(path: str | Path) -> list[tuple[float, complex]]:
    out = []
    for line in Path(path).read_text().splitlines():
        parts = line.split()
        try:
            f, re, im = (float(v) for v in parts)
        except ValueError:
            continue
        out.append((f, complex(re, im)))
    if not out:
        raise ValueError(f"no AC samples in {path}")
    return out


def _lstsq(rows: list[list[float]], rhs: list[float]) -> list[float]:
    """Least squares by modified Gram-Schmidt QR with column scaling."""
    n = len(rows[0])
    cols = [[r[j] for r in rows] for j in range(n)]
    norms = [math.sqrt(sum(v * v for v in c)) or 1.0 for c in cols]
    q = [[v / s for v in c] for c, s in zip(cols, norms)]
    r = [[0.0] * n for _ in range(n)]
    b = list(rhs)
    y = [0.0] * n
    for j in range(n):
        r[j][j] = math.sqrt(sum(v * v for v in q[j]))
        q[j] = [v / r[j][j] for v in q[j]]
        for k in range(j + 1, n):
            r[j][k] = sum(a * c for a, c in zip(q[j], q[k]))
            q[k] = [c - r[j][k] * a for a, c in zip(q[j], q[k])]
        y[j] = sum(a * c for a, c in zip(q[j], b))
        b = [c - y[j] * a for a, c in zip(q[j], b)]
    x = [0.0] * n
    for j in range(n - 1, -1, -1):
        x[j] = (y[j] - sum(r[j][k] * x[k] for k in range(j + 1, n))) / r[j][j]
    return [v / s for v, s in zip(x, norms)]


def fit(trace: list[tuple[float, complex]], n_num: int, n_den: int, iterations: int = 30):
    """``(num, den)`` coefficient tuples in p = s/W0, lowest degree first,
    ``den[0] == 1``."""
    num, den = [0.0] * (n_num + 1), [1.0] + [0.0] * n_den
    for _ in range(iterations):
        rows, rhs = [], []
        for f, h in trace:
            p = 2j * math.pi * f / W0
            prev = sum(c * p ** k for k, c in enumerate(den))
            w = 1.0 / (abs(h) * abs(prev))
            row = [w * p ** k for k in range(n_num + 1)] + [-w * h * p ** k for k in range(1, n_den + 1)]
            rows.append([z.real for z in row])
            rows.append([z.imag for z in row])
            rhs += [(w * h).real, (w * h).imag]
        x = _lstsq(rows, rhs)
        num, den = x[: n_num + 1], [1.0] + x[n_num + 1:]
    return tuple(num), tuple(den)


def value(num, den, f_hz: float) -> complex:
    p = 2j * math.pi * f_hz / W0
    return sum(c * p ** k for k, c in enumerate(num)) / sum(c * p ** k for k, c in enumerate(den))


def errors(trace, num, den) -> dict:
    """Worst gain (dB) and phase (deg) misfit over the trace, and per band."""
    bands = {"all": (0.0, math.inf), "to_1MHz": (0.0, 1.001e6), "to_10MHz": (0.0, 1.001e7)}
    out = {}
    for name, (lo, hi) in bands.items():
        ratios = [value(num, den, f) / h for f, h in trace if lo <= f <= hi]
        out[name] = {"gain_db": max(abs(20 * math.log10(abs(r))) for r in ratios),
                     "phase_deg": max(abs(math.degrees(math.atan2(r.imag, r.real))) for r in ratios)}
    return out


#: the committed trace the study's amplifier is fitted to (tt, 27 C, 1.80 V)
TRACE = "error_amp/corners/20261228-200332-9175576/ac-tt_27c_1.80v.txt"
#: numerator and denominator orders of the committed fit
ORDERS = (3, 4)


def sections(num, den) -> tuple:
    """Parallel first-order sections ``((gain, pole_hz), ...)`` of a strictly
    proper fit with distinct real negative poles (partial fractions)."""
    from . import rational as R
    slope = R.poly_deriv(list(den))
    out = []
    for z in R.poly_roots(list(den)):
        if not (z.real < 0 and abs(z.imag) <= 1e-9 * abs(z)) or len(num) >= len(den):
            raise ValueError("sections: needs a strictly proper fit with real stable poles")
        p = z.real
        residue = R.poly_eval(list(num), p) / R.poly_eval(slope, p)
        out.append((residue / -p, -p * W0 / (2.0 * math.pi)))
    return tuple(sorted(out, key=lambda s: s[1]))
