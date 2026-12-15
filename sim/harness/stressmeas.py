"""Terminal-stress and gate-drive dead-time measures on a half bridge.

BLOCK-SPECIFIC EXTENSION of the generic core (README.md, "Extension
points"): pure functions over waveform columns, standard library only. Ported
from 2AMLogic/gf180-buck ``sim/lib/stressmeas.py`` and made device-polarity
agnostic: a device is described by its source, drain and gate node voltages,
and :func:`gate_drive` turns a gate waveform into the on-voltage of an NMOS
(``Vgs``) or a PMOS (``Vsg``).

    gate_drive          gate and source waveforms -> on-voltage by device kind
    dead_time           break-before-make intervals and the overlap time
    terminal_voltages   per-sample Vgs / Vds / Vgd of one device
    terminal_peaks      largest |Vgs|, |Vgd|, |Vds| with the time of each
    on_level            the level a node settles at while a device is on

CLAUDE.md's voltage-domain discipline is what these feed: every switch-node,
gate-drive and high-voltage-sense transistor is a 5 V-rated ``sky130_fd_pr``
device with explicit terminal overvoltage assertions. The assertions
themselves (which peak against which limit) live in :mod:`harness.buck`, with
the limits read from ``sim/limits.json``; nothing here holds a number.
"""

from __future__ import annotations

from bisect import bisect_right

from .buckmeas import crossings, lerp_crossing, require_finite

TERMINALS = ("vgs", "vgd", "vds")
DEVICE_KINDS = ("nmos", "pmos")


def gate_drive(gate: list[float], source: list[float], kind: str) -> list[float]:
    """Per-sample on-voltage: ``Vgs`` for ``nmos``, ``Vsg`` for ``pmos``
    (positive when the device is on). An unknown ``kind`` is a ``ValueError``."""
    if kind == "nmos":
        return [g - s for g, s in zip(gate, source)]
    if kind == "pmos":
        return [s - g for g, s in zip(gate, source)]
    raise ValueError(f"unknown device kind {kind!r}; expected one of {DEVICE_KINDS}")


def _above_interval(
    t0: float, t1: float, y0: float, y1: float, level: float
) -> tuple[float, float] | None:
    """Sub-interval of the segment ``[t0, t1]`` on which the linear signal
    from ``y0`` to ``y1`` is above ``level`` (the crossing time interpolated
    as in :func:`harness.buckmeas.crossings`), or None when it never is."""
    if y0 > level and y1 > level:
        return t0, t1
    if y0 <= level and y1 <= level:
        return None
    tc = lerp_crossing(t0, t1, y0, y1, level)
    return (t0, tc) if y0 > level else (tc, t1)


