"""Closed-loop load-ramp transients, averaged and ideal-switch (issue #40).

STUDY SUPPORT, standard library only. Both models are the circuit of
:mod:`harness.loopstudy` (same fixture, fitted amplifier, compensator,
feedforward lag), assembled from the same stamps and propagated exactly:
between events the circuit is linear, so the state is advanced by matrix
exponentials rather than by a discretised integrator.

    switched  sw_d tied through ``R_ON`` to vin_d or gnd_d; trailing-edge PWM
              against a ramp of height kff * v(ff), one latched pulse per
              clock, comparator blanked for ``BLANK_S``; no dead time
    averaged  v(sw_d) - v(gnd_d) = d * vin + R_ON drop, i(vin_d) = d * i(sw),
              d = clamp(vc / (kff * v(ff))), solved at every knot and linear
              between knots
"""
from __future__ import annotations

import math
from fractions import Fraction
from operator import mul

from . import loopstudy as L

R_ON = 10e-3
BLANK_S = 20e-9
EVENT_BITS = 16          # events are located to h / 2**16
RAMP_A_PER_S = 1e6       # 1 A/us


def dot(a, b):
    return sum(map(mul, a, b))


def mat_mul(a, b):
    cols = list(zip(*b))
    return [[dot(row, c) for c in cols] for row in a]


def mat_vec(a, x):
    return [dot(row, x) for row in a]


# ---------------------------------------------------------------- state space

def build_net(bench: L.AveragedBuck, mode: str):
    """The closed-loop circuit for ``mode`` ("hs", "ls" or "avg"), with the
    switch of the AC model replaced. Returns ``(net, rhs_columns)``."""
    lin = L.Linearization(km=0.0, duty=0.0, gi=0.0, i_sw_dc=0.0, vin_d_dc=1.0, vc_dc=0.0, vsw_dc=0.0, ff=True)
    net = bench._build(closed=True, lin=lin, vsource=0.0, inj_ac=0.0)
    # remove the AC switch stamps: the Bsw equation and the dependent sources
    bsw = net.branch_index["Bsw"]
    cols = {bsw, net.branch_index["L_sw"], net.node_index["vin_d"], net.node_index["gnd_d"],
            net.branch_index["Xff"]}
    for key in [k for k in net.entries if k[0] == bsw]:
        del net.entries[key]
    for name in ("vin_d", "gnd_d"):
        row = net.node_index[name]
        for col in (net.branch_index["L_sw"], net.branch_index["Xff"]):
            net.entries.pop((row, col), None)      # cccs stamps of the AC model
    assert bsw in cols
    ia, ib = net.node("sw_d"), net.node("gnd_d")
    vin = net.node("vin_d")
    drive: dict[str, dict[int, float]] = {}
    if mode == "avg":
        # v(sw_d) - v(gnd_d) - R_ON i = e, i the branch current sw_d -> gnd_d
        # through the source (i = minus the current delivered into sw_d)
        net._add(bsw, ia, 1.0)
        net._add(bsw, ib, -1.0)
        net._add(bsw, bsw, -R_ON)
        drive["e"] = {bsw: 1.0}
        drive["j"] = {vin: -1.0, ib: 1.0}          # j drawn from vin_d into gnd_d
    else:
        # Bsw branch = the closed switch from sw_d to vin_d / gnd_d
        other = vin if mode == "hs" else ib
        # replace the AC model's ideal-source incidence with other-node incidence
        for row in (ia, ib):
            net.entries.pop((row, bsw), None)
        net._add(ia, bsw, 1.0)
        net._add(other, bsw, -1.0)
        net._add(bsw, ia, 1.0)
        net._add(bsw, other, -1.0)
        net._add(bsw, bsw, -R_ON)
    # independent sources: feed Norton current, VREF, load current
    fx = bench.fx
    drive["vs"] = {net.node("vpin"): 1.0 / fx.r_feed}
    drive["vref"] = {net.branch_index["Vref"]: 1.0}
    drive["iload"] = {net.node("out"): -1.0}
    return net, drive


