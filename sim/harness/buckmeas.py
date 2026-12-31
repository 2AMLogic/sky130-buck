"""Waveform measurement helpers for a switching buck converter.

BLOCK-SPECIFIC EXTENSION of the generic core (README.md, "Extension
points"): pure functions over ngspice ``wrdata`` columns, standard library
only, with no PDK and no simulator, so they unit-test on synthetic
waveforms on a bare host. Ported from 2AMLogic/gf180-buck
``sim/lib/buckmeas.py`` (CLAUDE.md names that canary as the pattern to copy)
and trimmed to what this block measures:

    parse_wrdata / read_wrdata   wrdata text or file -> ``{name: [floats]}``
    window_mean                  mean of a signal over ``[t0, t1]``
    average_power                mean of ``v * i`` over a window
    efficiency                   Pout / Pin
    periodic_ripple              peak-to-peak over whole switching cycles
    switching_frequency          from V(sw) crossings of VIN / 2
    settle                       steady-state test on consecutive windows
    ideal_vout                   hand-derived open-loop DC answer

Every result restates the window it was measured on. Nothing here compares a
number against a limit (that is :mod:`harness.buck`'s ``grade``), and a value
that cannot be measured comes back as ``None`` or a ``settled`` flag, never
as a number that would pass a check.
"""

from __future__ import annotations

import bisect
import math
from pathlib import Path

WINDOW_CYCLES = 20
MEAN_TOL = 1e-3
IPK_TOL = 1e-2
MIN_FSW_CYCLES = 10
_EPS_CYCLES = 1e-6


def require_finite(name: str, values: list[float]) -> None:
    """A ``ValueError`` naming the first non-finite sample of column ``name``.

    A NaN compares false against every bound, so left in a column it drops out
    of a peak or a mean silently and can turn a failing point into a passing
    one; every waveform is checked before it is reduced."""
    for k, value in enumerate(values):
        if not math.isfinite(value):
            raise ValueError(f"column {name!r}: non-finite sample {value!r} at index {k}")


def validate_columns(data: dict[str, list[float]], names: tuple[str, ...]) -> None:
    """Every column of ``names`` present, equally long and finite throughout;
    a ``ValueError`` with a diagnostic otherwise."""
    missing = [n for n in names if n not in data]
    if missing:
        raise ValueError(f"waveform has no column(s) {', '.join(missing)}")
    lengths = {n: len(data[n]) for n in names}
    if len(set(lengths.values())) > 1:
        raise ValueError(f"waveform column lengths differ: {lengths}")
    for n in names:
        require_finite(n, data[n])


def parse_wrdata(
    text: str, names: tuple[str, ...], *, headerless_repeated_scale: bool = False
) -> dict[str, list[float]]:
    """Parse ngspice ``wrdata`` output into ``{name: [floats]}``.

    ``names[0]`` is the time column. Accepts the ``set wr_singlescale``
    layout (one time column) and the default one (a time column repeated
    before every vector). A ``wr_vecnames`` header is accepted only before the
    first data row, and only as a line none of whose tokens is a number.
    Set ``headerless_repeated_scale`` to require the default ngspice format
    (no header and a time column before every vector); every time column of a
    row must then equal the first.
    Data rows must have a consistent width and finite numeric values.
    At least two samples in nondecreasing time order are required.
    """
    n = len(names) - 1
    rows: list[list[float]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        parts = line.split()
        if not parts:
            continue
        values: list[float] = []
        bad: list[str] = []
        for p in parts:
            try:
                values.append(float(p))
            except ValueError:
                bad.append(p)
        if bad:
            if not headerless_repeated_scale and not rows and not values:
                continue  # the header
            raise ValueError(f"line {lineno}: non-numeric value {bad[0]!r} in a data row")
        for p, v in zip(parts, values):
            if not math.isfinite(v):
                raise ValueError(f"line {lineno}: non-finite value {p!r}")
        rows.append(values)
    if len(rows) < 2:
        raise ValueError(f"fewer than 2 numeric rows ({len(rows)}); nothing to measure")
    width = len(rows[0])
    if width == 2 * n:
        value_cols = range(1, 2 * n, 2)
    elif headerless_repeated_scale:
        raise ValueError(f"{width} columns, expected {2 * n} (repeated scale)")
    elif width == n + 1:
        value_cols = range(1, n + 1)
    else:
        raise ValueError(f"{width} columns, expected {n + 1} (singlescale) or {2 * n}")
    if any(len(r) != width for r in rows):
        raise ValueError("ragged rows")
    if headerless_repeated_scale:
        for k, r in enumerate(rows, 1):
            for name, col in zip(names[1:], value_cols):
                if r[col - 1] != r[0]:
                    raise ValueError(
                        f"data row {k}: {name!r} time {r[col - 1]!r} differs from row time {r[0]!r}"
                    )
    data = {names[0]: [r[0] for r in rows]}
    for name, col in zip(names[1:], value_cols):
        data[name] = [r[col] for r in rows]
    t = data[names[0]]
    if any(b < a for a, b in zip(t, t[1:])):
        raise ValueError("time is not monotonic")
    return data


def read_wrdata(
    path: str | Path, names: tuple[str, ...], *, headerless_repeated_scale: bool = False
) -> dict[str, list[float]]:
    """:func:`parse_wrdata` on a file; a read error names the file."""
    path = Path(path)
    try:
        text = path.read_text()
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"{path}: cannot read wrdata ({exc})") from exc
    try:
        return parse_wrdata(text, names, headerless_repeated_scale=headerless_repeated_scale)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def _interp(t: list[float], y: list[float], x: float) -> float:
    i = bisect.bisect_right(t, x)
    if i == 0:
        return y[0]
    if i >= len(t):
        return y[-1]
    t0, t1 = t[i - 1], t[i]
    if t1 == t0:
        return y[i]
    return y[i - 1] + (y[i] - y[i - 1]) * (x - t0) / (t1 - t0)


