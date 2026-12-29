"""Averaged voltage-mode buck with a type-III compensator: the ideal-amplifier
loop-gain model of the compensation study (issue #26).

STUDY SUPPORT, standard library only. The circuit is the sky130 spec's
section 0.2 / 0.3 fixture around an averaged (CCM) PWM switch, the external
divider and a type-III compensator built on an ideal error amplifier, and the
loop gain is extracted as an exact rational function L(s) = N(s)/D(s) so that
spec section 0.4's contact rules (every unity contact, every negative-real
contact, DC and infinite-frequency limits, the reclosed poles) are applied by
root isolation rather than by reading a sampled plot.

Circuit (every value a named parameter of :class:`Fixture`,
:class:`OperatingPoint`, :class:`Compensator`, :class:`Amplifier`):

    feed      Vs behind R_feed (50 mohm) at the board VIN pin, with the
              4.7 uF input capacitor (ESR, 1 nH ESL) from the pin to board GND
    package   two parallel bond wires per power net (R, L each), one wire
              for FB, a 0.5 pF pad shunt from every die-side pad to the
              board-side GND pin, zero coupling
    switch    averaged PWM switch: v(sw_d) - v(gnd_d) = clamp(vc/vramp) *
              (vin_d - gnd_d), i(vin_d) = duty * i(sw_d); linearised at the
              solved closed-loop DC operating point
    power     inductor L + DCR with the 3 pF winding capacitance across the
              board SW pin and VOUT; output capacitor C + ESR + 1 nH ESL
    load      ideal current sink (infinite small-signal impedance)
    divider   R_top from VOUT to the board FB tap, 600 kohm tap to board GND
    FB wire   R + L from the tap to the die FB pad, 0.5 pF pad shunt
    compens.  R1 || (R3 + 1/sC3) from the FB pad to the inverting input,
              (Rz + 1/sC1) || C2 from there to the control node; VREF at the
              non-inverting input; amplifier A(s) = a0 / (1 + s/wp)

Not modelled, by design of this study: EN loading (EN tied to the VIN pin
with zero input current), the VDDC network (the ideal amplifier draws no
supply current, so it dangles), switch on-resistance, dead time and the PWM
sample-and-hold (the switched bench cross-checks the last one).

Injection (spec 0.4, error summing junction; the default ``cut="junction"``):
the voltage loop is cut between
the FB pad and the compensator's input network. The injected perturbation eps
is the FB-pad voltage applied to the compensator; the returned perturbation
is the FB-pad voltage the loop (compensator -> modulator -> plant -> divider
-> FB wire) brings back, and L = -returned / injected in that polarity. The
loop-output node keeps a copy of the input network's load (R1 || (R3 + 1/sC3)
to VREF) so both sides of the cut see the closed-loop loading. Reclosing is
imposing injected = returned, so 1 + L = 0 gives the characteristic equation
(times the copied network's own stable factor). The internal poles are computed
from the reclosed circuit's determinant, not from D + N.

The ideal amplifier is a nullor (v(fbn) = v(vref), output current unknown);
the ngspice deck stands in a flat 10^6 VCVS for it, and the deck's loop gain
is cross-checked against the same finite-gain model, so the two agree to
tight tolerance while the ideal-amplifier margins are recorded separately.
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass, field, replace
from decimal import Decimal, getcontext
from fractions import Fraction

from . import rational as R

TWO_PI = 2.0 * math.pi
#: significant digits of the exact (decimal) evaluation path
PREC = 70
#: interpolated coefficients below this fraction of the largest scaled one are
#: rounding noise. It must stay far below (radius / |s_max|)^degree: real
#: high-order terms carry the response at GHz contacts.
NOISE_FLOOR = 1e-55
#: agreement required between the extracted polynomials and direct solves, and
#: of each reported contact with a direct solve at its frequency
MODEL_REL_TOL = 1e-9
CONTACT_REL_TOL = 1e-6
#: furthest a contact may move when refined on direct solves
REFINE_REL_SPAN = 1e-3

#: Spec 0.2 divider: R_top from VOUT to FB by setpoint (0.600 V at FB).
RTOP_BY_VOUT = {1.0: 400e3, 1.8: 1.2e6, 2.5: 1.9e6}
VOUTS = (1.0, 1.8, 2.5)
VINS = (3.0, 3.3, 5.0, 5.5)
ILOADS = (0.2375, 0.25)
FSW_HZ = 2.0e6


@dataclass(frozen=True)
class Amplifier:
    """The error-amplifier model: ``a0`` DC gain, ``fp_hz`` None (flat) or a
    single pole (GBW = a0 * fp_hz)."""

    a0: float = 1.0e6
    fp_hz: float | None = None
    ideal: bool = False
    #: parallel first-order sections ``((gain, pole_hz), ...)``:
    #: A(s) = sum gain / (1 + s / (2 pi pole_hz)). Replaces a0/fp_hz when set.
    sections: tuple = ()

    @property
    def gbw_hz(self) -> float | None:
        return None if self.fp_hz is None else self.a0 * self.fp_hz

    def gain(self, s: complex) -> complex:
        if self.sections:
            return sum(g / (1.0 + s / (TWO_PI * fp)) for g, fp in self.sections)
        if self.fp_hz is None:
            return complex(self.a0)
        return self.a0 / (1.0 + s / (TWO_PI * self.fp_hz))

    def pole_poly(self) -> list:
        """1 + s/wp as a coefficient list (``[1]`` when flat)."""
        return [1.0] if self.fp_hz is None else [1.0, 1.0 / (TWO_PI * self.fp_hz)]


@dataclass(frozen=True)
class Compensator:
    """Type-III network values (SI units) and the PWM ramp height."""

    r1: float
    rz: float
    c1: float
    c2: float
    r3: float
    c3: float
    vramp: float = 1.0
    #: VIN feedforward: when set, the ramp height is ``kff`` times the die VIN
    #: (vin_d - gnd_d) and ``vramp`` is ignored
    kff: float | None = None
    #: corner of the first-order lag on the sensed die VIN: an integrating ramp
    #: averages VIN over the cycle (group delay T/2, i.e. fsw / pi)
    ff_hz: float = FSW_HZ / math.pi
    #: parasitic capacitance from the inverting input to die ground (sensitivity)
    c_fbn: float = 0.0

    def describe(self) -> dict[str, float]:
        ramp = ({"vramp_v": self.vramp} if self.kff is None else
                {"kff_v_per_v": self.kff, "ff_sense_corner_hz": self.ff_hz})
        return {**ramp,
            "r1_ohm": self.r1, "rz_ohm": self.rz, "c1_f": self.c1, "c2_f": self.c2,
            "r3_ohm": self.r3, "c3_f": self.c3,
            "fz1_hz": 1.0 / (TWO_PI * self.rz * self.c1),
            "fz2_hz": 1.0 / (TWO_PI * (self.r1 + self.r3) * self.c3),
            "fp1_hz": (self.c1 + self.c2) / (TWO_PI * self.rz * self.c1 * self.c2),
            "fp2_hz": 1.0 / (TWO_PI * self.r3 * self.c3),
            "midband_gain": self.rz / self.r1,
        }

    def with_zero_moved(self, fz1_hz: float) -> "Compensator":
        """The same network with its first zero displaced to ``fz1_hz``
        (c1 rescaled; every other value unchanged): the negative control."""
        return replace(self, c1=1.0 / (TWO_PI * self.rz * fz1_hz))


@dataclass(frozen=True)
class Fixture:
    """Spec 0.2 / 0.3 external parts and package (SI units). ``r_top`` is the
    setpoint's divider resistor; the VDDC values are carried for the record
    and the deck but have no effect under the ideal amplifier."""

    name: str
    kind: str                      # "ext" | "typical" | "vddc"
    l_ind: float
    dcr: float
    c_out: float
    esr: float
    esr_in: float
    r_wire: float
    l_wire: float
    c_vddc: float = 1.0e-6
    esr_vddc: float = 10e-3
    c_in: float = 4.7e-6
    esl_in: float = 1e-9
    esl: float = 1e-9
    c_wind: float = 3e-12
    c_pad: float = 0.5e-12
    wires_per_net: int = 2
    r_feed: float = 50e-3
    r_bot: float = 600e3
    vref: float = 0.6

    def values(self) -> dict[str, float]:
        return {
            "l_ind_h": self.l_ind, "dcr_ohm": self.dcr, "c_out_f": self.c_out, "esr_ohm": self.esr,
            "esr_in_ohm": self.esr_in, "r_wire_ohm": self.r_wire, "l_wire_h": self.l_wire,
            "c_vddc_f": self.c_vddc, "esr_vddc_ohm": self.esr_vddc,
        }

    def lc_resonance_hz(self) -> float:
        return 1.0 / (TWO_PI * math.sqrt(self.l_ind * self.c_out))


TYPICAL = dict(l_ind=2.2e-6, dcr=0.1, c_out=8e-6, esr=3e-3, esr_in=3e-3, r_wire=0.1, l_wire=2e-9)


def fixtures() -> list[Fixture]:
    """The 145 fixtures of spec 0.1-0.3 for one operating point: the 32
    external-part endpoint combinations (L, C_eff, DCR, ESR, input ESR at
    their min/max) crossed with the four package endpoints (128), the
    all-typical fixture (1) and the 16 VDDC-endpoint x package cases with
    typical external parts."""
    out: list[Fixture] = []
    l_vals = (("Llo", 1.76e-6), ("Lhi", 2.64e-6))
    c_vals = (("Clo", 5e-6), ("Chi", 12e-6))
    d_vals = (("Dlo", 0.0), ("Dhi", 0.18))
    e_vals = (("Elo", 0.0), ("Ehi", 10e-3))
    ei_vals = (("Ilo", 0.0), ("Ihi", 10e-3))
    # package endpoints: R and L swept independently (spec 0.3 "Package selection")
    p_vals = (("Pr075l15", 0.075, 1.5e-9), ("Pr075l25", 0.075, 2.5e-9),
              ("Pr125l15", 0.125, 1.5e-9), ("Pr125l25", 0.125, 2.5e-9))
    for (ln, lv), (cn, cv), (dn, dv), (en, ev), (ein, eiv) in [
        (l, c, d, e, ei) for l in l_vals for c in c_vals for d in d_vals for e in e_vals for ei in ei_vals
    ]:
        for pn, pr, pl in p_vals:
            name = f"{ln}_{cn}_{dn}_{en}_{ein}_{pn}"
            out.append(Fixture(name, "ext", lv, dv, cv, ev, eiv, pr, pl))
    out.append(Fixture("typical", "typical", **TYPICAL))
    cv_vals = (("Cvlo", 0.5e-6), ("Cvhi", 1.1e-6))
    ev_vals = (("Evlo", 0.0), ("Evhi", 20e-3))
    for (cvn, cvv), (evn, evv) in [(a, b) for a in cv_vals for b in ev_vals]:
        for pn, pr, pl in p_vals:
            out.append(Fixture(f"vddc_{cvn}_{evn}_{pn}", "vddc", **{**TYPICAL, "r_wire": pr, "l_wire": pl,
                                                                  "c_vddc": cvv, "esr_vddc": evv}))
    assert len(out) == 145, len(out)
    return out


@dataclass(frozen=True)
class OperatingPoint:
    vout: float
    vin: float
    iload: float

    @property
    def r_top(self) -> float:
        return RTOP_BY_VOUT[self.vout]

    @property
    def name(self) -> str:
        return f"vout{self.vout:g}_vin{self.vin:g}_i{self.iload * 1e3:g}mA"


def operating_points() -> list[OperatingPoint]:
    return [OperatingPoint(vout, vin, il) for vout in VOUTS for vin in VINS for il in ILOADS]


#: the ideal error amplifier of the bench: a nullor (infinite gain, no pole)
IDEAL_AMP = Amplifier(ideal=True)
#: the deck's stand-in for it: a flat 10^6 VCVS (ngspice has no nullor)
DECK_AMP = Amplifier(a0=1.0e6, fp_hz=None, ideal=False)


@dataclass
class Linearization:
    km: float          # d(vsw)/d(vc) = vin_d / vramp
    duty: float        # d(vsw)/d(vin_d) = i_in / i_sw = vc / vramp
    gi: float          # d(i_in)/d(vc) = i_sw_dc / vramp
    i_sw_dc: float
    vin_d_dc: float
    vc_dc: float
    vsw_dc: float
    ff: bool = False   # small-signal with an ideal VIN-proportional ramp


@dataclass
class OperatingPointResult:
    vsource: float
    nodes: dict[str, float]
    branches: dict[str, float]
    pin_voltage: float
    lin: Linearization
    iterations: int
    residual: float

    def as_dict(self) -> dict:
        return {
            "vsource_v": self.vsource, "vin_pin_v": self.pin_voltage,
            "duty": self.lin.duty, "vc_v": self.lin.vc_dc, "vin_d_v": self.lin.vin_d_dc,
            "vsw_d_v": self.lin.vsw_dc, "i_sw_dc_a": self.lin.i_sw_dc,
            "vout_v": self.nodes["out"], "vfb_v": self.nodes["fbd"],
            "iterations": self.iterations, "residual_v": self.residual,
            "nodes_v": self.nodes, "branches_a": self.branches,
        }


# ---------------------------------------------------------------------------
# Modified nodal analysis with polynomial entries (degree <= 1 in s)
# ---------------------------------------------------------------------------

class _Net:
    def __init__(self, nodes: tuple[str, ...]) -> None:
        self.node_index = {name: i for i, name in enumerate(nodes)}
        self.branch_index: dict[str, int] = {}
        self.entries: dict[tuple[int, int], list] = {}
        self.rhs: dict[int, list] = {}
        self._n = len(nodes)

    def node(self, name: str) -> int:
        return -1 if name == "0" else self.node_index[name]

    def branch(self, name: str) -> int:
        if name not in self.branch_index:
            self.branch_index[name] = self._n
            self._n += 1
        return self.branch_index[name]

    @property
    def size(self) -> int:
        return self._n

    def _add(self, row: int, col: int, c0, c1=0.0) -> None:
        if row < 0 or col < 0:
            return
        e = self.entries.get((row, col))
        if e is None:
            self.entries[(row, col)] = [c0, c1]
        else:
            e[0] += c0
            e[1] += c1

    def add_rhs(self, row: int, c0, c1=0.0) -> None:
        if row < 0:
            return
        e = self.rhs.get(row)
        if e is None:
            self.rhs[row] = [c0, c1]
        else:
            e[0] += c0
            e[1] += c1

    def admittance(self, a: str, b: str, y0, y1=0.0) -> None:
        ia, ib = self.node(a), self.node(b)
        self._add(ia, ia, y0, y1)
        self._add(ib, ib, y0, y1)
        self._add(ia, ib, -y0, -y1)
        self._add(ib, ia, -y0, -y1)

    def resistor(self, a: str, b: str, r: float) -> None:
        self.admittance(a, b, 1.0 / r)

    def capacitor(self, a: str, b: str, c: float) -> None:
        self.admittance(a, b, 0.0, c)

    def impedance_branch(self, name: str, a: str, b: str, r: float, l: float) -> None:
        """Series R + sL carrying branch current i (unknown) from a to b."""
        ia, ib, k = self.node(a), self.node(b), self.branch(name)
        self._add(ia, k, 1.0)
        self._add(ib, k, -1.0)
        self._add(k, ia, 1.0)
        self._add(k, ib, -1.0)
        self._add(k, k, -r, -l)

    def voltage_source(self, name: str, a: str, b: str, value=0.0, control: list | None = None) -> None:
        """v(a) - v(b) - sum_j g_j v(c_j) = value, branch current a -> b."""
        ia, ib, k = self.node(a), self.node(b), self.branch(name)
        self._add(ia, k, 1.0)
        self._add(ib, k, -1.0)
        self._add(k, ia, 1.0)
        self._add(k, ib, -1.0)
        for node, gain in control or []:
            self._add(k, self.node(node), -gain)
        self.add_rhs(k, value)

    def current_source(self, a: str, b: str, value: float) -> None:
        """Current ``value`` flowing from a to b inside the source."""
        self.add_rhs(self.node(a), -value)
        self.add_rhs(self.node(b), value)

    def vccs(self, a: str, b: str, c: str, d: str, g: float) -> None:
        """Current g * (v(c) - v(d)) from a to b."""
        ia, ib, ic, id_ = self.node(a), self.node(b), self.node(c), self.node(d)
        self._add(ia, ic, g)
        self._add(ia, id_, -g)
        self._add(ib, ic, -g)
        self._add(ib, id_, g)

    def cccs(self, a: str, b: str, branch: str, k: float) -> None:
        """Current k * i(branch) from a to b."""
        ia, ib, col = self.node(a), self.node(b), self.branch_index[branch]
        self._add(ia, col, k)
        self._add(ib, col, -k)

    def assemble(self, s) -> tuple[list, list]:
        """Matrix and right-hand side at ``s``: float complex for a complex
        ``s``, exact decimal complex pairs ``(re, im)`` for a pair ``s``."""
        n = self.size
        exact = not isinstance(s, complex)
        zero = (Decimal(0), Decimal(0)) if exact else 0j
        m = [[zero] * n for _ in range(n)]
        for (i, j), (c0, c1) in self.entries.items():
            if exact:
                if c1:
                    m[i][j] = (Decimal(repr(c0)) + Decimal(repr(c1)) * s[0], Decimal(repr(c1)) * s[1])
                else:
                    m[i][j] = (Decimal(repr(c0)), Decimal(0))
            else:
                m[i][j] = c0 + c1 * s
        b = [zero] * n
        for i, (c0, c1) in self.rhs.items():
            if exact:
                if c1:
                    b[i] = (Decimal(repr(c0)) + Decimal(repr(c1)) * s[0], Decimal(repr(c1)) * s[1])
                else:
                    b[i] = (Decimal(repr(c0)), Decimal(0))
            else:
                b[i] = c0 + c1 * s
        return m, b


def _dadd(p, q):
    return (p[0] + q[0], p[1] + q[1])


def _dsub(p, q):
    return (p[0] - q[0], p[1] - q[1])


def _dmul(p, q):
    return (p[0] * q[0] - p[1] * q[1], p[0] * q[1] + p[1] * q[0])


def _ddiv(p, q):
    d = q[0] * q[0] + q[1] * q[1]
    return ((p[0] * q[0] + p[1] * q[1]) / d, (p[1] * q[0] - p[0] * q[1]) / d)


def circle_nodes(m: int, radius: float) -> list:
    """s_k = radius * exp(2 pi i k / m), k = 0..m-1, as exact decimal pairs.

    ``m`` is a power of two, so the step 2 pi/m is reached from i = exp(i pi/2)
    by repeated exact half-angle square roots: the nodes are the roots of
    unity the DFT interpolation assumes to working precision. A float exp()
    node carries a 1e-16 position error, and a degree-18 polynomial on this
    circle turns that into 1e-14 data error.
    """
    if m & (m - 1):
        raise ValueError("circle_nodes: m must be a power of two")
    getcontext().prec = PREC + 10
    z = (Decimal(0), Decimal(1))
    for _ in range(int(math.log2(m // 4))):
        a, b = z
        mod = (a * a + b * b).sqrt()
        u = ((mod + a) / 2).sqrt()
        v = ((mod - a) / 2).sqrt()
        if b < 0:
            v = -v
        z = (u, v)
    r = Decimal(repr(radius))
    nodes = [(r, Decimal(0))]
    for _ in range(1, m):
        nodes.append(_dmul(nodes[-1], z))
    getcontext().prec = PREC
    return nodes


def _equilibrate(m: list[list[complex]]) -> tuple[list[float], list[float]]:
    """Row and column scale factors (1 / max magnitude) that bring every row
    and column of ``m`` to unit infinity norm."""
    n = len(m)
    rs = [1.0 / max(abs(z) for z in row) for row in m]
    cs = [1.0 / max(abs(rs[i] * m[i][j]) for i in range(n)) for j in range(n)]
    return rs, cs


def lu_solve(m: list[list[complex]], b: list[complex], *, exact: bool = False):
    """Solve m x = b (dense, partial pivoting, row/column equilibration) and
    return ``(x, det(m))`` or ``(None, 0)`` for a singular matrix.

    ``exact`` runs the elimination in PREC-digit decimal arithmetic (pivots
    chosen on float magnitudes) and returns floats; otherwise plain complex
    floats. Equilibration matters: the bench mixes 600 kohm divider
    resistors with milliohm ESRs, and the raw matrix is ill conditioned.
    """
    n = len(m)
    rs, cs = _equilibrate([[complex(float(z[0]), float(z[1])) for z in row] for row in m] if exact else m)
    if not exact:
        a = [[rs[i] * cs[j] * z for j, z in enumerate(row)] for i, row in enumerate(m)]
        bb = [rs[i] * b[i] for i in range(n)]
        det = 1.0 + 0j
        for k in range(n):
            p = max(range(k, n), key=lambda i: abs(a[i][k]))
            if a[p][k] == 0:
                return None, 0j
            if p != k:
                a[p], a[k] = a[k], a[p]
                bb[p], bb[k] = bb[k], bb[p]
                det = -det
            piv = a[k][k]
            det *= piv
            for i in range(k + 1, n):
                f = a[i][k] / piv
                if f == 0:
                    continue
                a[i][k] = 0j
                row_i, row_k = a[i], a[k]
                for j in range(k + 1, n):
                    row_i[j] -= f * row_k[j]
                bb[i] -= f * bb[k]
        x = [0j] * n
        for i in range(n - 1, -1, -1):
            acc = bb[i]
            row_i = a[i]
            for j in range(i + 1, n):
                if row_i[j] != 0:
                    acc -= row_i[j] * x[j]
            x[i] = acc / row_i[i]
        det /= math.prod(rs) * math.prod(cs)
        return [cs[j] * x[j] for j in range(n)], det
    getcontext().prec = PREC
    sc = [[Decimal(repr(rs[i])) * Decimal(repr(cs[j])) for j in range(n)] for i in range(n)]
    a = [[(sc[i][j] * z[0], sc[i][j] * z[1]) for j, z in enumerate(row)] for i, row in enumerate(m)]
    bb = [(Decimal(repr(rs[i])) * b[i][0], Decimal(repr(rs[i])) * b[i][1]) for i in range(n)]
    zero = (Decimal(0), Decimal(0))
    pat = [{j for j, z in enumerate(row) if z != zero} for row in m]

    def cmul(p, q):
        return (p[0] * q[0] - p[1] * q[1], p[0] * q[1] + p[1] * q[0])

    def csub(p, q):
        return (p[0] - q[0], p[1] - q[1])

    def cdiv(p, q):
        d = q[0] * q[0] + q[1] * q[1]
        return ((p[0] * q[0] + p[1] * q[1]) / d, (p[1] * q[0] - p[0] * q[1]) / d)

    det = (Decimal(1), Decimal(0))
    for k in range(n):
        # pivot on the current (exact) magnitudes: exact cancellation can
        # zero an entry the float pattern still calls nonzero
        p = max(range(k, n), key=lambda i: a[i][k][0] * a[i][k][0] + a[i][k][1] * a[i][k][1])
        if a[p][k] == zero:
            return None, 0j
        if p != k:
            a[p], a[k] = a[k], a[p]
            bb[p], bb[k] = bb[k], bb[p]
            pat[p], pat[k] = pat[k], pat[p]
            det = (-det[0], -det[1])
        piv = a[k][k]
        det = cmul(det, piv)
        for i in range(k + 1, n):
            if k not in pat[i]:
                continue
            f = cdiv(a[i][k], piv)
            if f == zero:
                continue
            for j in pat[k]:
                if j > k:
                    a[i][j] = csub(a[i][j], cmul(f, a[k][j]))
            pat[i] |= pat[k]
            bb[i] = csub(bb[i], cmul(f, bb[k]))
    x = [zero] * n
    for i in range(n - 1, -1, -1):
        acc = bb[i]
        for j in pat[i]:
            if j > i:
                acc = csub(acc, cmul(a[i][j], x[j]))
        x[i] = cdiv(acc, a[i][i])
    for d_ in rs:
        det = cmul(det, (Decimal(1) / Decimal(repr(d_)), Decimal(0)))
    for d_ in cs:
        det = cmul(det, (Decimal(1) / Decimal(repr(d_)), Decimal(0)))
    # Decimal complex pairs throughout: the interpolation must not lose the
    # digits a double rounding would throw away.
    return [(Decimal(repr(cs[j])) * x[j][0], Decimal(repr(cs[j])) * x[j][1]) for j in range(n)], det


# ---------------------------------------------------------------------------
# The averaged bench
# ---------------------------------------------------------------------------

#: frequencies at which the extracted L(s) is checked against direct solves
VERIFY_HZ = (1.0, 1e3, 4e4, 1.5e5, 1e6, 3e7, 1e9, 7e9, 1e11)


class AveragedBuck:
    NODES = ("vpin", "vin_d", "sw_d", "sw", "out", "m_cout", "m_cin", "gnd_d",
             "fbb", "fbd", "fbi", "x", "xd", "fbn", "z", "vref", "vc", "vcm")
    #: independent energy-storage elements of the circuit (degree of det)
    #: (22 to 23 with the sectioned amplifier and the feedforward lag; the 32
    #: interpolation points still exceed it)
    STATES = 18

    def __init__(self, fixture: Fixture, op: OperatingPoint, comp: Compensator, amp: Amplifier = IDEAL_AMP,
                 cut: str = "junction") -> None:
        """``cut``: "junction" (default, spec 0.4) breaks the loop at the error
        summing junction, between the FB pad and the compensator's input
        network, with a copy of that network's load on the loop-output side
        (so 1 + L = 0 carries the copied network's extra state); "vc" breaks it
        at the modulator input, a diagnostic cross-check only."""
        if cut not in ("vc", "junction"):
            raise ValueError("cut must be 'vc' or 'junction'")
        self.cut = cut
        self.fx = fixture
        self.op = op
        self.comp = comp
        self.amp = amp
        self.lin: Linearization | None = None
        self.dc: OperatingPointResult | None = None

    def _build(self, *, closed: bool, lin: Linearization, vsource: float, inj_ac: float, vref: float = 0.0,
               iload: float = 0.0) -> _Net:
        """Assemble the circuit. For the AC (perturbation) analysis every
        independent source is zero except the injection: ``vsource``, ``iload``
        and ``vref`` default to 0 and only the DC solve passes real values."""
        fx, cp = self.fx, self.comp
        broken = not closed
        drop = []
        if not broken:
            drop = ["fbi", "xd", "vcm"]
        elif self.cut == "vc":
            drop = ["fbi", "xd"]
        else:
            drop = ["vcm"]
        nodes = tuple(k for k in self.NODES if k not in drop)
        n = _Net(nodes)
        rb = fx.r_wire / fx.wires_per_net
        lb = fx.l_wire / fx.wires_per_net
        n.resistor("vpin", "0", fx.r_feed)
        n.current_source("0", "vpin", vsource / fx.r_feed)
        n.capacitor("vpin", "m_cin", fx.c_in)
        n.impedance_branch("L_esl_in", "m_cin", "0", fx.esr_in, fx.esl_in)
        n.impedance_branch("L_vin", "vpin", "vin_d", rb, lb)
        n.capacitor("vin_d", "0", fx.c_pad)
        n.impedance_branch("L_sw", "sw_d", "sw", rb, lb)
        n.capacitor("sw_d", "0", fx.c_pad)
        n.capacitor("sw", "out", fx.c_wind)
        n.impedance_branch("L_ind", "sw", "out", fx.dcr, fx.l_ind)
        n.capacitor("out", "m_cout", fx.c_out)
        n.impedance_branch("L_esl_out", "m_cout", "0", fx.esr, fx.esl)
        n.impedance_branch("L_gnd", "gnd_d", "0", rb, lb)
        n.capacitor("gnd_d", "0", fx.c_pad)
        n.current_source("out", "0", iload)
        n.resistor("out", "fbb", self.op.r_top)
        n.resistor("fbb", "0", fx.r_bot)
        n.impedance_branch("L_fb", "fbb", "fbd", fx.r_wire, fx.l_wire)
        n.capacitor("fbd", "0", fx.c_pad)
        # compensator input network R1 || (R3 + 1/sC3). Closed loop: from the
        # FB pad (fbd) to the inverting input. Broken loop (spec 0.4 cut at
        # the error summing junction): the compensator is fed from the
        # injected node fbi and the loop-output node fbd keeps a copy of the
        # input network's load to vref, so both sides see the closed-loop
        # loading.
        fbi_node = "fbi" if (not closed and self.cut == "junction") else "fbd"
        n.resistor(fbi_node, "fbn", cp.r1)
        n.resistor(fbi_node, "x", cp.r3)
        n.capacitor("x", "fbn", cp.c3)
        if not closed and self.cut == "junction":
            n.resistor("fbd", "vref", cp.r1)
            n.resistor("fbd", "xd", cp.r3)
            n.capacitor("xd", "vref", cp.c3)
        n.resistor("fbn", "z", cp.rz)
        n.capacitor("z", "vc", cp.c1)
        n.capacitor("fbn", "vc", cp.c2)
        if cp.c_fbn:
            n.capacitor("fbn", "gnd_d", cp.c_fbn)
        n.voltage_source("Vref", "vref", "gnd_d", vref)
        ctrl = "vcm" if (not closed and self.cut == "vc") else "vc"   # modulator control input
        # v(sw) = duty * vin. With a VIN-proportional ramp the duty also
        # follows -duty * v(ff) / vin, v(ff) the lagged die VIN, so below the
        # sense corner the supply term cancels and the input current is that of
        # a constant-power load.
        supply = lin.duty
        n.voltage_source("Bsw", "sw_d", "gnd_d", 0.0,
                         control=[(ctrl, lin.km), ("gnd_d", -lin.km), ("vin_d", supply), ("gnd_d", -supply)])
        if lin.ff:
            # (1 + s/wff) xff = v(vin_d) - v(gnd_d)
            k = n.branch("Xff")
            n._add(k, k, 1.0, 1.0 / (TWO_PI * cp.ff_hz))
            n._add(k, n.node("vin_d"), -1.0)
            n._add(k, n.node("gnd_d"), 1.0)
            n._add(n.branch("Bsw"), k, lin.duty)
            n.cccs("vin_d", "gnd_d", "Xff", -lin.duty * lin.i_sw_dc / lin.vin_d_dc)
        n.cccs("vin_d", "gnd_d", "L_sw", lin.duty)
        n.vccs("vin_d", "gnd_d", ctrl, "gnd_d", lin.gi)
        # error amplifier: present in both the closed and the broken circuit
        # (the cut is at its input, so the compensator = amplifier + Zf stays
        # one block of the loop)
        if self.amp.sections and not self.amp.ideal:
            # (1 + s/wk) xk = gk (v(vref) - v(fbn)); v(vc) - v(gnd_d) = sum xk
            ia, ib = n.node("vc"), n.node("gnd_d")
            out = n.branch("Eop")
            n._add(ia, out, 1.0)
            n._add(ib, out, -1.0)
            n._add(out, ia, 1.0)
            n._add(out, ib, -1.0)
            for i, (g, fp) in enumerate(self.amp.sections):
                k = n.branch("Eop%d" % i)
                n._add(k, k, 1.0, 1.0 / (TWO_PI * fp))
                n._add(k, n.node("vref"), -g)
                n._add(k, n.node("fbn"), g)
                n._add(out, k, -1.0)
        elif self.amp.ideal:
            # nullor: v(fbn) = v(vref), output branch current unknown
            ia, ib = n.node("vc"), n.node("gnd_d")
            k = n.branch("Eop")
            n._add(ia, k, 1.0)
            n._add(ib, k, -1.0)
            n._add(k, n.node("fbn"), 1.0)
            n._add(k, n.node("vref"), -1.0)
        elif self.amp.fp_hz is None:
            a0 = self.amp.a0
            n.voltage_source("Eop", "vc", "gnd_d", 0.0, control=[("vref", a0), ("fbn", -a0)])
        else:
            # (1 + s/wp)(v(vc) - v(gnd_d)) - a0 (v(vref) - v(fbn)) = 0
            ia, ib = n.node("vc"), n.node("gnd_d")
            k = n.branch("Eop")
            inv_wp = 1.0 / (TWO_PI * self.amp.fp_hz)
            n._add(ia, k, 1.0)
            n._add(ib, k, -1.0)
            n._add(k, ia, 1.0, inv_wp)
            n._add(k, ib, -1.0, -inv_wp)
            n._add(k, n.node("vref"), -self.amp.a0)
            n._add(k, n.node("fbn"), self.amp.a0)
        if not closed:
            if self.cut == "vc":
                n.voltage_source("Vinj", "vcm", "gnd_d", inj_ac)
            else:
                n.voltage_source("Vinj", "fbi", "gnd_d", inj_ac)
        return n

    def _solve_given_duty(self, duty: float, vsource: float) -> tuple[dict[str, float], dict[str, float]]:
        """Linear closed-loop DC circuit with the averaged switch driven by a
        fixed duty (v(sw_d) - v(gnd_d) = duty (v(vin_d) - v(gnd_d)),
        i(vin_d) = duty i(sw_d)) and the error amplifier in place."""
        lin = Linearization(km=0.0, duty=duty, gi=0.0, i_sw_dc=0.0, vin_d_dc=0.0, vc_dc=0.0, vsw_dc=0.0)
        saved = self.amp
        self.amp = replace(saved, ideal=False)     # the deck's finite-gain operating point
        try:
            net = self._build(closed=True, lin=lin, vsource=vsource, inj_ac=0.0, vref=self.fx.vref,
                              iload=self.op.iload)
        finally:
            self.amp = saved
        m, b = net.assemble(0j)
        x, _ = lu_solve(m, b)
        if x is None:
            raise ValueError("singular DC system")
        v = {name: x[i].real for name, i in net.node_index.items()}
        br = {name: x[i].real for name, i in net.branch_index.items()}
        return v, br

    def operating_point(self) -> OperatingPointResult:
        """Closed-loop DC operating point (the duty the amplifier settles on
        is found by a secant iteration on the amplifier output; the feed
        source is then set so that the settled board-side VIN pin equals the
        specified VIN, spec 0.2)."""
        if self.dc is not None:
            return self.dc
        fx, cp, op = self.fx, self.comp, self.op

        def ramp(v: dict) -> float:
            return cp.vramp if cp.kff is None else cp.kff * (v["vin_d"] - v["gnd_d"])

        def settle(vs: float, d0: float, d1: float) -> tuple[dict, dict, float, int]:
            # g(d) = v(vc) - v(gnd_d) - d * vramp
            def g(d: float) -> tuple[float, dict, dict]:
                v, br = self._solve_given_duty(d, vs)
                return v["vc"] - v["gnd_d"] - d * ramp(v), v, br
            g0, v0, b0 = g(d0)
            g1, v1, b1 = g(d1)
            it = 2
            for it in range(2, 60):
                if g1 == g0:
                    break
                d2 = d1 - g1 * (d1 - d0) / (g1 - g0)
                d0, g0, v0, b0 = d1, g1, v1, b1
                d1 = d2
                g1, v1, b1 = g(d1)
                if abs(g1) < 1e-15 * ramp(v1) or abs(d1 - d0) < 1e-16:
                    break
            return v1, b1, d1, it

        vs = op.vin
        d_a, d_b = op.vout / op.vin, op.vout / op.vin * (1.0 + 1e-4)
        v = br = None
        duty = d_a
        it = 0
        for _ in range(12):
            v, br, duty, it = settle(vs, d_a, d_b)
            err = op.vin - v["vpin"]
            if abs(err) < 1e-10:
                break
            vs += err
            d_a, d_b = duty, duty * (1.0 + 1e-4)
        vg = v["gnd_d"]
        vr = ramp(v)
        lin = Linearization(km=(v["vin_d"] - vg) / vr, duty=duty, gi=br["L_sw"] / vr, i_sw_dc=br["L_sw"],
                            vin_d_dc=v["vin_d"] - vg, vc_dc=v["vc"] - vg, vsw_dc=v["sw_d"] - vg,
                            ff=cp.kff is not None)
        if not (0.0 < duty < 1.0):
            raise ValueError(f"duty {duty} outside (0, 1): the averaged CCM model is invalid here")
        residual = abs(v["sw_d"] - vg - duty * (v["vin_d"] - vg))
        self.lin = lin
        self.dc = OperatingPointResult(vs, v, br, v["vpin"], lin, it, residual)
        return self.dc

    def _evaluate(self, net: _Net, s, *, exact: bool):
        """(det, returned v(fbd) - v(gnd_d), injected v(fbi) - v(gnd_d)) at
        ``s``: float complex on the float path, decimal pairs on the exact
        path."""
        if exact and isinstance(s, complex):
            s = (Decimal(repr(s.real)), Decimal(repr(s.imag)))
        m, b = net.assemble(s)
        x, det = lu_solve(m, b, exact=exact)
        if x is None:
            raise ValueError("singular matrix at s=%r" % (s,))
        sub = _dsub if exact else (lambda p, q: p - q)
        gnd = x[net.node_index["gnd_d"]]
        if "vcm" in net.node_index:        # "vc" cut: returned v(vc), injected v(vcm)
            ret, inj = x[net.node_index["vc"]], x[net.node_index["vcm"]]
        elif "fbi" in net.node_index:      # "junction" cut: returned v(fbd), injected v(fbi)
            ret, inj = x[net.node_index["fbd"]], x[net.node_index["fbi"]]
        else:                              # closed circuit: no injection
            ret, inj = gnd, ((Decimal(1), Decimal(0)) if exact else 1.0 + 0j)
        return det, sub(ret, gnd), sub(inj, gnd)

    def _interp(self, values: list, nodes: list, tol: float) -> list[float]:
        """Coefficients (lowest degree first) of the polynomial through
        ``values`` at the circle ``nodes`` (DFT formula). The exact path sums
        in decimal arithmetic. Trailing scaled coefficients below NOISE_FLOOR of
        the largest are dropped; the residual imaginary part is checked on
        the scaled coefficients."""
        m = len(values)
        exact = not isinstance(values[0], complex)
        getcontext().prec = PREC
        radius = abs(nodes[0]) if not exact else nodes[0][0]
        w = nodes[1]
        if exact:
            w = (w[0] / radius, w[1] / radius)
        scaled = []
        conj = (w[0], -w[1]) if exact else w.conjugate()

        def _dpow(p, e):
            r = (Decimal(1), Decimal(0))
            while e:
                if e & 1:
                    r = _dmul(r, p)
                p = _dmul(p, p)
                e >>= 1
            return r

        for j in range(m):
            if exact:
                acc = (Decimal(0), Decimal(0))
                wk = (Decimal(1), Decimal(0))
                step = _dpow(conj, j)
                for k in range(m):
                    acc = _dadd(acc, _dmul(values[k], wk))
                    wk = _dmul(wk, step)
                acc = (acc[0] / m, acc[1] / m)
            else:
                acc = sum(values[k] * cmath.exp(-2j * math.pi * j * k / m) for k in range(m)) / m
            scaled.append(acc)
        mag = [(abs(c[0]) + abs(c[1])) if exact else abs(c) for c in scaled]
        scale = max(mag, default=0.0)
        while len(scaled) > 1 and float(mag[-1]) <= NOISE_FLOOR * float(scale):
            scaled.pop()
            mag.pop()
        imag = max(((abs(c[1]) if exact else abs(c.imag)) for c in scaled), default=0.0)
        if float(scale) and float(imag) > tol * float(scale):
            raise ValueError("interpolation gave non-real coefficients (relative %g): degree bound too small"
                             % (float(imag) / float(scale)))
        if exact:
            return [float(c[0] / radius**j) for j, c in enumerate(scaled)]
        return [float((c / radius**j).real) for j, c in enumerate(scaled)]

    def _evaluate_closed(self, s, *, exact: bool = False):
        """det of the reclosed circuit (error amplifier in place) at ``s``."""
        self.operating_point()
        net_c = self._build(closed=True, lin=self.lin, vsource=0.0, inj_ac=0.0)
        return self._evaluate(net_c, s, exact=exact)[0]

    def rational(self, *, exact: bool = True, points: int | None = None) -> "RationalModel":
        """L(s) = -returned/injected = N(s)/D(s) and the reclosed polynomial.

        The determinants of the broken and reclosed circuits, and the returned
        perturbation, are evaluated at ``points`` (= 32, a power of two above
        the 18 energy-storage elements) exact points of the circle
        |s| = 2 pi 5 MHz and interpolated. ``verify`` is the worst relative
        disagreement between N/D and a direct solve over ``VERIFY_HZ``.
        """
        self.operating_point()
        net_b = self._build(closed=False, lin=self.lin, vsource=0.0, inj_ac=1.0)
        net_c = self._build(closed=True, lin=self.lin, vsource=0.0, inj_ac=0.0)
        m = points or 32
        radius = TWO_PI * 5e6
        if exact:
            nodes = circle_nodes(m, radius)
            num, den, closed = [], [], []
            for s in nodes:
                det, ret, inj = self._evaluate(net_b, s, exact=True)
                num.append(_dmul(_ddiv((-ret[0], -ret[1]), inj), det))    # L = -returned/injected
                den.append(det)
                closed.append(self._evaluate(net_c, s, exact=True)[0])
            tol = 1e-12
        else:
            nodes = [radius * cmath.exp(2j * math.pi * k / m) for k in range(m)]
            num, den, closed = [], [], []
            for s in nodes:
                det, ret, inj = self._evaluate(net_b, s, exact=False)
                num.append(-ret / inj * det)
                den.append(det)
                closed.append(self._evaluate(net_c, s, exact=False)[0])
            tol = 1e-6
        n_poly = self._interp(num, nodes, tol)
        d_poly = self._interp(den, nodes, tol)
        # internal poles come from the reclosed circuit's own determinant, not
        # from D + N, so states that cancel in the return ratio are retained
        c_poly = self._interp(closed, nodes, tol)
        model = RationalModel(n_poly, d_poly, c_poly, self.amp, points=m, radius=radius)
        model.verify = max(abs(model.value(2j * math.pi * f) - d) / max(abs(d), 1e-30)
                           for f, d in ((f, self.direct_loop(TWO_PI * f)) for f in VERIFY_HZ))
        return model

    def direct_loop(self, omega: float) -> complex:
        """L(j omega) from a high-precision solve of the broken circuit."""
        self.operating_point()
        net = self._build(closed=False, lin=self.lin, vsource=0.0, inj_ac=1.0)
        _, ret, inj = self._evaluate(net, (Decimal(0), Decimal(repr(omega))), exact=True)
        re, im = _ddiv(ret, inj)
        return complex(-float(re), -float(im))

    def analyze(self, model: "RationalModel | None" = None) -> "LoopAnalysis":
        """Contacts of the extracted model, each one checked against (and its
        margin re-evaluated by) a direct solve of the circuit. Coverage is
        complete only if the model and every finite contact are supported."""
        model = model or self.rational()
        an = model.analyze()
        if not model.verify <= MODEL_REL_TOL:
            an.unresolved.append("model disagrees with direct solves (relative %g)" % model.verify)
        for contacts in (an.unity, an.negative_real):
            for c in list(contacts):
                if not (0.0 < c.omega < math.inf):
                    continue
                lv = self.direct_loop(c.omega)
                if not _supported(c.kind, lv):
                    lv = self._refine_contact(c, lv)
                if c.kind == "unity":
                    c.pm_deg = _pm_deg(lv)
                else:
                    c.gm_db = -20.0 * math.log10(abs(lv)) if abs(lv) > 0 else math.inf
                c.magnitude = abs(lv)
                if not _supported(c.kind, lv):
                    contacts.remove(c)
                    an.unresolved.append("unsupported %s contact at %g Hz" % (c.kind, c.hz))
        return an

    def _refine_contact(self, c: "Contact", lv: complex) -> complex:
        """Secant iteration on direct solves, for a high-Q contact whose root
        from the double-precision polynomials is slightly off. The contact
        moves only if the refined point is supported and within
        REFINE_REL_SPAN of the extracted one; otherwise it is left alone."""
        def residual(value: complex) -> float:
            return abs(value) - 1.0 if c.kind == "unity" else value.imag / abs(value)

        w0, f0 = c.omega, residual(lv)
        w1 = c.omega * (1.0 + 1e-8)
        for _ in range(8):
            v1 = self.direct_loop(w1)
            f1 = residual(v1)
            if abs(w1 / c.omega - 1.0) > REFINE_REL_SPAN:
                break
            if _supported(c.kind, v1):
                c.omega, c.hz = w1, w1 / TWO_PI
                return v1
            if f1 == f0:
                break
            w0, f0, w1 = w1, f1, w1 - f1 * (w1 - w0) / (f1 - f0)
        return lv

    def evaluate_loop(self, s: complex) -> complex:
        """L(s) evaluated directly from the Bode circuit (no interpolation)."""
        self.operating_point()
        net = self._build(closed=False, lin=self.lin, vsource=0.0, inj_ac=1.0)
        _, ret, inj = self._evaluate(net, s, exact=False)
        return -ret / inj


# ---------------------------------------------------------------------------
# Spec 0.4 contact analysis on L = N/D
# ---------------------------------------------------------------------------

def _even_odd(p: list) -> tuple[list, list]:
    """N(s) = Ne(s^2) + s No(s^2) -> (Ne, No) evaluated at x = -s^2, i.e.
    N(jw) = Ne_x(w^2) + j w No_x(w^2) with x = w^2."""
    # integer signs: a float sign factor would turn exact Fraction coefficients
    # into floats, whose products underflow at high degree
    ne = [(-1) ** (k // 2) * p[k] for k in range(0, len(p), 2)]
    no = [(-1) ** (k // 2) * p[k] for k in range(1, len(p), 2)]
    return ne, no


@dataclass
class Contact:
    kind: str                 # "unity" | "negative-real" | "positive-real"
    omega: float              # rad/s (0 for the DC limit, inf for the infinite limit)
    hz: float
    direction: str            # "upward" | "downward" | "tangent" | "dc" | "inf" | ""
    pm_deg: float | None
    gm_db: float | None
    magnitude: float
    uncertainty_hz: float

    def as_dict(self) -> dict:
        return {
            "kind": self.kind, "hz": self.hz, "direction": self.direction,
            "pm_deg": self.pm_deg, "gm_db": self.gm_db, "abs_L": self.magnitude,
            "hz_uncertainty": self.uncertainty_hz,
        }


@dataclass
class LoopAnalysis:
    unity: list[Contact]
    negative_real: list[Contact]
    positive_real_count: int
    dc_limit: dict
    inf_limit: dict
    poles: list[dict]
    stable: str                      # "stable" | "unstable" | "marginal"
    max_pole_re: float
    min_pole_re_uncertainty: float
    deg_n: int
    deg_d: int
    degree_check: bool
    #: reasons the frequency search or a contact is incomplete (empty = complete)
    unresolved: list[str] = field(default_factory=list)

    def grade(self, *, fc_band: tuple[float, float], pm_min: float, gm_min: float) -> dict:
        """Spec 0.4 individual grades: True pass, False proven failure (even
        with an incomplete search), None ungraded."""
        complete = not self.unresolved

        def decide(values: list, ok, empty: bool):
            if any(not ok(v) for v in values):
                return False
            if not complete:
                return None
            return True if values else empty

        return {
            "crossover_band": decide([c.hz for c in self.unity],
                                     lambda f: fc_band[0] <= f <= fc_band[1], False),
            "phase_margin": decide([c.pm_deg for c in self.unity], lambda p: p >= pm_min, False),
            "gain_margin": decide([c.gm_db for c in self.negative_real], lambda g: g >= gm_min, True),
            "stable_poles": {"stable": True, "unstable": False, "marginal": False}.get(self.stable),
        }

    def summary(self) -> dict:
        unity_hz = [c.hz for c in self.unity]
        pms = [c.pm_deg for c in self.unity if c.pm_deg is not None]
        gms = [c.gm_db for c in self.negative_real if c.gm_db is not None]
        no_contact = math.inf if not self.unresolved else None
        return {
            "n_unity": len(self.unity), "n_negative_real": len(self.negative_real),
            "n_positive_real": self.positive_real_count,
            "fc_min_hz": min(unity_hz) if unity_hz else None,
            "fc_max_hz": max(unity_hz) if unity_hz else None,
            "pm_min_deg": min(pms) if pms else None,
            "gm_min_db": min(gms) if gms else no_contact,
            "stable": self.stable, "max_pole_re": self.max_pole_re,
        }


def _supported(kind: str, lv: complex) -> bool:
    """Whether a direct solve confirms a contact of this kind."""
    if kind == "unity":
        return abs(abs(lv) - 1.0) <= CONTACT_REL_TOL
    return lv.real < 0 and abs(lv.imag) <= CONTACT_REL_TOL * abs(lv)


def _pm_deg(l: complex) -> float:
    """Principal angle of -L in (-180, 180]."""
    return math.degrees(math.atan2(-l.imag, -l.real))


def analyze(n_poly: list, d_poly: list, closed_poly: list, amp: Amplifier, *, coeff_rel: float = 1e-14) -> LoopAnalysis:
    """Spec 0.4 contact list, limits and the reclosed pole test."""
    n = R.poly_trim([float(c) for c in n_poly])
    d = R.poly_trim([float(c) for c in d_poly])
    # exact arithmetic for the contact polynomials: |N|^2 - |D|^2 cancels
    ne_n, no_n = _even_odd(R.poly_to_fractions(n))
    ne_d, no_d = _even_odd(R.poly_to_fractions(d))
    # |N(jw)|^2 - |D(jw)|^2 as a polynomial in x = w^2
    p_u = R.poly_sub(R.poly_add(R.poly_mul(ne_n, ne_n), R.poly_mul([0, 1], R.poly_mul(no_n, no_n))),
                     R.poly_add(R.poly_mul(ne_d, ne_d), R.poly_mul([0, 1], R.poly_mul(no_d, no_d))))
    # Im(N conj(D)) / w
    q = R.poly_sub(R.poly_mul(no_n, ne_d), R.poly_mul(ne_n, no_d))
    re_nd = lambda x: R.poly_eval(ne_n, x) * R.poly_eval(ne_d, x) + x * R.poly_eval(no_n, x) * R.poly_eval(no_d, x)

    def l_at(omega: float) -> complex:
        s = 1j * omega
        return R.poly_eval(n, s) / R.poly_eval(d, s)

    unity, neg, pos = [], [], 0
    if len(p_u) > 1 or p_u[0] != 0:
        for root in R.isolate_real_roots(p_u):
            x = float(root.value)
            omega = math.sqrt(x)
            lv = l_at(omega)
            sign_lo = R.poly_eval(p_u, root.lo) if root.simple else 0.0
            direction = "tangent" if not root.simple else ("upward" if sign_lo < 0 else "downward")
            unc = R.root_uncertainty(p_u, root, coeff_rel) / (2.0 * omega) if omega > 0 else math.inf
            unity.append(Contact("unity", omega, omega / TWO_PI, direction, _pm_deg(lv), None, abs(lv), unc / TWO_PI))
    for root in R.isolate_real_roots(q) if (len(q) > 1 or q[0] != 0) else []:
        x = float(root.value)
        omega = math.sqrt(x)
        lv = l_at(omega)
        gm = -20.0 * math.log10(abs(lv)) if abs(lv) > 0 else math.inf
        unc = R.root_uncertainty(q, root, coeff_rel) / (2.0 * omega)
        if re_nd(root.value) < 0:
            neg.append(Contact("negative-real", omega, omega / TWO_PI, "", None, gm, abs(lv), unc / TWO_PI))
        else:
            pos += 1

    # DC limit
    dc = {"limit": None, "unity": False, "negative_real": False, "gm_db": None}
    if d[0] != 0.0:
        l0 = complex(n[0] / d[0])
        dc.update(limit=l0.real, unity=abs(l0) == 1.0, negative_real=l0.real < 0,
                  gm_db=-20.0 * math.log10(abs(l0)) if l0.real < 0 and abs(l0) > 0 else None)
        if l0.real < 0:
            neg.append(Contact("negative-real", 0.0, 0.0, "dc", None, dc["gm_db"], abs(l0), 0.0))
        if abs(l0) == 1.0:
            unity.append(Contact("unity", 0.0, 0.0, "dc", _pm_deg(l0), None, 1.0, 0.0))
    else:
        dc["limit"] = "pole"
    # infinite-frequency limit
    inf = {"limit": None, "unity": False, "negative_real": False, "gm_db": None}
    dn, dd = len(n) - 1, len(d) - 1
    if dn < dd:
        inf["limit"] = 0.0
    elif dn == dd:
        linf = n[-1] / d[-1]
        inf.update(limit=linf, unity=abs(linf) == 1.0, negative_real=linf < 0,
                   gm_db=-20.0 * math.log10(abs(linf)) if linf < 0 and abs(linf) > 0 else None)
        if linf < 0:
            neg.append(Contact("negative-real", math.inf, math.inf, "inf", None, inf["gm_db"], abs(linf), 0.0))
        if abs(linf) == 1.0:
            unity.append(Contact("unity", math.inf, math.inf, "inf", _pm_deg(linf), None, 1.0, 0.0))
    else:
        inf["limit"] = "grows"

    # reclosed poles: exact Routh count, numeric roots for the record
    cf = R.poly_to_fractions(closed_poly)
    try:
        rhp = R.routh_rhp_count(cf)
        stable = "stable" if rhp == 0 else "unstable"
    except ValueError:
        # degenerate table: neither proven stable nor classified
        stable = "unresolved"
    roots = R.poly_roots(closed_poly)
    found = [r.real for r in roots if math.isfinite(r.real)]
    max_re = max(found) if len(found) == len(roots) and found else math.nan
    dcf = R.poly_deriv(closed_poly)
    unc = 0.0 if len(found) == len(roots) else math.nan
    for r in roots:
        slope = abs(R.poly_eval(dcf, r))
        if slope > 0:
            unc = max(unc, coeff_rel * R.poly_eval_abs(closed_poly, r) / slope)
    poles = [{"re": r.real, "im": r.imag, "hz": abs(r.imag) / TWO_PI} for r in sorted(roots, key=lambda z: (-z.real, abs(z.imag)))]
    return LoopAnalysis(unity, neg, pos, dc, inf, poles, stable, max_re, unc, dn, dd, True)


@dataclass
class RationalModel:
    n: list
    d: list
    closed: list
    amp: Amplifier
    points: int
    radius: float
    verify: float = 0.0

    def value(self, s: complex) -> complex:
        """L(s): the amplifier gain is already folded into N (and its pole
        into D), so this is N(s)/D(s)."""
        return R.poly_eval(self.n, s) / R.poly_eval(self.d, s)

    def check_closed(self) -> float:
        """max |D + N - closed| relative to the closed polynomial's scale."""
        s = R.poly_add(self.d, self.n)
        diff = R.poly_sub(s, self.closed)
        scale = max(abs(c) for c in self.closed)
        return max((abs(c) for c in diff), default=0.0) / scale

    def analyze(self) -> LoopAnalysis:
        return analyze(self.n, self.d, self.closed, self.amp)