class Reduction:
    """E x' + G x = B u  ->  z' = A z + Bz u,  x = Sz z + Su u, with z = T E x
    (the independent charges and fluxes). ``T`` depends on E only, so the two
    switch positions share the state z (charge and flux are continuous)."""

    def __init__(self, net, inputs: list, drive: dict) -> None:
        n = net.size
        E = [[0.0] * n for _ in range(n)]
        G = [[0.0] * n for _ in range(n)]
        for (i, j), (c0, c1) in net.entries.items():
            G[i][j] += c0
            E[i][j] += c1
        B = [[drive[name].get(i, 0.0) for name in inputs] for i in range(n)]
        # row-reduce E (partial pivoting over columns), mirroring on G and B
        scale = [max((abs(v) for v in row), default=0.0) for row in E]
        for i in range(n):
            if scale[i]:
                E[i] = [v / scale[i] for v in E[i]]
                G[i] = [v / scale[i] for v in G[i]]
                B[i] = [v / scale[i] for v in B[i]]
        rank = 0
        for col in range(n):
            if rank == n:
                break
            p = max(range(rank, n), key=lambda i: abs(E[i][col]))
            if abs(E[p][col]) < 1e-9:
                continue
            for M in (E, G, B):
                M[rank], M[p] = M[p], M[rank]
            for i in range(rank + 1, n):
                f = E[i][col] / E[rank][col]
                if f:
                    E[i] = [a - f * b for a, b in zip(E[i], E[rank])]
                    E[i][col] = 0.0
                    G[i] = [a - f * b for a, b in zip(G[i], G[rank])]
                    B[i] = [a - f * b for a, b in zip(B[i], B[rank])]
            rank += 1
        self.rank = rank
        self.Ez = E[:rank]
        # [Ez; G_alg] x = [z; B_alg u]
        M = E[:rank] + G[rank:]
        rhs = [[1.0 if k == i else 0.0 for k in range(rank)] + [0.0] * len(inputs) for i in range(rank)]
        rhs += [[0.0] * rank + B[i] for i in range(rank, n)]
        S = _solve(M, rhs)
        self.Sz = [row[:rank] for row in S]
        self.Su = [row[rank:] for row in S]
        G1S = mat_mul(G[:rank], S)
        self.A = [[-G1S[i][j] for j in range(rank)] for i in range(rank)]
        self.B = [[B[i][k] - G1S[i][rank + k] for k in range(len(inputs))] for i in range(rank)]


def _solve(m, rhs):
    n, w = len(m), len(rhs[0])
    a = [list(m[i]) + list(rhs[i]) for i in range(n)]
    for i in range(n):                                  # row equilibration
        s = max(abs(v) for v in a[i][:n])
        a[i] = [v / s for v in a[i]]
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(a[i][k]))
        if a[p][k] == 0.0:
            raise ValueError("singular descriptor system (index above 1)")
        a[k], a[p] = a[p], a[k]
        piv = a[k][k]
        a[k] = [v / piv for v in a[k]]
        for i in range(n):
            f = a[i][k]
            if i != k and f:
                a[i] = [x - f * y for x, y in zip(a[i], a[k])]
    return [row[n:n + w] for row in a]


def balance(a):
    """Diagonal scaling d with d^-1 a d of comparable row and column norms."""
    n = len(a)
    d = [1.0] * n
    b = [list(r) for r in a]
    for _ in range(40):
        for i in range(n):
            c = sum(abs(b[k][i]) for k in range(n) if k != i)
            r = sum(abs(b[i][k]) for k in range(n) if k != i)
            if c and r:
                f = 2.0 ** round(math.log2(math.sqrt(r / c)))
                if f != 1.0:
                    d[i] *= f
                    for k in range(n):
                        b[k][i] *= f
                        b[i][k] /= f
    return d, b


def expm_ladder(a, h: float):
    """``{k: expm(a h / 2**k)}`` for k = 0..EVENT_BITS (scaling and squaring)."""
    d, b = balance(a)
    n = len(a)
    norm = max(sum(abs(v) for v in row) for row in b) * h
    s = max(EVENT_BITS, int(math.ceil(math.log2(max(norm, 1e-30) / 0.25))))
    m = [[v * h / 2.0 ** s for v in row] for row in b]
    ident = [[float(i == j) for j in range(n)] for i in range(n)]
    # F = expm - I, squared as F <- 2F + F F so small increments keep precision
    term = [list(r) for r in m]
    f = [list(r) for r in m]
    for k in range(2, 11):
        term = [[v / k for v in row] for row in mat_mul(term, m)]
        f = [[x + y for x, y in zip(p, q)] for p, q in zip(f, term)]
    out = {}
    for k in range(s, -1, -1):
        if k <= EVENT_BITS:
            out[k] = [[(ident[i][j] + f[i][j]) * d[i] / d[j] for j in range(n)] for i in range(n)]
        if k:
            sq = mat_mul(f, f)
            f = [[2.0 * x + y for x, y in zip(p, q)] for p, q in zip(f, sq)]
    return out


