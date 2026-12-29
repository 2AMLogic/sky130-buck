"""Effective on-resistance of a drawn switch: a resistor network on the geometry.

``klt extract --parasitics`` gives one lumped value per net and
``--resistance-path`` one series path; neither is the effective resistance of
an array whose current is shared between thousands of parallel fingers. This
module solves that network directly.

Method
------
- Every power-path conductor rectangle (diffusion stripe, li1, met1..met5) is
  cut into rectangular cells on the layer's own line grid. Neighbouring cells
  of one net are joined by ``R = Rsheet x (half cell + half cell) / width``.
- Every contact and via cut is its own resistor between the cell that holds
  its centre on the lower and on the upper conductor.
- Each gate is a distributed conductance between the two diffusion stripes it
  separates: per diffusion cell of height dy, ``R = (Ron.W + Rsheet_diff x
  2 x d) / dy``, where ``Ron.W`` is the device's on-resistance times width
  from ngspice and ``d`` the contact-edge to gate-edge distance.
- Each port is one ideal node tied to the ends of its straps through half a
  cell. With 1 V between the S and D ports, ``R = 1 / I``.

The network is linear (small |VDS|), so ``R = sum over resistors of P / I^2``
exactly, which splits the total by layer without approximation.
:func:`self_checks` compares the solver with closed-form answers.

Needs numpy and scipy.
"""

from __future__ import annotations

import math

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import spsolve

import geometry as geo

# Largest cell edge (x, y) in nm per conductor at refine = 1.
PITCH = {
    "sd": (1000, 340), "li": (1000, 360), "m1": (1000, 360), "m2": (800, 500),
    "m3": (1000, 1000), "m4": (1000, 1000), "m5": (2000, 2000),
}
METAL_LAYERS = ("licon", "li", "mcon", "m1", "via1", "m2", "via2", "m3", "via3", "m4", "via4", "m5")
NETS = {"S": 1, "D": 2}


def _lines(edges: set, pitch: float) -> np.ndarray:
    edges = sorted(edges)
    out = [np.array([edges[0]], dtype=float)]
    for a, b in zip(edges, edges[1:]):
        out.append(np.linspace(a, b, max(1, math.ceil((b - a) / pitch)) + 1)[1:])
    return np.concatenate(out)


class _Grid:
    """One conductor layer's cells: ``net[j, i]`` and ``node[j, i]``."""

    def __init__(self, rects: list, pitch: tuple, offset: int):
        self.x = _lines({v for r in rects for v in (r.x0, r.x1)}, pitch[0])
        self.y = _lines({v for r in rects for v in (r.y0, r.y1)}, pitch[1])
        self.dx, self.dy = np.diff(self.x), np.diff(self.y)
        self.net = np.zeros((len(self.dy), len(self.dx)), dtype=np.int8)
        for r in rects:
            self.net[self.span(self.y, r.y0, r.y1), self.span(self.x, r.x0, r.x1)] = NETS[r.net]
        self.node = np.full(self.net.shape, -1, dtype=np.int64)
        self.count = int(np.count_nonzero(self.net))
        self.node[self.net > 0] = np.arange(offset, offset + self.count)

    @staticmethod
    def span(lines, a, b) -> slice:
        return slice(int(np.searchsorted(lines, a - 0.5)), int(np.searchsorted(lines, b - 0.5)))

    def at(self, xs, ys) -> np.ndarray:
        i = np.searchsorted(self.x, xs, "right") - 1
        j = np.searchsorted(self.y, ys, "right") - 1
        return self.node[j, i]


