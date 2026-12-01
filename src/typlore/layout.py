"""Find labels and boxes that collide in the diagrams of a built page.

Typst draws a diagram as SVG with fixed geometry: every label is a group of glyph outlines
and every box is a path, so where things sit can be computed without a browser. The kit
paints each element of a drawing in colours of its own and maps them in the drawing's
data-tl-key-map (typlore-keys.typ), so this module knows what each shape is: a node's box,
the plate under an edge's label, a phase's outline. It reports:

  - two labels overlap, a label overlaps a box, or two boxes overlap
  - a label runs over the edge of its box, or of the plate under it
  - a label or box crosses a dashed phase outline (the phase's own label, set into its
    top or bottom edge, is meant to)
  - a label or box sticks out of the drawing

A drawing with no map (drawn by hand, with concept-figure), or with a map that isn't one the kit
writes, is checked for its text only: text that overlaps other text, or sticks out of the drawing.

Sizes are bounding boxes in SVG units (pt), read with svgelements: exact for curves and
arcs, with every transform applied.
"""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from svgelements import SVG, Close, Group, Path, Use

from typlore.built_page import Drawing, drawings

TOL = 0.5      # pt of overlap ignored: anti-aliasing, hairline strokes, rounding
CORNER = 7.0   # pt: a phase outline's corner radius (`corner-radius: 7pt` in typlore-diagram.typ)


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
class _Item:
    kind: str                   # "text" (one run of glyphs) or "shape" (a closed path)
    box: Box
    fill: str | None            # its colour, "#rrggbb", or None when it has none
    stroke: str | None = None


def _colour(value: str | None) -> str | None:
    return None if value in (None, "none") else value.lower()


# Typst sizes the drawing in em in `style`, which svgelements can't resolve, and gives `width` and
# `height` in pt; without them the drawing is measured in its viewBox units, which are pt, from the
# viewBox's corner: svgelements moves everything by the viewBox's origin (Typst writes 0 0).
_SIZE = re.compile(r'\s(?:style|width|height)="[^"]*"')


def _items(svg: str) -> tuple[Box, list[_Item]]:
    """The drawing's own box (its viewBox, from 0 0), and every run of text and closed shape in it."""
    end = svg.index(">")
    doc = SVG.parse(io.StringIO(_SIZE.sub("", svg[:end]) + svg[end:]))
    vb = doc.viewbox
    if vb is not None and not all(isinstance(v, (int, float)) for v in (vb.width, vb.height)):
        raise ValueError("the viewBox's width or height is not a number")
    frame = Box(0, 0, vb.width, vb.height) if vb is not None else Box(0, 0, 0, 0)
    found: list[_Item] = []

    def walk(group: Group) -> None:
        uses = [u for u in group if isinstance(u, Use)]
        glyphs = [b for u in uses if (b := u.bbox()) is not None]
        if glyphs:  # one run of text: the glyphs it places, in one colour
            found.append(_Item("text", Box(min(b[0] for b in glyphs), min(b[1] for b in glyphs),
                                           max(b[2] for b in glyphs), max(b[3] for b in glyphs)),
                               _colour(uses[0].values.get("fill", "black"))))
        for child in group:
            if isinstance(child, Group):
                walk(child)
            elif isinstance(child, Path):
                shape(child)

    def shape(path: Path) -> None:
        b = path.bbox(with_stroke=False)
        if b is None or not any(isinstance(s, Close) for s in path):
            return  # edges and their lines may cross anything
        found.append(_Item("shape", Box(*b), _colour(path.values.get("fill", "black")),
                           _colour(path.values.get("stroke"))))

    walk(doc)
    return frame, found


def _crosses(outline: Box, b: Box) -> bool:
    """`b` straddles the outline's border: partly inside it and partly out."""
    return outline.overlap(b) and not outline.holds(b)


@dataclass(frozen=True)
class _Part:
    """A label or box that may collide with another: what it is, where, and whose."""
    what: str     # "a label" or "a box"
    box: Box
    owner: int    # its element, by place in the map's list