class Mode:
    """One linear circuit mode with augmented state w = [z, q, u, du]:
    z charges/fluxes, q = integral of VOUT, u inputs ramping with slope du."""

    def __init__(self, bench, mode: str, h: float) -> None:
        net, drive = build_net(bench, mode)
        self.inputs = ["vs", "vref", "iload"] + (["e", "j"] if mode == "avg" else [])
        red = Reduction(net, self.inputs, drive)
        self.red = red
        nz, nu = red.rank, len(self.inputs)
        self.nz, self.nu = nz, nu

        def out(*terms):
            row = [0.0] * (nz + 1 + 2 * nu)
            for name, kind, gain in terms:
                i = net.node_index[name] if kind == "v" else net.branch_index[name]
                for k in range(nz):
                    row[k] += gain * red.Sz[i][k]
                for k in range(nu):
                    row[nz + 1 + k] += gain * red.Su[i][k]
            return row

        self.vout = out(("out", "v", 1.0))
        self.vc = out(("vc", "v", 1.0), ("gnd_d", "v", -1.0))
        self.vff = out(("Xff", "i", 1.0))
        self.vin = out(("vin_d", "v", 1.0), ("gnd_d", "v", -1.0))
        self.il = out(("L_ind", "i", 1.0))
        self.isw = out(("Bsw", "i", 1.0))
        size = nz + 1 + 2 * nu
        a = [[0.0] * size for _ in range(size)]
        for i in range(nz):
            a[i][:nz] = red.A[i]
            for k in range(nu):
                a[i][nz + 1 + k] = red.B[i][k]
        a[nz] = list(self.vout)
        for k in range(nu):
            a[nz + 1 + k][nz + 1 + nu + k] = 1.0      # u' = du
        self.phi = expm_ladder(a, h)


class Plant:
    """A converter: fixture, operating point, controller, clock, time step."""

    def __init__(self, fixture, op, comp, amp, fsw: float, steps: int) -> None:
        self.period = 1.0 / fsw
        self.h = self.period / steps
        self.steps = steps
        self.fx, self.op, self.comp = fixture, op, comp
        self.bench = L.AveragedBuck(fixture, op, comp, amp)
        self.dc = self.bench.operating_point()
        self.vs, self.vref = self.dc.vsource, fixture.vref

    def state_from_dc(self, mode: Mode) -> list:
        """z = T E x at the averaged DC solution (by node and branch name)."""
        net, _ = build_net(self.bench, "avg")
        x = [0.0] * net.size
        for name, i in net.node_index.items():
            x[i] = self.dc.nodes.get(name, 0.0)
        for name, i in net.branch_index.items():
            x[i] = self.dc.branches.get(name, 0.0)
        x[net.branch_index["Xff"]] = self.dc.lin.vin_d_dc
        return mat_vec(mode.red.Ez, x)


class Load:
    """I(t): ``i0`` then a linear 1 A/us ramp to ``i1`` from ``onset``."""

    def __init__(self, i0: float, i1: float, onset: float) -> None:
        self.i0, self.i1, self.onset = i0, i1, onset
        self.end = onset + abs(i1 - i0) / RAMP_A_PER_S

    def at(self, t: float) -> float:
        if t <= self.onset:
            return self.i0
        if t >= self.end:
            return self.i1
        return self.i0 + (self.i1 - self.i0) * (t - self.onset) / (self.end - self.onset)

    def slope(self, t: float) -> float:
        return (self.i1 - self.i0) / (self.end - self.onset) if self.onset <= t < self.end else 0.0

    def breaks(self) -> list:
        return [] if self.i0 == self.i1 else [self.onset, self.end]


def _advance(mode: Mode, w: list, dt: float, h: float) -> list:
    """Propagate ``w`` by ``dt`` <= h using the binary ladder."""
    if dt >= h * (1 - 1e-9):
        return mat_vec(mode.phi[0], w)
    n = int(round(dt / h * (1 << EVENT_BITS)))
    for k in range(1, EVENT_BITS + 1):
        if n & (1 << (EVENT_BITS - k)):
            w = mat_vec(mode.phi[k], w)
    return w


class Trace:
    def __init__(self) -> None:
        self.t: list = []
        self.v: list = []      # VOUT at knots
        self.q: list = []      # exact integral of VOUT at knots


