"""Find labels and boxes that collide in the diagrams of a built page.

Typst draws a diagram as SVG with fixed geometry: every label is a group of glyph outlines
and every box is a path, so where things sit can be computed without a browser. This
module reads that SVG and reports five kinds of collision:

  - two labels overlap
  - a label runs over the edge of a box
  - two boxes partly overlap
  - a label or box crosses a dashed phase outline (the phase's own label, set into its
    top or bottom edge, is meant to)
  - a label or box sticks out of the drawing

Sizes are bounding boxes in SVG units (pt). A curve's box is taken from its control
points, which can only make it larger; TrueType glyphs put points at their extremes, so
for text the difference is negligible.
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

TOL = 0.5          # pt of overlap ignored: anti-aliasing, hairline strokes, rounding
MIN_PLATE = 40.0   # pt²: filled shapes smaller than this are arrowheads and dots, not boxes
SVG = "{http://www.w3.org/2000/svg}"
XLINK = "{http://www.w3.org/1999/xlink}href"

Matrix = tuple[float, float, float, float, float, float]
IDENTITY: Matrix = (1, 0, 0, 1, 0, 0)


@dataclass(frozen=True)
class Box:
    x0: float
    y0: float
    x1: float
    y1: float

    def overlap(self, o: "Box") -> bool:
        """They share an area wider and taller than TOL."""
        return min(self.x1, o.x1) - max(self.x0, o.x0) > TOL and min(self.y1, o.y1) - max(self.y0, o.y0) > TOL

    def holds(self, o: "Box") -> bool:
        """`o` lies inside this box, give or take TOL."""
        return (o.x0 >= self.x0 - TOL and o.y0 >= self.y0 - TOL
                and o.x1 <= self.x1 + TOL and o.y1 <= self.y1 + TOL)

    def area(self) -> float:
        return max(0.0, self.x1 - self.x0) * max(0.0, self.y1 - self.y0)


@dataclass(frozen=True)
class Item:
    kind: str   # "label", "box" (a filled shape) or "outline" (a dashed phase box)
    box: Box


_NUM = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_TOKEN = re.compile(rf"[MmLlHhVvCcSsQqTtAaZz]|{_NUM}")
_ARGS = {"M": 2, "L": 2, "T": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "A": 7, "Z": 0}


def path_points(d: str) -> list[tuple[float, float]]:
    """Every end point and control point of an SVG path, in absolute coordinates."""
    tokens = _TOKEN.findall(d)
    points, x, y, start, cmd, i = [], 0.0, 0.0, (0.0, 0.0), "M", 0
    while i < len(tokens):
        if tokens[i].isalpha():
            cmd, i = tokens[i], i + 1
            if cmd in "Zz":
                x, y = start
                continue
        n, rel = _ARGS[cmd.upper()], cmd.islower()
        args = [float(t) for t in tokens[i:i + n]]
        if len(args) < n:
            break
        i += n
        up = cmd.upper()
        if up == "H":
            x = args[0] + (x if rel else 0)
        elif up == "V":
            y = args[0] + (y if rel else 0)
        elif up == "A":  # radii and flags, then the end point: the end point bounds it closely enough
            x, y = (x + args[5], y + args[6]) if rel else (args[5], args[6])
        else:
            pairs = [(args[k], args[k + 1]) for k in range(0, n, 2)]
            for px, py in pairs[:-1]:
                points.append((x + px, y + py) if rel else (px, py))
            ex, ey = pairs[-1]
            x, y = (x + ex, y + ey) if rel else (ex, ey)
        points.append((x, y))
        if up == "M":
            start = (x, y)
            cmd = "l" if rel else "L"  # more pairs after a moveto are linetos
    return points


def parse_transform(text: str | None) -> Matrix:
    m = IDENTITY
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", text or ""):
        v = [float(a) for a in re.findall(_NUM, args)]
        if name == "translate":
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale":
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "matrix" and len(v) == 6:
            t = tuple(v)
        else:
            raise ValueError(f"unsupported SVG transform {name}()")
        m = multiply(m, t)
    return m


def multiply(m: Matrix, n: Matrix) -> Matrix:
    a, b, c, d, e, f = m
    p, q, r, s, t, u = n
    return (a * p + c * q, b * p + d * q, a * r + c * s, b * r + d * s, a * t + c * u + e, b * t + d * u + f)


def bounds(points: list[tuple[float, float]], m: Matrix) -> Box | None:
    if not points:
        return None
    a, b, c, d, e, f = m
    xs = [a * x + c * y + e for x, y in points]
    ys = [b * x + d * y + f for x, y in points]
    return Box(min(xs), min(ys), max(xs), max(ys))


def items(svg: str) -> tuple[Box, list[Item]]:
    """The drawing's own box (its viewBox) and every label, box and phase outline in it."""
    root = ET.fromstring(svg)
    vb = [float(v) for v in re.findall(_NUM, root.get("viewBox", ""))]
    frame = Box(vb[0], vb[1], vb[0] + vb[2], vb[1] + vb[3]) if len(vb) == 4 else Box(0, 0, 0, 0)
    glyphs = {s.get("id"): [p for path in s.iter(f"{SVG}path") for p in path_points(path.get("d", ""))]
              for s in root.iter(f"{SVG}symbol")}
    found: list[Item] = []

    def walk(el: ET.Element, m: Matrix) -> None:
        m = multiply(m, parse_transform(el.get("transform")))
        uses = [u for u in el if u.tag == f"{SVG}use"]
        if uses:  # one run of text: its glyphs, each placed at (x, y)
            pts = [(float(u.get("x", 0)) + gx, float(u.get("y", 0)) + gy)
                   for u in uses for gx, gy in glyphs.get((u.get(XLINK) or "").lstrip("#"), [])]
            box = bounds(pts, m)
            if box:
                found.append(Item("label", box))
        for child in el:
            if child.tag == f"{SVG}path":
                path(child, multiply(m, parse_transform(child.get("transform"))))
            elif child.tag == f"{SVG}g":
                walk(child, m)

    def path(el: ET.Element, m: Matrix) -> None:
        d = el.get("d", "")
        box = bounds(path_points(d), m)
        closed = "z" in d.lower()
        if box is None or not closed:
            return  # edges and their lines may cross anything
        fill, stroke = el.get("fill", "black"), el.get("stroke")
        if fill != "none" and box.area() >= MIN_PLATE:
            found.append(Item("box", box))
        elif fill == "none" and stroke and el.get("stroke-dasharray"):
            found.append(Item("outline", box))

    for child in root:
        if child.tag == f"{SVG}g":
            walk(child, IDENTITY)
        elif child.tag == f"{SVG}path":
            path(child, parse_transform(child.get("transform")))
    return frame, found


