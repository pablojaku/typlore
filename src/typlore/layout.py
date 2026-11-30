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

Sizes are bounding boxes in SVG units (pt), read with svgelements: exact for curves and
arcs, with every transform applied.
"""
from __future__ import annotations

import html
import io
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from svgelements import SVG, Close, Group, Path, Use

TOL = 0.5          # pt of overlap ignored: anti-aliasing, hairline strokes, rounding
MIN_PLATE = 40.0   # pt²: filled shapes smaller than this are arrowheads and dots, not boxes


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


# Typst sizes the drawing in em in `style`, which svgelements can't resolve, and gives `width` and
# `height` in pt; without them the drawing is measured in its viewBox units, which are pt, from the
# viewBox's corner: svgelements moves everything by the viewBox's origin (Typst writes 0 0).
_SIZE = re.compile(r'\s(?:style|width|height)="[^"]*"')


def items(svg: str) -> tuple[Box, list[Item]]:
    """The drawing's own box (its viewBox, from 0 0) and every label, box and phase outline in it."""
    end = svg.index(">")
    doc = SVG.parse(io.StringIO(_SIZE.sub("", svg[:end]) + svg[end:]))
    vb = doc.viewbox
    frame = Box(0, 0, vb.width, vb.height) if vb is not None else Box(0, 0, 0, 0)
    found: list[Item] = []

    def walk(group: Group) -> None:
        glyphs = [b for u in group if isinstance(u, Use) and (b := u.bbox()) is not None]
        if glyphs:  # one run of text: the glyphs it places
            found.append(Item("label", Box(min(b[0] for b in glyphs), min(b[1] for b in glyphs),
                                           max(b[2] for b in glyphs), max(b[3] for b in glyphs))))
        for child in group:
            if isinstance(child, Group):
                walk(child)
            elif isinstance(child, Path):
                shape(child)

    def shape(path: Path) -> None:
        b = path.bbox(with_stroke=False)
        if b is None or not any(isinstance(s, Close) for s in path):
            return  # edges and their lines may cross anything
        box = Box(*b)
        fill, stroke = path.values.get("fill", "black"), path.values.get("stroke")
        if fill != "none" and box.area() >= MIN_PLATE:
            found.append(Item("box", box))
        elif fill == "none" and stroke and path.values.get("stroke-dasharray"):
            found.append(Item("outline", box))

    walk(doc)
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
    """Each collision in one diagram: what collides, and where."""
    return _collide(*items(svg))


def _collide(frame: Box, found: list[Item]) -> list[tuple[str, Box]]:
    """The collisions among a drawing's items (from items()).

    A label with its own background is checked through that background, which is a little
    larger than the text; other labels are checked as text.
    """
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
    An SVG that can't be measured (not one Typst drew) is skipped: one that isn't well-formed XML,
    whose viewBox or transforms are junk, or whose <use> refers back to itself.
    """
    lines: list[str] = []
    for n, svg in enumerate(_SVG_RE.findall(page_html), 1):
        try:
            frame, drawn = items(svg)
            found = _collide(frame, drawn)
        except (ET.ParseError, ValueError, LookupError, TypeError, RecursionError):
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