def simulate_switched(plant: Plant, load: Load, n_cycles: int, z0: list | None = None,
                      record_from: int = 0, modes: dict | None = None):
    """``(trace, cycles, modes)``; each cycle holds turn-on/off times, the peak
    and valley inductor current, the pulse count and the VOUT integral."""
    modes = modes or {m: Mode(plant.bench, m, plant.h) for m in ("hs", "ls")}
    hs, ls = modes["hs"], modes["ls"]
    nz, nu, h, T = hs.nz, hs.nu, plant.h, plant.period
    z = list(z0) if z0 is not None else plant.state_from_dc(hs)
    q = 0.0
    kff = plant.comp.kff
    trace = Trace()
    cycles = []
    breaks = load.breaks()

    def w_of(t):
        return z + [q, plant.vs, plant.vref, load.at(t), 0.0, 0.0, load.slope(t)]

    mode = ls
    for k in range(n_cycles):
        start = k * T
        w = w_of(start)
        on = dot(ls.vc, w) > 0.0
        mode = hs if on else ls
        cyc = {"k": k, "start": start, "pulses": int(on), "t_on": start if on else None, "t_off": None,
               "il_min": math.inf, "il_max": -math.inf, "q0": q}
        t = start
        grid = 1
        while grid <= plant.steps:
            target = start + grid * h
            stop = target
            for b in breaks:
                if t + h * 1e-6 < b < stop - h * 1e-6:
                    stop = b
            w = w_of(t)
            il = dot(mode.il, w)
            cyc["il_min"] = min(cyc["il_min"], il)
            cyc["il_max"] = max(cyc["il_max"], il)
            if k >= record_from and abs(t - (start + (grid - 1) * h)) < h * 1e-6:
                trace.t.append(t)
                trace.v.append(dot(mode.vout, w))
                trace.q.append(q)
            new = _advance(mode, w, stop - t, h)
            if mode is hs and stop - start > BLANK_S:
                tau = stop - start
                if dot(hs.vc, new) - kff * dot(hs.vff, new) * tau / T <= 0.0:
                    # bisect for the comparator crossing
                    lo, wl = t, w
                    span = stop - t
                    for bit in range(1, EVENT_BITS + 1):
                        step = span / (1 << bit)
                        wm = _advance(hs, wl, step, h)
                        tm = lo + step
                        if tm - start <= BLANK_S or dot(hs.vc, wm) - kff * dot(hs.vff, wm) * (tm - start) / T > 0.0:
                            lo, wl = tm, wm
                    z, q = wl[:nz], wl[nz]
                    t = lo
                    cyc["t_off"] = t
                    mode = ls
                    continue
            z, q = new[:nz], new[nz]
            t = stop
            if stop == target:
                grid += 1
        cyc["q"] = q - cyc.pop("q0")
        il = dot(mode.il, w_of(t))
        cyc["il_min"] = min(cyc["il_min"], il)
        cycles.append(cyc)
    trace.t.append(n_cycles * T)
    trace.v.append(dot(mode.vout, w_of(n_cycles * T)))
    trace.q.append(q)
    return trace, cycles, modes


