"""Power-switch tile and array geometry, as plain data (integer nanometres).

One description feeds both consumers, so the resistance network is solved on
the same rectangles that are written to GDS:

- :func:`write_gds` (needs ``klayout.db``) draws it;
- ``network.py`` meshes the ``net``-tagged conductor rectangles and cuts.

A tile is ``NF`` fingers of W = 5 um, L = 0.5 um with shared source/drain
stripes, a tap ring (guard ring and body tie, strapped to source), a gate bar
below the diffusion, met1 stripes along the fingers and met2 straps across
them. An array abuts ``cols x rows`` tiles and adds met3 (vertical), met4
(horizontal) and met5 (vertical) straps plus a met3 gate spine.

Terminals: the tile's S port is the left end of its met2 S straps and its D
port the right end of its met2 D straps. An array's S port is the bottom end
of its met5 S straps and its D port the top end of its met5 D straps. The
body is the source net (drawn tie), so B has no port of its own.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# GDS (layer, datatype) of the sky130 drawing layers used.
LAYERS = {
    "nwell": (64, 20), "diff": (65, 20), "tap": (65, 44), "poly": (66, 20), "licon": (66, 44),
    "li": (67, 20), "mcon": (67, 44), "m1": (68, 20), "via1": (68, 44), "m2": (69, 20),
    "via2": (69, 44), "m3": (70, 20), "via3": (70, 44), "m4": (71, 20), "via4": (71, 44),
    "m5": (72, 20), "nsdm": (93, 44), "psdm": (94, 20), "hvi": (75, 20), "npc": (95, 20),
}
LABEL_LAYERS = {"m2": (69, 5), "m3": (70, 5), "m5": (72, 5)}

# cut -> (lower conductor, upper conductor, size, space)
CUTS = {
    "licon": ("diff", "li", 170, 170),
    "mcon": ("li", "m1", 170, 190),
    "via1": ("m1", "m2", 150, 170),
    "via2": ("m2", "m3", 200, 200),
    "via3": ("m3", "m4", 200, 200),
    "via4": ("m4", "m5", 800, 800),
}

L_GATE = 500
W_FINGER = 5_000            # licon.12 of the PDK deck refuses gated diffusion over 5.7 um both ways
SD = 300                      # source/drain stripe between two gates
PITCH = L_GATE + SD
LICON_GATE_GAP = (SD - 170) // 2
MARGIN = 400                  # tile edge to tap ring
TAP = 420                     # tap ring width
RING_GAP = 400                # tap ring to diffusion, sides and top
GATE_REGION = 800             # tap ring to diffusion, bottom (gate contacts)
M1_W = 400
M2_STRAPS, M2_W, M2_S = 4, 950, 400


@dataclass(frozen=True)
class Rect:
    layer: str
    x0: int
    y0: int
    x1: int
    y1: int
    net: str | None = None    # "S" / "D" on the power path; None otherwise


@dataclass(frozen=True)
class CutArray:
    layer: str
    x: int                    # lower-left of the first cut
    y: int
    nx: int
    ny: int
    net: str | None = None

    @property
    def size(self) -> int:
        return CUTS[self.layer][2]

    @property
    def pitch(self) -> int:
        return CUTS[self.layer][2] + CUTS[self.layer][3]

    @property
    def count(self) -> int:
        return self.nx * self.ny


@dataclass
class Cell:
    rects: list = field(default_factory=list)
    cuts: list = field(default_factory=list)
    labels: list = field(default_factory=list)    # (layer, x, y, text)
    width: int = 0
    height: int = 0

    def rect(self, layer, x0, y0, x1, y1, net=None):
        self.rects.append(Rect(layer, x0, y0, x1, y1, net))


def cuts_in(layer: str, box: tuple, enc_x: int, enc_y: int, net=None) -> CutArray | None:
    """The largest centred array of ``layer`` cuts in ``box`` with enclosures."""
    _, _, size, space = CUTS[layer]
    pitch = size + space
    x0, y0, x1, y1 = box
    nx = (x1 - x0 - 2 * enc_x - size) // pitch + 1
    ny = (y1 - y0 - 2 * enc_y - size) // pitch + 1
    if nx < 1 or ny < 1:
        return None
    used_x, used_y = (nx - 1) * pitch + size, (ny - 1) * pitch + size
    snap = lambda v: v - v % 5
    return CutArray(layer, snap(x0 + (x1 - x0 - used_x) // 2), snap(y0 + (y1 - y0 - used_y) // 2), nx, ny, net)


def _cross(cell: Cell, layer: str, lower: Rect, upper: Rect, enc_x: int, enc_y: int) -> None:
    """Cuts over the overlap of two same-net straps."""
    box = (max(lower.x0, upper.x0), max(lower.y0, upper.y0), min(lower.x1, upper.x1), min(lower.y1, upper.y1))
    if box[2] <= box[0] or box[3] <= box[1]:
        return
    cut = cuts_in(layer, box, enc_x, enc_y, lower.net)
    if cut:
        cell.cuts.append(cut)


@dataclass(frozen=True)
class Tile:
    flavor: str               # "pfet" or "nfet"
    nf: int

    @property
    def diff_x0(self):
        return MARGIN + TAP + RING_GAP

    @property
    def diff_x1(self):
        return self.diff_x0 + self.nf * L_GATE + (self.nf + 1) * SD

    @property
    def diff_y0(self):
        return MARGIN + TAP + GATE_REGION

    @property
    def diff_y1(self):
        return self.diff_y0 + W_FINGER

    @property
    def width(self):
        return self.diff_x1 + RING_GAP + TAP + MARGIN

    @property
    def height(self):
        return self.diff_y1 + RING_GAP + TAP + MARGIN

    @property
    def gate_y(self):
        """Centre height of the gate contact row and of the met2 gate bar."""
        return self.diff_y0 - 335


def tile_cell(tile: Tile) -> Cell:
    """The repeatable tile (no labels, no port metal)."""
    assert tile.nf % 2 == 0, "an even finger count ends both sides on a source stripe"
    cell = Cell(width=tile.width, height=tile.height)
    pfet = tile.flavor == "pfet"
    dx0, dx1, dy0, dy1 = tile.diff_x0, tile.diff_x1, tile.diff_y0, tile.diff_y1

    cell.rect("diff", dx0, dy0, dx1, dy1)
    cell.rect("psdm" if pfet else "nsdm", dx0 - 125, dy0 - 125, dx1 + 125, dy1 + 125)
    cell.rect("hvi", 0, 0, tile.width, tile.height)
    if pfet:
        cell.rect("nwell", 0, 0, tile.width, tile.height)

    # Tap ring: four strips, with its implant, li, met1 and contacts.
    ox0, oy0, ox1, oy1 = MARGIN, MARGIN, tile.width - MARGIN, tile.height - MARGIN
    ring = (
        (ox0, oy0, ox1, oy0 + TAP),
        (ox0, oy1 - TAP, ox1, oy1),
        (ox0, oy0, ox0 + TAP, oy1),
        (ox1 - TAP, oy0, ox1, oy1),
    )
    tap_implant = "nsdm" if pfet else "psdm"
    li_in = (TAP - 170) // 2
    for index, (x0, y0, x1, y1) in enumerate(ring):
        cell.rect("tap", x0, y0, x1, y1)
        cell.rect(tap_implant, x0 - 125, y0 - 125, x1 + 125, y1 + 125)
        cell.rect("m1", x0, y0, x1, y1, "S")
        horizontal = index < 2
        if horizontal:
            strip = (x0 + li_in, y0 + li_in, x1 - li_in, y0 + li_in + 170)
            cuts = (x0 + TAP, strip[1], x1 - TAP, strip[3])
        else:
            strip = (x0 + li_in, y0 + li_in, x0 + li_in + 170, y1 - li_in)
            cuts = (strip[0], y0 + TAP, strip[2], y1 - TAP)
        cell.rect("li", *strip, net="S")
        for layer in ("licon", "mcon"):
            cell.cuts.append(cuts_in(layer, cuts, 0, 0))

    # Gates: poly strips reaching down to the contact row.
    gate_licon_y0, gate_licon_y1 = tile.gate_y - 85, tile.gate_y + 85
    gate_x = [dx0 + SD + i * PITCH for i in range(tile.nf)]
    for x in gate_x:
        cell.rect("poly", x, dy0 - 500, x + L_GATE, dy1 + 130)
        centre = x + L_GATE // 2
        for layer in ("licon", "mcon"):
            cell.cuts.append(CutArray(layer, centre - 85, gate_licon_y0, 1, 1))
    first, last = gate_x[0], gate_x[-1] + L_GATE
    cell.rect("npc", first, gate_licon_y0 - 100, last, gate_licon_y1 + 100)
    cell.rect("li", first + 80, gate_licon_y0 - 80, last - 80, gate_licon_y1 + 80)
    cell.rect("m1", first + 80, dy0 - 500, last - 80, dy0 - 170)
    bar = Rect("m2", 0, tile.gate_y - 180, tile.width, tile.gate_y + 180, "G")
    cell.rect("m2", bar.x0, bar.y0, bar.x1, bar.y1)
    for x in gate_x:
        cell.cuts.append(CutArray("via1", x + L_GATE // 2 - 75, tile.gate_y - 75, 1, 1))

    # met2 straps across the fingers, S at the bottom, alternating.
    straps = []
    for k in range(M2_STRAPS):
        y0 = dy0 + k * (M2_W + M2_S)
        strap = Rect("m2", 0, y0, tile.width, y0 + M2_W, "S" if k % 2 == 0 else "D")
        straps.append(strap)
        cell.rects.append(strap)

    # Source/drain stripes: diffusion contacts, li, mcon, met1, via1.
    for i in range(tile.nf + 1):
        net = "S" if i % 2 == 0 else "D"
        x0 = dx0 + i * PITCH
        centre = x0 + SD // 2
        cell.cuts.append(cuts_in("licon", (x0 + LICON_GATE_GAP, dy0, x0 + SD - LICON_GATE_GAP, dy1), 0, 60, net))
        cell.rect("li", centre - 85, dy0, centre + 85, dy1, net)
        cell.cuts.append(cuts_in("mcon", (centre - 85, dy0, centre + 85, dy1), 0, 30, net))
        top = tile.height - MARGIN - TAP if net == "S" else dy1
        stripe = Rect("m1", centre - M1_W // 2, dy0, centre + M1_W // 2, top, net)
        cell.rects.append(stripe)
        for strap in straps:
            if strap.net == net:
                _cross(cell, "via1", stripe, strap, 60, 90)
        # The diffusion conductor of this stripe (device terminal nodes).
        cell.rects.append(Rect("sd", x0, dy0, x0 + SD, dy1, net))
    return cell


def tile_top(tile: Tile) -> tuple[Cell, dict]:
    """A labelled stand-alone tile and its ports."""
    cell = tile_cell(tile)
    ports = {
        "S": [("m2", "left", r) for r in cell.rects if r.layer == "m2" and r.net == "S"],
        "D": [("m2", "right", r) for r in cell.rects if r.layer == "m2" and r.net == "D"],
    }
    for net, side in (("S", "left"), ("D", "right")):
        r = ports[net][0][2]
        x = r.x0 + 100 if side == "left" else r.x1 - 100
        cell.labels.append(("m2", x, (r.y0 + r.y1) // 2, net))
    cell.labels.append(("m2", tile.width - 100, tile.gate_y, "G"))
    return cell, ports


def _straps(span: int, width: int, space: int) -> list[tuple[int, int, str]]:
    """An even number of equal S/D straps, no wider than ``width``, filling ``span``."""
    count = -(-(span + space) // (width + space))
    count += count % 2
    count = max(count, 2)
    actual = (span - (count - 1) * space) // count
    actual -= actual % 10
    return [(k * (actual + space), k * (actual + space) + actual, "S" if k % 2 == 0 else "D")
            for k in range(count)]


M3_W, M3_S = 2800, 400
M4_W, M4_S = 6000, 600
M5_W, M5_S = 8000, 1600


@dataclass
class Array:
    tile: Tile
    cols: int
    rows: int
    tile_cell: Cell
    top: Cell                 # everything above the tiles
    ports: dict

    @property
    def width(self):
        return self.cols * self.tile.width

    @property
    def height(self):
        return self.rows * self.tile.height

    @property
    def fingers(self):
        return self.cols * self.rows * self.tile.nf

    def placements(self):
        return [(c * self.tile.width, r * self.tile.height)
                for r in range(self.rows) for c in range(self.cols)]

    def flat(self) -> Cell:
        cell = Cell(width=self.width, height=self.height)
        for ox, oy in self.placements():
            for r in self.tile_cell.rects:
                cell.rects.append(Rect(r.layer, r.x0 + ox, r.y0 + oy, r.x1 + ox, r.y1 + oy, r.net))
            for c in self.tile_cell.cuts:
                cell.cuts.append(CutArray(c.layer, c.x + ox, c.y + oy, c.nx, c.ny, c.net))
        cell.rects += self.top.rects
        cell.cuts += self.top.cuts
        cell.labels = list(self.top.labels)
        return cell


def array(tile: Tile, cols: int, rows: int) -> Array:
    """``cols x rows`` abutted tiles under a met3/met4/met5 strap grid."""
    base = tile_cell(tile)
    width, height = cols * tile.width, rows * tile.height
    top = Cell(width=width, height=height)
    m2 = [r for r in base.rects if r.layer == "m2" and r.net]
    m3 = [Rect("m3", x0, 0, x1, height, net) for x0, x1, net in _straps(width, M3_W, M3_S)]
    m4 = [Rect("m4", 0, y0, width, y1, net) for y0, y1, net in _straps(height, M4_W, M4_S)]
    m5 = [Rect("m5", x0, 0, x1, height, net) for x0, x1, net in _straps(width, M5_W, M5_S)]
    top.rects += m3 + m4 + m5

    for row in range(rows):
        oy = row * tile.height
        for strap in m2:
            # one met2 strap per row: abutting tiles make it continuous
            lower = Rect("m2", 0, strap.y0 + oy, width, strap.y1 + oy, strap.net)
            for upper in m3:
                if upper.net == strap.net:
                    _cross(top, "via2", lower, upper, 90, 90)
    for lower in m3:
        for upper in m4:
            if lower.net == upper.net:
                _cross(top, "via3", lower, upper, 90, 90)
    for lower in m4:
        for upper in m5:
            if lower.net == upper.net:
                _cross(top, "via4", lower, upper, 320, 320)

    # Gate spine: met3 left of the array, fed by each row's met2 gate bar.
    for row in range(rows):
        y = row * tile.height + tile.gate_y
        top.rect("m2", -2200, y - 180, 0, y + 180)
        top.cuts.append(CutArray("via2", -1700, y - 100, 1, 1))
    top.rect("m3", -2100, tile.gate_y - 400, -1100, (rows - 1) * tile.height + tile.gate_y + 400)
    top.labels.append(("m3", -1600, tile.gate_y, "G"))

    ports = {"S": [("m5", "bottom", r) for r in m5 if r.net == "S"],
             "D": [("m5", "top", r) for r in m5 if r.net == "D"]}
    for net, y in (("S", 200), ("D", height - 200)):
        r = ports[net][0][2]
        top.labels.append(("m5", (r.x0 + r.x1) // 2, y, net))
    return Array(tile, cols, rows, base, top, ports)


# --- GDS ----------------------------------------------------------------------


def _fill(db, layout, target, cell: Cell, cut_cells: dict, labels: bool = True) -> None:
    for r in cell.rects:
        if r.layer == "sd":      # solver-only: the diffusion stripe conductor
            continue
        target.shapes(layout.layer(*LAYERS[r.layer])).insert(db.Box(r.x0, r.y0, r.x1, r.y1))
    for cut in cell.cuts:
        child = cut_cells.get(cut.layer)
        if child is None:
            child = cut_cells[cut.layer] = layout.create_cell(f"cut_{cut.layer}")
            child.shapes(layout.layer(*LAYERS[cut.layer])).insert(db.Box(0, 0, cut.size, cut.size))
        target.insert(db.CellInstArray(
            child.cell_index(), db.Trans(db.Vector(cut.x, cut.y)),
            db.Vector(cut.pitch, 0), db.Vector(0, cut.pitch), cut.nx, cut.ny))
    if labels:
        for layer, x, y, text in cell.labels:
            target.shapes(layout.layer(*LABEL_LAYERS[layer])).insert(db.Text(text, x, y))


def write_gds(path, top_name: str, obj) -> None:
    """Write a :class:`Cell` (tile) or an :class:`Array` to ``path``."""
    import klayout.db as db

    layout = db.Layout()
    layout.dbu = 0.001
    top = layout.create_cell(top_name)
    cut_cells: dict = {}
    if isinstance(obj, Array):
        child = layout.create_cell(f"{top_name}_tile")
        _fill(db, layout, child, obj.tile_cell, cut_cells, labels=False)
        for ox, oy in obj.placements():
            top.insert(db.CellInstArray(child.cell_index(), db.Trans(db.Vector(ox, oy))))
        _fill(db, layout, top, obj.top, cut_cells)
    else:
        _fill(db, layout, top, obj, cut_cells)
    options = db.SaveLayoutOptions()
    options.gds2_write_timestamps = False
    layout.write(str(path), options)


# The two switches: 6000 and 2000 fingers of 5 um (30 mm and 10 mm).
NF_TILE = 50
DEVICES = {
    "hs": {"flavor": "pfet", "cols": 6, "rows": 20, "rated_a": 0.250, "reference_card": "XHS"},
    "ls": {"flavor": "nfet", "cols": 4, "rows": 10, "rated_a": 0.2125, "reference_card": "XLS"},
}