def _fits(key_map: object) -> bool:
    """`key_map` has the shape typlore-keys.typ writes: {"elements": [[kind, name], ...],
    "keys": {colour: [element index, role], ...}}, every index naming an element."""
    if not isinstance(key_map, dict):
        return False
    elements, keys = key_map.get("elements"), key_map.get("keys")
    return (isinstance(elements, list) and isinstance(keys, dict)
            and all(isinstance(e, list) and len(e) == 2 and all(isinstance(s, str) for s in e) for e in elements)
            and all(isinstance(v, list) and len(v) == 2 and type(v[0]) is int and 0 <= v[0] < len(elements)
                    and isinstance(v[1], str) for v in keys.values()))


@dataclass(frozen=True)
class Element:
    """One element of a keyed drawing, measured: what its key map calls it, and where each
    thing it painted sits."""
    kind: str                       # "node", "edge", "phase", "participant" or "message"
    name: str                       # "fetch", "fetch → cache", "Prepare"
    box: Box | None = None          # a node's or participant's box: the largest shape in its fill
    plate: Box | None = None        # the plate under an edge's, message's or phase's label: the largest
    outline: Box | None = None      # a phase's dashed outline
    text: tuple[Box, ...] = ()      # each run of its text, and each step-number badge


@dataclass(frozen=True)
class Measured:
    """A drawing as the layout check sees it: its elements, and where each sits."""
    frame: Box                      # the drawing's own box: its viewBox, from 0 0
    elements: tuple[Element, ...]   # in the key map's order; none without a map the kit wrote
    loose: tuple[Box, ...]          # each run of text in no element's colour: drawn by hand, or styled apart


def _larger(a: Box | None, b: Box) -> Box:
    return b if a is None or a.area() < b.area() else a


def measure(drawing: Drawing) -> Measured:
    """Read a drawing into its elements, by the colours its key map names. An arrowhead, a line
    and a shape in no element's colour belong to no element. A map that isn't one
    typlore-keys.typ writes is ignored: the drawing is read as one with no map.

    Raises ET.ParseError, ValueError, LookupError, TypeError or RecursionError for an SVG that
    can't be measured (not one Typst drew): one that isn't well-formed XML, whose viewBox or
    transforms are junk, or whose <use> refers back to itself."""
    frame, found = _items(drawing.svg)
    listed, keys = (drawing.key_map["elements"], drawing.key_map["keys"]) if _fits(drawing.key_map) else ([], {})
    box: dict[int, Box] = {}
    plate: dict[int, Box] = {}
    outline: dict[int, Box] = {}
    text: dict[int, list[Box]] = {}
    loose: list[Box] = []
    for it in found:
        owner, role = keys.get(it.fill or "", (None, None))
        if it.kind == "text" and owner is None:
            loose.append(it.box)
        elif it.kind == "text" or role == "badge":
            text.setdefault(owner, []).append(it.box)
        elif role == "fill":
            box[owner] = _larger(box.get(owner), it.box)
        elif role == "plate":
            plate[owner] = _larger(plate.get(owner), it.box)
        elif it.fill is None and it.stroke in keys and listed[keys[it.stroke][0]][0] == "phase":
            outline[keys[it.stroke][0]] = it.box
    return Measured(frame, tuple(Element(kind, name, box.get(n), plate.get(n), outline.get(n), tuple(text.get(n, ())))
                                 for n, (kind, name) in enumerate(listed)), tuple(loose))


# The kinds of collision, and what to change in the page to clear each one.
OVERRUN, OVERLAP, CROSSING, OUTSIDE, LOOSE = "overrun", "overlap", "crossing", "outside", "loose"
_FIX = {
    OVERRUN: "write the label as plain text, or shorten it",
    OVERLAP: "widen the diagram's `spacing:` or shorten the label",
    CROSSING: "widen the diagram's `spacing:` or shorten the label",
    OUTSIDE: "shorten the label",
    LOOSE: "write the label as plain text, or move or shorten hand-drawn text",
}


@dataclass(frozen=True)
class Collision:
    """One collision in a drawing on a built page."""
    drawing: str                    # how the page names the drawing: `diagram "<its caption>"`, or `diagram 2`
    kind: str                       # OVERRUN, OVERLAP, CROSSING, OUTSIDE or LOOSE
    what: str                       # "a label overlaps a box"
    where: str                      # a position a reader can find: "38% across, 12% down"
    elements: tuple[str, ...] = ()  # "node fetch", "edge fetch → cache"; none for LOOSE

    @property
    def fix(self) -> str:
        """What to change in the page to clear it."""
        return _FIX[self.kind]

    @property
    def message(self) -> str:
        """The check's warning: the collision, then its fix."""
        who = f" ({', '.join(self.elements)})" if self.elements else ""
        return f"{self.drawing}: {self.what} at {self.where}{who}; {self.fix}"