def simulate_averaged(plant: Plant, load: Load, n_cycles: int, z0: list | None = None,
                      record_from: int = 0, modes: dict | None = None):
    """``(trace, cycles, modes)`` of the averaged model on the same grid."""
    modes = modes or {"avg": Mode(plant.bench, "avg", plant.h)}
    m = modes["avg"]
    nz, nu, h, T = m.nz, m.nu, plant.h, plant.period
    z = list(z0) if z0 is not None else plant.state_from_dc(m)
    q = 0.0
    kff = plant.comp.kff
    trace = Trace()
    cycles = []
    breaks = load.breaks()
    lin = plant.dc.lin
    # e, j are the switch node voltage and the current drawn from VIN; the
    # source branch current flows sw_d -> gnd_d, opposite to the inductor's
    e, j = lin.duty * lin.vin_d_dc, lin.duty * lin.i_sw_dc
    base = nz + 1

    def solve(w, ie, ij):
        """Fixed point of e = d vin, j = -d i_branch at the knot."""
        for _ in range(50):
            w[ie], w[ij] = solve.e, solve.j
            d = min(1.0, max(0.0, dot(m.vc, w) / (kff * dot(m.vff, w))))
            ne, nj = d * dot(m.vin, w), -d * dot(m.isw, w)
            done = abs(ne - solve.e) < 1e-12 and abs(nj - solve.j) < 1e-12
            solve.e, solve.j = ne, nj
            if done:
                w[ie], w[ij] = ne, nj
                return d
        raise ValueError("averaged switch fixed point did not converge")

    solve.e, solve.j = e, j
    w = z + [q, plant.vs, plant.vref, load.at(0.0), e, j] + [0.0] * nu
    solve(w, base + 3, base + 4)
    for k in range(n_cycles):
        start = k * T
        q0 = q
        t = start
        grid = 1
        duty = 0.0
        while grid <= plant.steps:
            target = start + grid * h
            stop = target
            for b in breaks:
                if t + h * 1e-6 < b < stop - h * 1e-6:
                    stop = b
            u0 = [plant.vs, plant.vref, load.at(t), solve.e, solve.j]
            w = z + [q] + u0 + [0.0, 0.0, load.slope(t), 0.0, 0.0]
            if k >= record_from and abs(t - (start + (grid - 1) * h)) < h * 1e-6:
                trace.t.append(t)
                trace.v.append(dot(m.vout, w))
                trace.q.append(q)
            dt = stop - t
            prev = (solve.e, solve.j)
            for _ in range(50):
                w[base + nu + 3] = (solve.e - prev[0]) / dt
                w[base + nu + 4] = (solve.j - prev[1]) / dt
                new = _advance(m, w, dt, h)
                old = (solve.e, solve.j)
                d = min(1.0, max(0.0, dot(m.vc, new) / (kff * dot(m.vff, new))))
                solve.e, solve.j = d * dot(m.vin, new), -d * dot(m.isw, new)
                if abs(solve.e - old[0]) < 1e-9 and abs(solve.j - old[1]) < 1e-9:
                    break
            else:
                raise ValueError("averaged switch step did not converge at t=%g" % t)
            duty = d
            z, q = new[:nz], new[nz]
            t = stop
            if stop == target:
                grid += 1
        cycles.append({"k": k, "start": start, "q": q - q0, "duty": duty})
    u = [plant.vs, plant.vref, load.at(n_cycles * T), solve.e, solve.j]
    w = z + [q] + u + [0.0] * nu
    trace.t.append(n_cycles * T)
    trace.v.append(dot(m.vout, w))
    trace.q.append(q)
    return trace, cycles, modes


# ------------------------------------------------------------- measurement

def integral_mean_pieces(t: list, q: list, steps: int):
    """The trailing mean over ``steps`` grid intervals from the exact integral
    ``q`` at uniformly spaced knots, linear between knots. For traces whose
    switching ringing the grid does not resolve: every knot value is exact."""
    window = t[steps] - t[0]
    y = [(q[i] - q[i - steps]) / window for i in range(steps, len(t))]
    return [(a, b, y0, (y1 - y0) / (b - a), 0.0)
            for a, b, y0, y1 in zip(t[steps:], t[steps + 1:], y, y[1:])]


def trailing_mean_pieces(t: list, v: list, window: float):
    """The continuous trailing ``window``-mean y of the piecewise-linear trace
    ``(t, v)``, as monotone quadratic pieces ``(a, b, c0, c1, c2)`` with
    y(a + s) = c0 + c1 s + c2 s^2, from ``t[0] + window`` to ``t[-1]``.
    Split points are the knots, the knots shifted by the window and the
    interior zeros of y' (spec section 0.4)."""
    t0, t1 = t[0] + window, t[-1]
    eps = window * 1e-9
    marks = sorted([x for x in t if t0 - eps <= x <= t1 + eps]
                   + [x + window for x in t if t0 - eps <= x + window <= t1 + eps] + [t0])
    points = []
    for x in marks:
        if not points or x - points[-1] > eps:
            points.append(min(max(x, t0), t1))

    class Cursor:
        def __init__(self):
            self.i, self.area = 0, 0.0      # area = integral from t[0] to t[i]

        def at(self, x):
            while self.i + 2 < len(t) and t[self.i + 1] <= x:
                i = self.i
                self.area += 0.5 * (v[i] + v[i + 1]) * (t[i + 1] - t[i])
                self.i += 1
            i = self.i
            s = x - t[i]
            dt = t[i + 1] - t[i]
            val = v[i] + (v[i + 1] - v[i]) * s / dt
            return val, self.area + 0.5 * (v[i] + val) * s

    head, tail = Cursor(), Cursor()
    pieces = []
    va, ia = head.at(points[0])
    la, ja = tail.at(points[0] - window)
    for a, b in zip(points, points[1:]):
        vb, ib = head.at(b)
        lb, jb = tail.at(b - window)
        ds = b - a
        c0 = (ia - ja) / window
        d0, d1 = (va - la) / window, (vb - lb) / window
        c1, c2 = d0, (d1 - d0) / (2.0 * ds)
        if d0 * d1 < 0:
            s = ds * d0 / (d0 - d1)
            pieces.append((a, a + s, c0, c1, c2))
            pieces.append((a + s, b, c0 + c1 * s + c2 * s * s, 0.0, c2))
        else:
            pieces.append((a, b, c0, c1, c2))
        va, ia, la, ja = vb, ib, lb, jb
    return pieces