def solve(cell: geo.Cell, ports: dict, sheet: dict, cut_ohm: dict, ron_w_ohm_um: float,
          current_a: float, refine: float = 1.0) -> dict:
    """Solve one tile or array. ``sheet`` is ohm/sq per conductor, ``cut_ohm``
    ohm per cut, ``current_a`` the terminal current densities are quoted at."""
    by_layer: dict = {}
    for r in cell.rects:
        if r.net in NETS and r.layer in PITCH:
            by_layer.setdefault(r.layer, []).append(r)

    grids, total = {}, 2                         # nodes 0, 1 are the S and D ports
    for layer, rects in by_layer.items():
        pitch = tuple(p / refine for p in PITCH[layer])
        grids[layer] = _Grid(rects, pitch, total)
        total += grids[layer].count

    a_list, b_list, g_list, kinds, widths = [], [], [], [], []

    def add(kind, a, b, ohm, width_um=None):
        a, b = np.asarray(a, dtype=np.int64), np.asarray(b, dtype=np.int64)
        ohm = np.broadcast_to(np.asarray(ohm, dtype=float), a.shape)
        a_list.append(a)
        b_list.append(b)
        g_list.append(1.0 / ohm)
        kinds.append((kind, len(a)))
        widths.append(np.broadcast_to(np.asarray(width_um if width_um is not None else np.nan, dtype=float), a.shape))

    for layer, grid in grids.items():
        rsh = sheet[layer]
        kind = "diffusion" if layer == "sd" else layer
        dx, dy = grid.dx, grid.dy
        same = (grid.net[:, :-1] > 0) & (grid.net[:, :-1] == grid.net[:, 1:])
        j, i = np.nonzero(same)
        add(kind, grid.node[j, i], grid.node[j, i + 1], rsh * (dx[i] + dx[i + 1]) / 2 / dy[j], dy[j] / 1000)
        same = (grid.net[:-1, :] > 0) & (grid.net[:-1, :] == grid.net[1:, :])
        j, i = np.nonzero(same)
        add(kind, grid.node[j, i], grid.node[j + 1, i], rsh * (dy[j] + dy[j + 1]) / 2 / dx[i], dx[i] / 1000)

    cuts: dict = {}
    for c in cell.cuts:
        if c.net not in NETS:
            continue
        xs = c.x + c.size / 2 + c.pitch * np.arange(c.nx)
        ys = c.y + c.size / 2 + c.pitch * np.arange(c.ny)
        gx, gy = np.meshgrid(xs, ys)
        cuts.setdefault(c.layer, []).append((gx.ravel(), gy.ravel()))
    for layer, chunks in cuts.items():
        lower, upper, *_ = geo.CUTS[layer]
        lower = "sd" if lower == "diff" else lower
        xs = np.concatenate([c[0] for c in chunks])
        ys = np.concatenate([c[1] for c in chunks])
        a, b = grids[lower].at(xs, ys), grids[upper].at(xs, ys)
        if (a < 0).any() or (b < 0).any():
            raise ValueError(f"a {layer} cut lands off its conductor")
        add(layer, a, b, cut_ohm[layer])

    # Gates: diffusion stripes one gate length apart.
    channel_um, gates = 0.0, 0
    stripes = sorted(by_layer.get("sd", []), key=lambda r: (r.y0, r.x0))
    for left, right in zip(stripes, stripes[1:]):
        if right.y0 != left.y0 or right.x0 - left.x1 != geo.L_GATE:
            continue
        grid = grids["sd"]
        rows = grid.span(grid.y, left.y0, left.y1)
        i = grid.span(grid.x, left.x0, left.x1).start
        k = grid.span(grid.x, right.x0, right.x1).start
        dy_um = grid.dy[rows] / 1000
        extra = sheet["sd"] * 2 * geo.LICON_GATE_GAP / 1000
        add("channel", grid.node[rows, i], grid.node[rows, k], (ron_w_ohm_um + extra) / dy_um)
        channel_um += float(dy_um.sum())
        gates += 1

    for net, entries in ports.items():
        port = 0 if net == "S" else 1
        for layer, side, rect in entries:
            grid = grids[layer]
            # an array port entry names one full strap; a tile's likewise
            xs, ys = grid.span(grid.x, rect.x0, rect.x1), grid.span(grid.y, rect.y0, rect.y1)
            if side in ("left", "right"):
                i = xs.start if side == "left" else xs.stop - 1
                nodes = grid.node[ys, i]
                width = grid.dy[ys]
                half = grid.dx[i] / 2
            else:
                j = ys.start if side == "bottom" else ys.stop - 1
                nodes = grid.node[j, xs]
                width = grid.dx[xs]
                half = grid.dy[j] / 2
            add(layer, np.full(len(nodes), port), nodes, sheet[layer] * half / width, width / 1000)

    a, b, g = (np.concatenate(v) for v in (a_list, b_list, g_list))
    width = np.concatenate(widths)
    graph = coo_matrix((np.ones(len(a)), (a, b)), shape=(total, total))
    _, label = connected_components(graph, directed=False)
    live = label == label[0]
    if not live[1]:
        raise ValueError("the S and D ports are not connected")

    lap = coo_matrix(
        (np.concatenate([g, g, -g, -g]), (np.concatenate([a, b, a, b]), np.concatenate([a, b, b, a]))),
        shape=(total, total),
    ).tocsr()
    volt = np.zeros(total)
    volt[0] = 1.0
    unknown = np.nonzero(live)[0]
    unknown = unknown[unknown > 1]
    rows = lap[unknown]
    volt[unknown] = spsolve(rows[:, unknown].tocsc(), -rows[:, [0, 1]] @ volt[:2])

    current = g * (volt[a] - volt[b])
    power = current * (volt[a] - volt[b])
    total_current = float(current[a == 0].sum() - current[b == 0].sum())
    drain_current = float(current[b == 1].sum() - current[a == 1].sum())
    resistance = 1.0 / total_current

    parts: dict = {}
    density: dict = {}
    per_cut: dict = {}
    scale = current_a / total_current
    start = 0
    for kind, n in kinds:
        sl = slice(start, start + n)
        start += n
        if n == 0:
            continue
        parts[kind] = parts.get(kind, 0.0) + float(power[sl].sum()) / total_current**2
        if kind in geo.CUTS:
            value = float(np.abs(current[sl]).max()) * scale * 1000
            per_cut[kind] = {"max_ma_per_cut": value, "cuts": per_cut.get(kind, {}).get("cuts", 0) + n}
        elif kind not in ("channel", "diffusion"):
            value = float(np.max(np.abs(current[sl]) / width[sl])) * scale * 1000
            density[kind] = max(density.get(kind, 0.0), value)

    # The channel branches carry the contact-to-gate diffusion in series.
    extra = sheet.get("sd", 0.0) * 2 * geo.LICON_GATE_GAP / 1000
    channel = parts.pop("channel", 0.0)
    share = extra / (ron_w_ohm_um + extra) if channel else 0.0
    if gates:
        parts["diffusion"] = parts.get("diffusion", 0.0) + channel * share
        parts["channel"] = channel * (1 - share)
    metal = sum(v for k, v in parts.items() if k in METAL_LAYERS)
    return {
        "total_ohm": resistance,
        "metal_ohm": metal,
        "device_ohm": resistance - metal,
        "ideal_channel_ohm": ron_w_ohm_um / channel_um if channel_um else None,
        "parts_ohm": parts,
        "current_a": current_a,
        "max_density_ma_per_um": density,
        "max_per_cut": per_cut,
        "nodes": int(live.sum()),
        "resistors": int(len(g)),
        "gates": gates,
        "gate_width_um": channel_um,
        "current_balance_error": abs(total_current - drain_current) / total_current,
    }


