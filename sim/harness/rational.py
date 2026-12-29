"""Real-polynomial arithmetic, exact real-root isolation and the Routh test.

STUDY SUPPORT for the averaged-loop compensation study (``loopstudy.py``,
issue #26). Standard library only. Polynomials are lists of coefficients,
lowest degree first, and every "exact" routine takes :class:`fractions.Fraction`
coefficients so its decisions are exact for the polynomial it is given:

     Sturm sequence  counts the distinct real roots of a square-free or
                     multiple-root polynomial in an interval exactly, which
                     is what ``loopstudy`` uses to isolate every unity-gain and
                     negative-real contact of the loop gain (spec section 0.4
                     asks for all of them, tangencies included, and a sampled
                     AC plot cannot promise that)
     Routh table      the number of roots with a non-negative real part and
                     whether a root sits on the imaginary axis, so a
                     "strictly negative real part" decision never depends on
                     where a numeric root finder stopped

The float helpers (``poly_roots``) only report numbers; no decision reads
them.
"""

from __future__ import annotations

import cmath
import math
from decimal import Context, Decimal
from fractions import Fraction

Poly = list


def poly_trim(p: Poly) -> Poly:
    """A copy of ``p`` without trailing zero coefficients (``[0]`` for zero)."""
    p = list(p)
    while len(p) > 1 and p[-1] == 0:
        p.pop()
    return p


def poly_add(a: Poly, b: Poly) -> Poly:
    out = [0] * max(len(a), len(b))
    for i, c in enumerate(a):
        out[i] += c
    for i, c in enumerate(b):
        out[i] += c
    return poly_trim(out)


def poly_sub(a: Poly, b: Poly) -> Poly:
    return poly_add(a, [-c for c in b])


def poly_mul(a: Poly, b: Poly) -> Poly:
    out = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x == 0:
            continue
        for j, y in enumerate(b):
            out[i + j] += x * y
    return poly_trim(out)


def poly_scale(a: Poly, k) -> Poly:
    return poly_trim([k * c for c in a])


def poly_deriv(a: Poly) -> Poly:
    if len(a) <= 1:
        return [0]
    return poly_trim([i * a[i] for i in range(1, len(a))])


def poly_eval(a: Poly, x):
    """Horner evaluation; ``x`` may be float, complex, Fraction or Decimal."""
    acc = 0
    for c in reversed(a):
        acc = acc * x + c
    return acc


def _float(x) -> float:
    """``float(x)`` for a non-negative exact number, inf when out of range."""
    try:
        return float(x)
    except OverflowError:
        return math.inf


def poly_eval_abs(a: Poly, x) -> float:
    """sum |c_k| |x|^k``: the first-order coefficient-perturbation scale.
    Evaluated in logs so the extreme coefficients of the bench (1e-150 in
    x^14) and their powers never overflow an intermediate."""
    ax = abs(x)
    if ax == 0.0:
        return abs(float(a[0]))
    lx = math.log(ax)
    terms = []
    for k, c in enumerate(a):
        c = _float(abs(c))
        if c:
            terms.append(math.log(c) + k * lx)
    if not terms:
        return 0.0
    m = max(terms)
    if m > 709.0:
        return math.inf
    return math.exp(m) * math.fsum(math.exp(t - m) for t in terms)


def poly_to_fractions(a: Poly) -> Poly:
    """Exact rational coefficients: floats become the Fraction of the exact
    binary value they hold, so a polynomial computed in floating point is
    isolated *as recorded*, with no hidden re-rounding."""
    out = []
    for c in a:
        if isinstance(c, Fraction):
            out.append(c)
        elif isinstance(c, int):
            out.append(Fraction(c))
        else:
            out.append(Fraction(float(c)))
    return poly_trim(out)


def poly_rem(a: Poly, b: Poly) -> Poly:
    """Remainder of ``a`` modulo ``b`` over the rationals (exact)."""
    a = poly_to_fractions(a)
    b = poly_to_fractions(b)
    if len(b) <= 1:
        if b[0] == 0:
            raise ZeroDivisionError("polynomial remainder by zero")
        return [Fraction(0)]
    a = list(a)
    inv = 1 / b[-1]
    while len(a) >= len(b) and not (len(a) == 1 and a[0] == 0):
        k = len(a) - len(b)
        f = a[-1] * inv
        if f:
            for i, c in enumerate(b):
                a[i + k] -= f * c
        a = poly_trim(a)
    return a


def poly_quo(a: Poly, b: Poly) -> Poly:
    """Quotient of ``a`` by ``b`` over the rationals (exact)."""
    a, b = poly_to_fractions(a), poly_to_fractions(b)
    if len(a) < len(b):
        return [Fraction(0)]
    out = [Fraction(0)] * (len(a) - len(b) + 1)
    rem = list(a)
    for k in range(len(out) - 1, -1, -1):
        f = rem[k + len(b) - 1] / b[-1]
        out[k] = f
        for i, c in enumerate(b):
            rem[i + k] -= f * c
    return poly_trim(out)