def _crosses(outline: Box, b: Box) -> bool:
    """`b` straddles the outline's border: partly inside it and partly out."""
    return outline.overlap(b) and not outline.holds(b)


CORNER = 7.0  # pt: a phase outline's corner radius (`corner-radius: 7pt` in typlore-diagram.typ)
INSET = 9.0   # pt: a phase label starts this far in from its outline (`place(left, dx: 9pt)` there)


def _legend(outline: Box, b: Box) -> bool:
    """Where a phase's own label goes: centred on the outline's top or bottom edge, starting INSET
    in from its left side, and ending before its right corner. The kit puts it exactly there, so
    a plate off that place by more than TOL is some other label lying across the outline, and a
    label too long for its phase runs out of it and is reported."""
    mid = (b.y0 + b.y1) / 2
    on_edge = abs(mid - outline.y0) <= TOL or abs(mid - outline.y1) <= TOL
    return on_edge and abs(b.x0 - (outline.x0 + INSET)) <= TOL and b.x1 <= outline.x1 - CORNER + TOL


PAD = 11.0  # pt: a filled shape that pads its text by less than this, both ways, is the text's backing


def _backing(plate: Box, labels: list[Box]) -> bool:
    """The plate is a label's own background (an edge label, a phase label, a step number),
    not a box: it wraps its text tightly. A box pads its label by its inset on every side."""
    held = [t for t in labels if plate.holds(t)]
    if not held:
        return False
    width = max(t.x1 for t in held) - min(t.x0 for t in held)
    height = max(t.y1 for t in held) - min(t.y0 for t in held)
    return (plate.x1 - plate.x0) - width < PAD and (plate.y1 - plate.y0) - height < PAD