# --- known answers ------------------------------------------------------------


def _ladder(length_um: float, rail_um: float, sheet: float, ron_w: float, refine: float) -> dict:
    """Two uniform rails with a gate between them, fed from opposite ends."""
    height = int(length_um * 1000)
    wide = int(rail_um * 1000)
    cell = geo.Cell()
    for net, x0 in (("S", 0), ("D", wide + geo.L_GATE)):
        cell.rect("sd", x0, 0, x0 + wide, height, net)
    ports = {
        "S": [("sd", "bottom", cell.rects[0])],
        "D": [("sd", "top", cell.rects[1])],
    }
    return solve(cell, ports, {"sd": sheet}, {}, ron_w, 1.0, refine)


def self_checks() -> list[dict]:
    """``[{name, expected_ohm, solved_ohm, relative_error}]`` for known cases."""
    out = []

    def case(name, expected, solved):
        out.append({"name": name, "expected_ohm": expected, "solved_ohm": solved,
                    "relative_error": abs(solved - expected) / expected})

    # A uniform strap: R = Rsheet x L / W.
    strap = geo.Rect("m3", 0, 0, 46_000, 200_000, "S")
    one = geo.Cell(rects=[strap])
    # Both ports on one net's strap, so the answer is the strap alone.
    result = solve(one, {"S": [("m3", "bottom", strap)], "D": [("m3", "top", strap)]},
                   {"m3": 0.047}, {}, 1.0, 1.0)
    case("uniform strap, 200 um x 46 um at 0.047 ohm/sq", 0.047 * 200 / 46, result["total_ohm"])

    # Parallel cuts between two near-ideal plates: R = Rcut / N.
    cell = geo.Cell()
    for layer in ("m1", "m2"):
        cell.rect(layer, 0, 0, 3_200, 3_200, "S")
    cut = geo.CutArray("via1", 100, 100, 8, 8, "S")
    cell.cuts.append(cut)
    result = solve(cell, {"S": [("m1", "left", cell.rects[0])], "D": [("m2", "right", cell.rects[1])]},
                   {"m1": 1e-7, "m2": 1e-7}, {"via1": 4.5}, 1.0, 1.0)
    case("64 parallel cuts of 4.5 ohm between near-ideal plates", 4.5 / 64, result["total_ohm"])

    # Distributed ladder: two rails r per unit length, shunt conductance g per
    # unit length, fed from opposite ends. With k = sqrt(2 r g):
    # R = r L / 2 + k coth(k L / 2) / (2 g).
    length, rail, sheet, ron_w = 100.0, 1.0, 1.0, 5000.0
    # ron_w excludes the contact-to-gate diffusion the channel branch adds.
    extra = sheet * 2 * geo.LICON_GATE_GAP / 1000
    r, g = sheet / rail, 1.0 / (ron_w + extra)
    k = math.sqrt(2 * r * g)
    expected = r * length / 2 + k / math.tanh(k * length / 2) / (2 * g)
    result = _ladder(length, rail, sheet, ron_w, 1.0)
    case("distributed ladder, two rails and a gate, opposite-end feed", expected, result["total_ohm"])
    return out