def dead_time(
    t: list[float],
    hs_on: list[float],
    ls_on: list[float],
    vth_hs: float,
    vth_ls: float,
    t0: float,
    t1: float,
) -> dict:
    """Break-before-make intervals of the two gate drives on ``[t0, t1]``.

    ``hs_on`` / ``ls_on`` are the on-voltages (:func:`gate_drive`); a device
    counts as on above its threshold. ``td_hs_off_to_ls_on_s`` lists, per HS
    turn-off, the time to the next LS turn-on; ``td_ls_off_to_hs_on_s`` the
    other way round. Shoot-through (the other device still on at a turn-on)
    never shows as a negative dead time: the pair becomes the next cycle's
    transition, a dead time of nearly a period, which an upper bound on the
    dead time catches. ``overlap_s`` is the time both devices are above their
    thresholds at once: within every saved interval each on-voltage is taken
    as linear and its above-threshold span is bounded by the same
    interpolated crossing as the edge timing, so an overlap that begins and
    ends between two saved samples is still counted; any non-zero value
    breaks the zero-overlap rule. ``min_s`` /
    ``max_s`` cover both lists and are None without a single complete pair
    (a window edge cuts a transition, which is then not counted).
    """
    idx = [i for i in range(len(t)) if t0 <= t[i] <= t1]
    tt = [t[i] for i in idx]
    hn = [hs_on[i] for i in idx]
    ln = [ls_on[i] for i in idx]
    hs_off, hs_on_x = crossings(tt, hn, vth_hs, False), crossings(tt, hn, vth_hs, True)
    ls_off, ls_on_x = crossings(tt, ln, vth_ls, False), crossings(tt, ln, vth_ls, True)

    def pairs(offs: list[float], ons: list[float]) -> list[float]:
        out = []
        for k, o in enumerate(offs):
            j = bisect_right(ons, o)
            if j < len(ons) and (k + 1 == len(offs) or ons[j] < offs[k + 1]):
                out.append(ons[j] - o)
        return out

    td_hs_ls = pairs(hs_off, ls_on_x)
    td_ls_hs = pairs(ls_off, hs_on_x)
    overlap = 0.0
    for k in range(1, len(tt)):
        hs_span = _above_interval(tt[k - 1], tt[k], hn[k - 1], hn[k], vth_hs)
        ls_span = _above_interval(tt[k - 1], tt[k], ln[k - 1], ln[k], vth_ls)
        if hs_span is not None and ls_span is not None:
            overlap += max(0.0, min(hs_span[1], ls_span[1]) - max(hs_span[0], ls_span[0]))
    allv = td_hs_ls + td_ls_hs
    return {
        "td_hs_off_to_ls_on_s": td_hs_ls,
        "td_ls_off_to_hs_on_s": td_ls_hs,
        "n_pairs": [len(td_hs_ls), len(td_ls_hs)],
        "min_s": min(allv) if allv else None,
        "max_s": max(allv) if allv else None,
        "overlap_s": overlap,
        "t_start_s": t0,
        "t_end_s": t1,
    }


def terminal_voltages(
    source: list[float], drain: list[float], gate: list[float]
) -> dict[str, list[float]]:
    """Per-sample terminal-to-terminal voltages of one device, each taken at
    the terminal named first: ``vgs = Vg - Vs``, ``vds = Vd - Vs``,
    ``vgd = Vg - Vd``. Sign is kept; the PMOS readings come out negative."""
    return {
        "vgs": [g - s for g, s in zip(gate, source)],
        "vds": [d - s for d, s in zip(drain, source)],
        "vgd": [g - d for g, d in zip(gate, drain)],
    }


def on_level(y: list[float], on: list[bool]) -> float | None:
    """Level ``y`` settles at while a device is on: the mean over the central
    half of every run of consecutive on-samples (the edge transients at each
    end of a run are excluded), averaged over the runs. None without a run of
    at least four samples."""
    if len(y) != len(on):
        raise ValueError(f"column lengths differ: y={len(y)} on={len(on)}")
    levels: list[float] = []
    k = 0
    while k < len(on):
        if not on[k]:
            k += 1
            continue
        j = k
        while j < len(on) and on[j]:
            j += 1
        if j - k >= 4:
            levels.append(sum(y[k + (j - k) // 4: j - (j - k) // 4]) / (j - k - 2 * ((j - k) // 4)))
        k = j
    return sum(levels) / len(levels) if levels else None


def terminal_peaks(
    t: list[float], source: list[float], drain: list[float], gate: list[float]
) -> dict[str, dict]:
    """Largest magnitude of each terminal voltage over the whole waveform,
    with its signed value and the time it occurred: ``{terminal: {"abs_v",
    "signed_v", "t_s"}}``. A shorter waveform column or a non-finite sample
    (a NaN would otherwise vanish from the peak) is a ``ValueError``."""
    if not (len(t) == len(source) == len(drain) == len(gate)):
        raise ValueError(
            f"column lengths differ: t={len(t)} source={len(source)} "
            f"drain={len(drain)} gate={len(gate)}"
        )
    for label, column in (("t", t), ("source", source), ("drain", drain), ("gate", gate)):
        require_finite(label, column)
    out: dict[str, dict] = {}
    for name, y in terminal_voltages(source, drain, gate).items():
        k = max(range(len(y)), key=lambda j: (abs(y[j]), -j))
        out[name] = {"abs_v": abs(y[k]), "signed_v": y[k], "t_s": t[k]}
    return out