def window(
    t: list[float], ys: list[list[float]], t0: float, t1: float
) -> tuple[list[float], list[list[float]]]:
    """Samples of each signal in ``ys`` over ``[t0, t1]``, with interpolated
    end points. ``t0`` or ``t1`` outside the data is a ``ValueError``: a
    window is never silently clipped to what happens to be saved."""
    if t1 <= t0:
        raise ValueError(f"empty window [{t0!r}, {t1!r}]")
    if t0 < t[0] - _EPS_CYCLES * (t[-1] - t[0]) or t1 > t[-1] + _EPS_CYCLES * (t[-1] - t[0]):
        raise ValueError(f"window [{t0!r}, {t1!r}] lies outside the data [{t[0]!r}, {t[-1]!r}]")
    lo = bisect.bisect_right(t, t0)
    hi = bisect.bisect_left(t, t1)
    tt = [t0] + t[lo:hi] + [t1]
    return tt, [[_interp(t, y, t0)] + y[lo:hi] + [_interp(t, y, t1)] for y in ys]


def _integral(tt: list[float], yy: list[float]) -> float:
    return sum(0.5 * (yy[i] + yy[i - 1]) * (tt[i] - tt[i - 1]) for i in range(1, len(tt)))


def window_mean(t: list[float], y: list[float], t0: float, t1: float) -> float:
    """Trapezoidal mean of ``y`` over ``[t0, t1]`` (piecewise-linear signal)."""
    tt, (yy,) = window(t, [y], t0, t1)
    return _integral(tt, yy) / (t1 - t0)


def average_power(t: list[float], v: list[float], i: list[float], t0: float, t1: float) -> float:
    """Mean of the instantaneous power ``v * i`` over ``[t0, t1]``."""
    return window_mean(t, [a * b for a, b in zip(v, i)], t0, t1)


def efficiency(pout_w: float | None, pin_w: float | None) -> float | None:
    """``pout_w / pin_w``, or ``None`` when the ratio is undefined (a missing
    or non-finite value, or no input power): never a number that could pass."""
    if pout_w is None or pin_w is None:
        return None
    if not (math.isfinite(pout_w) and math.isfinite(pin_w)) or pin_w <= 0:
        return None
    return pout_w / pin_w


def lerp_crossing(t0: float, t1: float, a: float, b: float, level: float) -> float:
    """Time at which the segment ``(t0, a) -> (t1, b)`` passes ``level``."""
    return t0 + (level - a) / (b - a) * (t1 - t0)


def crossings(
    t: list[float],
    y: list[float],
    level: float,
    rising: bool = True,
    t_from: float | None = None,
) -> list[float]:
    """Linearly interpolated crossing times of ``y`` through ``level``.

    Rising: ``y[i-1] < level <= y[i]``; falling: ``y[i-1] >= level > y[i]``.
    Crossings before ``t_from`` are omitted. The one edge-timing definition
    for the switching frequency and the dead-time measures.
    """
    out: list[float] = []
    for i in range(1, len(t)):
        if t_from is not None and t[i] < t_from:
            continue
        up = y[i - 1] < level <= y[i]
        down = y[i - 1] >= level > y[i]
        if (rising and up) or (not rising and down):
            out.append(lerp_crossing(t[i - 1], t[i], y[i - 1], y[i], level))
    return out


def cycle_floor(t_x: float, f_sw: float, t_clk0: float = 0.0) -> float:
    """Latest commanded-clock boundary at or before ``t_x``."""
    return t_clk0 + math.floor((t_x - t_clk0) * f_sw + _EPS_CYCLES) / f_sw