def poly_gcd(a: Poly, b: Poly) -> Poly:
    """Monic gcd over the rationals (``[1]`` when coprime)."""
    a, b = poly_to_fractions(a), poly_to_fractions(b)
    while not (len(b) == 1 and b[0] == 0):
        a, b = b, poly_rem(a, b)
    if len(a) == 1 and a[0] == 0:
        return [Fraction(0)]
    return poly_scale(a, 1 / a[-1])


def primitive(p: Poly) -> list[int]:
    """``p`` times the positive rational that makes its coefficients coprime
    integers: the same roots and signs, far cheaper to evaluate."""
    p = poly_to_fractions(p)
    den = math.lcm(*(c.denominator for c in p))
    ints = [c.numerator * (den // c.denominator) for c in p]
    content = math.gcd(*ints) or 1
    return [c // content for c in ints]


#: precision of the filtered sign test and its cache of converted coefficients
_CTX = Context(prec=60, Emax=999999999, Emin=-999999999)
_EPS = Decimal("1e-58")
_DEC: dict[int, tuple] = {}


def sign_at(p: list[int], x: Fraction) -> int:
    """Exact sign of an integer polynomial at ``x``.

    A 60-digit Horner evaluation decides it when the value exceeds a rigorous
    rounding bound (coefficient, argument and operation rounding, at most
    ``(4 n + 4)`` units on ``sum |c_k| |x|^k``); otherwise integer arithmetic
    on den^deg * p(num/den) does."""
    num, den = x.numerator, x.denominator
    cached = _DEC.get(id(p))
    if cached is None or cached[0] is not p:
        if len(_DEC) > 256:
            _DEC.clear()
        cached = _DEC[id(p)] = (p, [_CTX.create_decimal(c) for c in reversed(p)])
    xd = _CTX.divide(Decimal(num), Decimal(den))
    ax = abs(xd)
    val = mag = Decimal(0)
    fma = _CTX.fma
    for c in cached[1]:
        val = fma(val, xd, c)
        mag = fma(mag, ax, abs(c))
    if abs(val) > mag * _EPS * (4 * len(p) + 4):
        return _sign(val)
    acc, power = 0, 1
    for c in reversed(p):
        acc = acc * num + c * power
        power *= den
    return _sign(acc)


def sturm_sequence(p: Poly) -> list[list[int]]:
    """``[p, p', -rem(p, p'), -rem(...), ...]`` with exact coefficients.

    The gcd is *not* divided out: Sturm's theorem still counts the distinct
    real roots of a polynomial with multiple roots, and the sign-change test
    below then tells a simple root (sign change) from a tangency (none).
    """
    p = primitive(p)
    seq = [p, primitive(poly_deriv(p))]
    while len(seq[-1]) > 1:
        seq.append(primitive(poly_scale(poly_rem(seq[-2], seq[-1]), -1)))
    return seq


def _sign(x) -> int:
    return (x > 0) - (x < 0)


def sturm_variations(seq: list[Poly], x: Fraction) -> int | None:
    """Sign variations of the Sturm sequence at ``x``; ``None`` when ``x``
    is itself a root of the leading polynomial (an interval end must not be)."""
    signs = []
    for p in seq:
        s = sign_at(p, x)
        if s == 0:
            if p is seq[0]:
                return None
            continue
        signs.append(s)
    return sum(1 for a, b in zip(signs, signs[1:]) if a != b)


def sturm_count(seq: list[Poly], a: Fraction, b: Fraction) -> int | None:
    """Distinct real roots in the open interval ``(a, b)``; ``None`` when an
    end is a root of the leading polynomial."""
    va, vb = sturm_variations(seq, a), sturm_variations(seq, b)
    if va is None or vb is None:
        return None
    return va - vb


def root_bound(p: Poly) -> Fraction:
    """Fujiwara bound, rounded up to a power of two, above the magnitude of
    every root of ``p``: 2 max |c_{n-k} / c_n|^(1/k). Far tighter than the
    Cauchy bound when the coefficients span hundreds of decades."""
    p = poly_to_fractions(p)
    lead = abs(p[-1])
    n = len(p) - 1
    exp = 0
    for i, c in enumerate(p[:-1]):
        if c:
            q = abs(c) / lead
            # q < 2 ** bits
            bits = q.numerator.bit_length() - q.denominator.bit_length() + 1
            exp = max(exp, -(-bits // (n - i)))
    return Fraction(2) ** (exp + 1)


class Root:
    """An isolated real root of an exact polynomial.

    ``lo``/``hi`` bracket it (``lo < root < hi``), ``simple`` says whether the
    polynomial changes sign across the bracket (a simple root) or does not (an
    even-multiplicity root: a tangency), and ``value`` is the refined
    estimate: the midpoint of the final bracket, or the critical point for a
    tangency.
    """

    __slots__ = ("lo", "hi", "simple", "value", "slope_scale")

    def __init__(self, lo: Fraction, hi: Fraction, simple: bool, value: Fraction, slope_scale: float):
        self.lo, self.hi, self.simple, self.value, self.slope_scale = lo, hi, simple, value, slope_scale

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Root({float(self.value)!r}, simple={self.simple})"


def isolate_real_roots(p: Poly, *, rel_tol: float = 1e-12, max_intervals: int = 4096) -> list[Root]:
    """Every real root of ``p`` in ``(0, +inf)``, isolated exactly.

    Sturm counts split ``(0, bound]`` recursively until each interval holds
    exactly one distinct root; each is then refined by bisection until its
    width is below ``rel_tol`` times its magnitude. Intervals with a count of
    one and no sign change hold an even-multiplicity root: that root is the
    zero of ``p'`` inside the bracket, found by bisecting ``p'``, and is
    reported with ``simple=False``. ``None`` counts (an interval end landing
    on a root) are handled by nudging the end; a polynomial that is identically
    zero yields no roots.
    """
    p = poly_to_fractions(p)
    if len(p) <= 1:
        return []
    if p[0] == 0:
        # x = 0 is a root: the callers handle the DC limit separately, so
        # factor it out and isolate the rest.
        k = 0
        while k < len(p) and p[k] == 0:
            k += 1
        return isolate_real_roots(p[k:], rel_tol=rel_tol, max_intervals=max_intervals)
    seq = sturm_sequence(p)
    bound = root_bound(p)
    total = sturm_count(seq, Fraction(0), bound)
    if total is None:
        bound += 1
        total = sturm_count(seq, Fraction(0), bound)
    if not total:
        return []
    pending = [(Fraction(0), bound, total)]
    singles: list[tuple[Fraction, Fraction]] = []
    while pending:
        a, b, n = pending.pop()
        m = (a + b) / 2
        if m <= a or m >= b:  # pragma: no cover - exhausted resolution
            singles.append((a, b))
            continue
        left = sturm_count(seq, a, m)
        if left is None:  # m is a root: count on a nudged midpoint instead
            m2 = (m + b) / 2 if (m + b) / 2 < b else (a + m) / 2
            left = sturm_count(seq, a, m2)
            right = sturm_count(seq, m2, b)
            m = m2
        else:
            right = n - left
        if left is None or right is None:
            singles.append((a, b))
            continue
        if left == 1:
            singles.append((a, m))
        elif left > 1:
            pending.append((a, m, left))
        if right == 1:
            singles.append((m, b))
        elif right > 1:
            pending.append((m, b, right))
        if len(singles) + len(pending) > max_intervals:
            raise ValueError("root isolation exceeded max_intervals")
    roots = []
    dp = poly_deriv(p)
    # Refine on the square-free part p / gcd(p, p'): it has the same distinct
    # roots, all simple, so it changes sign at each one. (Bisecting p' is not
    # safe: a bracket with one root of p may hold several stationary points.)
    # The last non-zero Sturm element is that gcd up to a constant.
    last = seq[-1]
    g = seq[-2] if len(last) == 1 and last[0] == 0 else [Fraction(1)]
    sf = primitive(poly_quo(p, g) if len(g) > 1 else p)
    exact_p = seq[0]
    for a, b in singles:
        simple = (sign_at(exact_p, a) > 0) != (sign_at(exact_p, b) > 0)
        lo, hi = a, b
        flo = sign_at(sf, lo)
        while hi - lo > Fraction(rel_tol) * max(abs(lo), abs(hi)) and hi > lo:
            m = (lo + hi) / 2
            fm = sign_at(sf, m)
            if fm == 0:
                lo = hi = m
                break
            if (fm > 0) == (flo > 0):
                lo, flo = m, fm
            else:
                hi = m
        value = (lo + hi) / 2
        slope = _float(abs(poly_eval(dp, value) if simple else poly_eval(poly_deriv(dp), value)))
        roots.append(Root(a, b, simple, value, slope))
    roots.sort(key=lambda r: r.value)
    return roots


def root_uncertainty(p: Poly, root: Root, coeff_rel: float) -> float:
    """First-order bound on the shift of ``root`` when every coefficient of
    ``p`` is perturbed by ``coeff_rel`` relative: |dp| <= coeff_rel *
    sum|c_k||x|^k, and dx = dp / p'(x) (p''/2 for a tangency)."""
    if root.slope_scale == 0.0:
        return math.inf
    return coeff_rel * poly_eval_abs(p, float(root.value)) / root.slope_scale


def routh_table(p: Poly) -> list[list[Fraction]]:
    """The Routh table of ``p`` (exact), or raises ``ValueError`` for the two
    degenerate cases a pole decision must not paper over: a zero leading
    coefficient (degree loss) and a zero first element with a non-zero row
    (imaginary-axis roots: the auxiliary-polynomial case)."""
    p = poly_to_fractions(p)
    if len(p) < 2 or p[-1] == 0:
        raise ValueError("routh_table: polynomial has no positive-degree leading term")
    cols = (len(p) + 1) // 2
    r0 = [p[len(p) - 1 - 2 * i] if len(p) - 1 - 2 * i >= 0 else Fraction(0) for i in range(cols)]
    r1 = [p[len(p) - 2 - 2 * i] if len(p) - 2 - 2 * i >= 0 else Fraction(0) for i in range(cols)]
    rows = [r0, r1]
    for n in range(2, len(p)):
        prev, prev2 = rows[-1], rows[-2]
        a = prev[0]
        if a == 0:
            raise ValueError("routh_table: zero first element (imaginary-axis or symmetric roots)")
        row = []
        for c in range(1, cols):
            row.append((a * prev2[c] - prev2[0] * prev[c]) / a)
        row.append(Fraction(0))
        rows.append(row)
        if all(x == 0 for x in row):
            raise ValueError("routh_table: zero row (roots symmetric about the origin)")
    return rows


def routh_rhp_count(p: Poly) -> int:
    """Number of roots with a positive real part (exact)."""
    rows = routh_table(p)
    firsts = [r[0] for r in rows]
    return sum(1 for a, b in zip(firsts, firsts[1:]) if (a > 0) != (b > 0))


def _newton_polygon_starts(p: list[float]) -> list[complex]:
    """Initial root estimates on the circles given by the upper convex hull of
    (k, log|c_k|), so root magnitudes decades apart each get their own start."""
    hull: list[tuple[int, float]] = []
    for k, c in enumerate(p):
        if c == 0.0:
            continue
        y = math.log(abs(c))
        while len(hull) > 1:
            (x1, y1), (x2, y2) = hull[-2], hull[-1]
            if (y2 - y1) * (k - x1) <= (y - y1) * (x2 - x1):
                hull.pop()
            else:
                break
        hull.append((k, y))
    zeros: list[complex] = []
    for (k1, y1), (k2, y2) in zip(hull, hull[1:]):
        m = k2 - k1
        radius = math.exp((y1 - y2) / m)
        zeros += [radius * cmath.exp(1j * (2 * math.pi * j / m + 0.4 + k1)) for j in range(m)]
    return zeros


def poly_roots(p: Poly, iters: int = 500) -> list[complex]:
    """Aberth-Ehrlich roots of ``p`` in floating point (reported locations
    only; the stability decision is the Routh test). A root whose backward
    error stays above 1e-9 comes back nan, i.e. unresolved."""
    p = [float(c) for c in poly_trim(p)]
    n = len(p) - 1
    if n <= 0:
        return []
    zero_roots = 0
    while p[zero_roots] == 0.0:
        zero_roots += 1
    p = p[zero_roots:]
    n = len(p) - 1
    if n == 0:
        return [0j] * zero_roots
    zeros = _newton_polygon_starts(p)
    dp = poly_deriv(p)
    for _ in range(iters):
        moved = 0.0
        for k in range(n):
            z = zeros[k]
            val = poly_eval(p, z)
            if val == 0:
                continue
            d = poly_eval(dp, z)
            if d == 0:
                zeros[k] = z * (1 + 1e-6) + 1e-6
                moved = 1.0
                continue
            ratio = val / d
            repel = sum(1.0 / (z - zeros[j]) for j in range(n) if j != k and z != zeros[j])
            step = ratio / (1.0 - ratio * repel)
            zeros[k] = z - step
            moved = max(moved, abs(step) / max(abs(z), 1e-300))
        if moved < 1e-15:
            break
    out = []
    for z in zeros:
        scale = poly_eval_abs(p, z)
        ok = math.isfinite(abs(z)) and scale > 0 and abs(poly_eval(p, z)) <= 1e-9 * scale
        out.append(z if ok else complex(math.nan, math.nan))
    return [0j] * zero_roots + out


def poly_from_roots(roots) -> Poly:
    """Monic real polynomial with the given real or conjugate roots."""
    p: Poly = [1.0]
    for r in roots:
        p = poly_mul(p, [-r, 1.0])
    scale = max(abs(c) for c in p)
    if any(abs(c.imag) > 1e-9 * scale for c in p):
        raise ValueError("poly_from_roots: roots are not closed under conjugation")
    return [float(c.real) for c in p]