def collisions(m: Measured, drawing: str) -> list[Collision]:
    """Each collision in one measured drawing, which the page calls `drawing`, in the order of
    its elements."""
    names = [f"{e.kind} {e.name}" for e in m.elements]
    # an element's box, or the plate under its label; a label with neither is checked as it is
    bodies = {n: _Part("a box" if e.box else "a label", e.box or e.plate, n)
              for n, e in enumerate(m.elements) if e.box or e.plate}
    out: list[Collision] = []

    def add(kind: str, what: str, box: Box, who: list[str]) -> None:
        out.append(Collision(drawing, kind, what, _where(box, m.frame), tuple(who)))

    parts = list(bodies.values())
    for n, e in enumerate(m.elements):
        for box in e.text:
            if n not in bodies:
                parts.append(_Part("a label", box, n))
            elif not bodies[n].box.holds(box):
                add(OVERRUN, "a label runs over the edge of a box", box, [names[n]])
    for n, a in enumerate(parts):
        for b in parts[n + 1:]:
            if a.owner != b.owner and a.box.overlap(b.box):
                first, other = (b, a) if b.what == "a label" != a.what else (a, b)   # a label before a box
                what = ("a label overlaps a box" if a.what != b.what
                        else "two boxes overlap" if a.what == "a box" else "two labels overlap")
                add(OVERLAP, what, first.box, [names[first.owner], names[other.owner]])
    for phase, e in enumerate(m.elements):   # a phase's own label may sit on its outline, before its right corner
        for p in parts if e.outline else ():
            if _crosses(e.outline, p.box) and not (p.owner == phase and p.box.x1 <= e.outline.x1 - CORNER + TOL):
                who = list(dict.fromkeys([names[p.owner], names[phase]]))
                add(CROSSING, f"{p.what} crosses a phase outline", p.box, who)
    for p in parts:
        if not m.frame.holds(p.box):
            add(OUTSIDE, f"{p.what} sticks out of the drawing", p.box, [names[p.owner]])
    for n, a in enumerate(m.loose):
        for b in m.loose[n + 1:]:
            if a.overlap(b):
                add(LOOSE, "two labels overlap", a, [])
        if not m.frame.holds(a):
            add(LOOSE, "a label sticks out of the drawing", a, [])
    return out


def _where(b: Box, frame: Box) -> str:
    """A position a reader can find: "38% across, 12% down"."""
    w, h = max(frame.x1 - frame.x0, 1e-9), max(frame.y1 - frame.y0, 1e-9)
    cx, cy = ((b.x0 + b.x1) / 2 - frame.x0) / w, ((b.y0 + b.y1) / 2 - frame.y0) / h
    return f"{round(100 * cx)}% across, {round(100 * cy)}% down"


def page_collisions(page_html: str) -> list[Collision]:
    """Each collision in a page's diagrams, once, naming each diagram by its caption and the
    elements involved by their map.

    A drawing that repeats on the page (a comparison draws one once per case) is named by the
    first caption it has, so a collision is reported once.
    An SVG that can't be measured (not one Typst drew) is skipped: one that isn't well-formed XML,
    whose viewBox or transforms are junk, or whose <use> refers back to itself. A map that isn't
    one typlore-keys.typ writes is ignored: the drawing is checked as one with no map.
    """
    drawn = drawings(page_html)
    captions: dict[str, str] = {}
    for d in drawn:
        if d.caption is not None:
            captions.setdefault(d.svg, d.caption)
    out: list[Collision] = []
    for n, d in enumerate(drawn, 1):
        try:
            found = collisions(measure(d), f"diagram {_name(captions.get(d.svg)) or n}")
        except (ET.ParseError, ValueError, LookupError, TypeError, RecursionError):
            continue
        for c in found:
            if c not in out:
                out.append(c)
    return out


def _name(caption: str | None) -> str | None:
    """A caption as the check quotes it, cut to 48 characters."""
    if caption is None:
        return None
    return f'"{caption[:47]}…"' if len(caption) > 48 else f'"{caption}"'