def _end(p):
    a, b, c0, c1, c2 = p
    s = b - a
    return c0 + c1 * s + c2 * s * s


def peak_deviation(pieces, mean: float, onset: float) -> float:
    """max |y - mean| from ``onset`` on (pieces are monotone)."""
    out = 0.0
    for p in pieces:
        if p[1] <= onset:
            continue
        s = max(0.0, onset - p[0])
        first = p[2] + p[3] * s + p[4] * s * s
        out = max(out, abs(first - mean), abs(_end(p) - mean))
    return out


def last_outside(pieces, center: float, half: float, onset: float):
    """Latest time at or after ``onset`` with |y - center| > half, or None
    (band edges are inside)."""
    lo, hi = center - half, center + half
    for p in reversed(pieces):
        a, b, c0, c1, c2 = p
        if b <= onset:
            break
        s0 = max(0.0, onset - a)
        yb = _end(p)
        if yb > hi or yb < lo:
            return b
        ya = c0 + c1 * s0 + c2 * s0 * s0
        if ya > hi or ya < lo:
            level = hi if ya > hi else lo
            x0, x1 = s0, b - a
            for _ in range(60):
                m = 0.5 * (x0 + x1)
                y = c0 + c1 * m + c2 * m * m
                if y > hi or y < lo:
                    x0 = m
                else:
                    x1 = m
            del level
            return a + x0
    return None


def recovery(pieces, center: float, half: float, onset: float, confirm: float):
    """``(time from onset to final entry, or None if unconfirmed, time from
    onset of the last outside instant)``."""
    out = last_outside(pieces, center, half, onset)
    if out is None:
        return 0.0, None
    if pieces[-1][1] - out < confirm:
        return None, out - onset
    return out - onset, out - onset


def mode_check(cycles: list, first: int, floor: float = 1e-3) -> dict:
    """One high-side pulse per opportunity and valley strictly above ``floor``
    from cycle ``first`` to the end."""
    seen = cycles[first:]
    skipped = [c["k"] for c in seen if c["pulses"] == 0]
    stuck = [c["k"] for c in seen if c["pulses"] and c["t_off"] is None]
    low = min(seen, key=lambda c: c["il_min"])
    ok = False if (skipped or low["il_min"] <= floor) else (None if stuck else True)
    return {"ok": ok, "cycles_checked": len(seen), "skipped_cycles": skipped[:5], "n_skipped": len(skipped),
            "no_turn_off_cycles": stuck[:5], "n_no_turn_off": len(stuck),
            "valley_min_a": low["il_min"], "valley_cycle": low["k"]}


def margin(a: tuple, s: tuple) -> tuple:
    """Interval of M = 0.3 A - |S - A| from the intervals ``a`` and ``s``."""
    al, ah, sl, sh = (Fraction(x) for x in (*a, *s))
    lo = Fraction(3, 10) * al - max(abs(sh - al), abs(sl - ah))
    hi = Fraction(3, 10) * ah - max(Fraction(0), sl - ah, al - sh)
    return lo, hi


def grade_margin(intervals: list, mode_ok) -> dict:
    """Grade the agreement from the M intervals of the successive resolutions.
    A mode violation or an inconclusive mode leaves it ungraded."""
    if mode_ok is not True:
        return {"grade": "ungraded", "why": "CCM violated" if mode_ok is False else "mode unresolved"}
    if any(m is None for m in intervals):
        return {"grade": "ungraded", "why": "a value is unresolved"}
    verdicts = {("pass" if lo >= 0 else "fail" if hi < 0 else "open") for lo, hi in intervals}
    if len(verdicts) != 1 or "open" in verdicts:
        return {"grade": "ungraded", "why": "the margin interval spans the limit or resolutions disagree"}
    return {"grade": verdicts.pop(), "why": "all resolutions agree"}