def periodic_ripple(
    t: list[float], vout: list[float], f_sw: float, t_end: float, cycles: int = WINDOW_CYCLES
) -> dict:
    """Peak-to-peak Vout over the ``cycles`` whole switching cycles ending at
    ``t_end`` (a cycle boundary; see :func:`cycle_floor`), so no partial cycle
    at either end can bias the answer. ``per_cycle_pp_v`` lists each cycle on
    its own."""
    if cycles < 1:
        raise ValueError(f"cycles must be >= 1, got {cycles!r}")
    t0 = t_end - cycles / f_sw
    tt, (vv,) = window(t, [vout], t0, t_end)
    per_cycle = []
    for k in range(cycles):
        a = t_end - (cycles - k) / f_sw
        _, (cv,) = window(tt, [vv], a, a + 1.0 / f_sw)
        per_cycle.append(max(cv) - min(cv))
    return {
        "pp_v": max(vv) - min(vv),
        "per_cycle_pp_v": per_cycle,
        "cycles": cycles,
        "t_start_s": t0,
        "t_end_s": t_end,
    }


def switching_frequency(
    t: list[float],
    vsw: list[float],
    vin: float,
    t0: float,
    t1: float,
    *,
    min_cycles: int = MIN_FSW_CYCLES,
) -> dict:
    """Switching frequency from rising crossings of ``vin / 2`` on V(sw) in
    ``[t0, t1]``, Schmitt-guarded (armed only after V(sw) fell below
    ``vin / 4``) against edge ringing. ``available`` is False, and ``hz``
    None, below ``min_cycles`` cycles in the window."""
    vth, vlo = vin / 2.0, vin / 4.0
    armed = False
    xs: list[float] = []
    for i in range(1, len(t)):
        if vsw[i - 1] < vlo:
            armed = True
        if armed and vsw[i - 1] < vth <= vsw[i]:
            x = lerp_crossing(t[i - 1], t[i], vsw[i - 1], vsw[i], vth)
            armed = False
            if t0 <= x <= t1:
                xs.append(x)
    cycles = max(len(xs) - 1, 0)
    res = {
        "available": False,
        "hz": None,
        "cycles": cycles,
        "t_start_s": t0,
        "t_end_s": t1,
        "min_cycles": min_cycles,
    }
    if cycles < min_cycles:
        res["reason"] = f"{cycles} cycles in window, need >= {min_cycles}"
        return res
    res.update(available=True, hz=cycles / (xs[-1] - xs[0]))
    return res


def settle(
    t: list[float],
    vout: list[float],
    il: list[float],
    f_sw: float,
    *,
    t_end: float | None = None,
    t_clk0: float = 0.0,
    window_cycles: int = WINDOW_CYCLES,
    mean_tol: float = MEAN_TOL,
    ipk_tol: float = IPK_TOL,
) -> dict:
    """Steady-state test on consecutive ``window_cycles`` windows stepped back
    from ``t_end`` (the last saved cycle boundary when omitted).

    Settled iff the last two windows differ by less than ``mean_tol``
    (relative) in mean Vout and ``ipk_tol`` in peak I(L). ``measure_window_s``
    is the last window, the one every other measure is taken on. A run too
    short for two windows, or a window outside the data, is not settled; the
    result says why.
    """
    span = window_cycles / f_sw
    t_end = cycle_floor(t[-1], f_sw, t_clk0) if t_end is None else t_end
    res: dict = {
        "settled": False,
        "window_cycles": window_cycles,
        "t_end_s": t_end,
        "mean_tol": mean_tol,
        "ipk_tol": ipk_tol,
        "mean_vout_delta_rel": None,
        "ipk_delta_rel": None,
        "measure_window_s": None,
    }

    def stats(k: int):
        a, b = t_end - (k + 1) * span, t_end - k * span
        if a < t[0]:
            return None
        tt, (vv, ii) = window(t, [vout, il], a, b)
        return a, _integral(tt, vv) / span, max(ii)

    w0, w1 = stats(0), stats(1)
    if w0 is None or w1 is None:
        res["reason"] = f"run shorter than 2 x {window_cycles} cycles before t_end"
        return res
    dm = abs(w0[1] - w1[1]) / max(abs(w0[1]), 1e-30)
    di = abs(w0[2] - w1[2]) / max(abs(w0[2]), 1e-30)
    res.update(mean_vout_delta_rel=dm, ipk_delta_rel=di, measure_window_s=[w0[0], t_end])
    if dm < mean_tol and di < ipk_tol:
        res["settled"] = True
    else:
        res["reason"] = "consecutive windows differ by more than the tolerances"
    return res


def ideal_vout(
    vin: float,
    duty: float,
    i_load: float,
    *,
    dcr: float,
    r_wire: float,
    wires: int,
    ron_hs: float,
    ron_ls: float,
) -> float:
    """Hand-derived open-loop DC answer: ``duty * VIN`` less the DC drops.
    The bond wires and the inductor DCR carry the load current all cycle; the
    VIN path (wires + HS) for ``duty`` of it, the GND path (wires + LS) for
    the rest. Body-diode conduction during the dead time is not included."""
    r_net = r_wire / wires
    r_path = dcr + r_net + duty * (r_net + ron_hs) + (1.0 - duty) * (r_net + ron_ls)
    return duty * vin - i_load * r_path