def collisions(svg: str) -> list[tuple[str, Box]]:
    """Each collision in one diagram: what collides, and where.

    A label with its own background is checked through that background, which is a little
    larger than the text; other labels are checked as text.
    """
    frame, found = items(svg)
    labels = [i.box for i in found if i.kind == "label"]
    plates = [i.box for i in found if i.kind == "box"]
    outlines = [i.box for i in found if i.kind == "outline"]
    backings = [p for p in plates if _backing(p, labels)]
    bare = [t for t in labels if not any(p.holds(t) for p in backings)]
    loose = [t for t in bare if not any(p.holds(t) for p in plates)]   # text in no box at all
    # Each outline's own label: the one plate in its place, and in no other outline's place.
    # Two candidates for one outline, or one for two outlines, and no one's label is known.
    own: dict[Box, Box] = {}
    for o in outlines:
        mine = [p for p in backings if _legend(o, p)]
        if len(mine) == 1 and [q for q in outlines if _legend(q, mine[0])] == [o]:
            own[o] = mine[0]

    def name(b: Box) -> str:
        return "a box" if b in plates and b not in backings else "a label"

    def owner(t: Box) -> Box | None:
        """The box a label sits in. When that box collides, the box is reported, not its label."""
        return min((p for p in plates if p.holds(t)), key=Box.area, default=None)

    out: list[tuple[str, Box]] = []
    for n, a in enumerate(bare):
        for b in bare[n + 1:]:
            if a.overlap(b) and owner(a) == owner(b):
                out.append(("two labels overlap", a))
        home = owner(a)
        for p in plates:
            if p.overlap(a) and not p.holds(a) and not (home and home.overlap(p)):
                out.append(("a label runs over the edge of a box", a))
    for n, a in enumerate(plates):
        for b in plates[n + 1:]:
            if a.overlap(b) and not a.holds(b) and not b.holds(a):
                pair = sorted([name(a), name(b)])
                what = {("a box", "a box"): "two boxes overlap", ("a label", "a label"): "two labels overlap"}
                out.append((what.get(tuple(pair), "a label overlaps a box"), a if a in backings else b))
    for o in outlines:   # a phase's own label may sit on its outline, and only on its own
        for b in plates + loose:
            if _crosses(o, b) and own.get(o) != b:
                out.append((f"{name(b)} crosses a phase outline", b))
    for b in plates + loose:
        if not frame.holds(b):
            out.append((f"{name(b)} sticks out of the drawing", b))
    return out


def where(b: Box, frame: Box) -> str:
    """A position a reader can find: "38% across, 12% down"."""
    w, h = max(frame.x1 - frame.x0, 1e-9), max(frame.y1 - frame.y0, 1e-9)
    cx, cy = ((b.x0 + b.x1) / 2 - frame.x0) / w, ((b.y0 + b.y1) / 2 - frame.y0) / h
    return f"{round(100 * cx)}% across, {round(100 * cy)}% down"


_FIGURE = re.compile(r"<figure\b.*?</figure>", re.S)
_SVG_RE = re.compile(r"<svg\b.*?</svg>", re.S)
_CAPTION = re.compile(r"<figcaption\b[^>]*>(.*?)</figcaption>", re.S)


def page_collisions(page_html: str) -> list[str]:
    """One line per collision in a page's diagrams, naming each diagram by its caption.

    A comparison draws one diagram once per case, so a collision is reported once.
    An SVG that isn't well-formed XML (not one Typst drew) is skipped.
    """
    lines: list[str] = []
    for n, svg in enumerate(_SVG_RE.findall(page_html), 1):
        try:
            frame, _ = items(svg)
            found = collisions(svg)
        except (ET.ParseError, ValueError):
            continue
        name = _caption_of(page_html, svg) or f"diagram {n}"
        for what, box in found:
            line = f"{name}: {what} at {where(box, frame)}"
            if line not in lines:
                lines.append(line)
    return lines


def _caption_of(page_html: str, svg: str) -> str | None:
    for fig in _FIGURE.findall(page_html):
        if svg in fig:
            cap = _CAPTION.search(fig)
            if cap:
                text = " ".join(html.unescape(re.sub(r"<[^>]+>", "", cap.group(1))).split())
                return f'"{text[:47]}…"' if len(text) > 48 else f'"{text}"'
    return None
