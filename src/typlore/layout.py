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

import html
import io
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from svgelements import SVG, Close, Group, Path, Use

TOL = 0.5      # pt of overlap ignored: anti-aliasing, hairline strokes, rounding
CORNER = 7.0   # pt: a phase outline's corner radius (`corner-radius: 7pt` in typlore-diagram.typ)
KEY_MAP = "data-tl-key-map"   # a drawing's map of its colours (typlore-keys.typ)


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


def items(svg: str) -> tuple[Box, list[Item]]:
    """The drawing's own box (its viewBox, from 0 0), and every run of text and closed shape in it."""
    end = svg.index(">")
    doc = SVG.parse(io.StringIO(_SIZE.sub("", svg[:end]) + svg[end:]))
    vb = doc.viewbox
    frame = Box(0, 0, vb.width, vb.height) if vb is not None else Box(0, 0, 0, 0)
    found: list[Item] = []

    def walk(group: Group) -> None:
        uses = [u for u in group if isinstance(u, Use)]
        glyphs = [b for u in uses if (b := u.bbox()) is not None]
        if glyphs:  # one run of text: the glyphs it places, in one colour
            found.append(Item("text", Box(min(b[0] for b in glyphs), min(b[1] for b in glyphs),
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
        found.append(Item("shape", Box(*b), _colour(path.values.get("fill", "black")),
                          _colour(path.values.get("stroke"))))

    walk(doc)
    return frame, found


def _crosses(outline: Box, b: Box) -> bool:
    """`b` straddles the outline's border: partly inside it and partly out."""
    return outline.overlap(b) and not outline.holds(b)


@dataclass(frozen=True)
class Part:
    """A label or box that may collide with another: what it is, where, and whose."""
    what: str     # "a label" or "a box"
    box: Box
    owner: int    # its element, by place in the map's list


def collisions(svg: str, key_map: dict | None = None) -> list[tuple[str, Box, list[str]]]:
    """Each collision in one diagram: what collides, where, and the elements involved
    ("node fetch", "edge fetch → cache"). `key_map` is the drawing's data-tl-key-map."""
    return _collide(*items(svg), key_map)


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


def _collide(frame: Box, found: list[Item], key_map: object) -> list[tuple[str, Box, list[str]]]:
    if not _fits(key_map):
        key_map = {}   # checked as a drawing with no map
    elements = key_map.get("elements", [])
    names = [f"{kind} {name}" for kind, name in elements]
    keys = key_map.get("keys", {})
    bodies: dict[int, Part] = {}          # an element's box, or the plate under its label
    texts: list[tuple[int, Box]] = []     # each element's text and step numbers
    outlines: dict[int, Box] = {}         # each phase's outline
    loose: list[Box] = []                 # text in no element's colour: drawn by hand, or styled apart
    for it in found:
        owner, role = keys.get(it.fill or "", (None, None))
        if it.kind == "text" and owner is None:
            loose.append(it.box)
        elif it.kind == "text" or role == "badge":
            texts.append((owner, it.box))
        elif role in ("fill", "plate") and (owner not in bodies or bodies[owner].box.area() < it.box.area()):
            bodies[owner] = Part("a box" if role == "fill" else "a label", it.box, owner)
        elif it.fill is None and it.stroke in keys and elements[keys[it.stroke][0]][0] == "phase":
            outlines[keys[it.stroke][0]] = it.box

    out: list[tuple[str, Box, list[str]]] = []
    parts = list(bodies.values())
    for owner, box in texts:   # a label stays in its box, or on its plate; one with neither is checked as it is
        if owner not in bodies:
            parts.append(Part("a label", box, owner))
        elif not bodies[owner].box.holds(box):
            out.append(("a label runs over the edge of a box", box, [names[owner]]))
    for n, a in enumerate(parts):
        for b in parts[n + 1:]:
            if a.owner != b.owner and a.box.overlap(b.box):
                first, other = (b, a) if b.what == "a label" != a.what else (a, b)   # a label before a box
                what = ("a label overlaps a box" if a.what != b.what
                        else "two boxes overlap" if a.what == "a box" else "two labels overlap")
                out.append((what, first.box, [names[first.owner], names[other.owner]]))
    for phase, o in outlines.items():   # a phase's own label may sit on its outline, before its right corner
        for p in parts:
            if _crosses(o, p.box) and not (p.owner == phase and p.box.x1 <= o.x1 - CORNER + TOL):
                who = list(dict.fromkeys([names[p.owner], names[phase]]))
                out.append((f"{p.what} crosses a phase outline", p.box, who))
    for p in parts:
        if not frame.holds(p.box):
            out.append((f"{p.what} sticks out of the drawing", p.box, [names[p.owner]]))
    for n, a in enumerate(loose):
        out += [("two labels overlap", a, []) for b in loose[n + 1:] if a.overlap(b)]
        if not frame.holds(a):
            out.append(("a label sticks out of the drawing", a, []))
    return out


def where(b: Box, frame: Box) -> str:
    """A position a reader can find: "38% across, 12% down"."""
    w, h = max(frame.x1 - frame.x0, 1e-9), max(frame.y1 - frame.y0, 1e-9)
    cx, cy = ((b.x0 + b.x1) / 2 - frame.x0) / w, ((b.y0 + b.y1) / 2 - frame.y0) / h
    return f"{round(100 * cx)}% across, {round(100 * cy)}% down"


_FIGURE = re.compile(r"<figure\b.*?</figure>", re.S)
_SVG_RE = re.compile(r"<svg\b.*?</svg>", re.S)
_DRAWING = re.compile(rf'<div class="tl-drawing"[^>]*?{KEY_MAP}="([^"]*)"[^>]*>\s*(?=<svg\b)')
_CAPTION = re.compile(r"<figcaption\b[^>]*>(.*?)</figcaption>", re.S)


def _read_map(attr: str | None) -> object:
    """A drawing's data-tl-key-map, read; {} when it has none, or one that isn't JSON."""
    try:
        return json.loads(html.unescape(attr)) if attr is not None else {}
    except ValueError:
        return {}


def page_collisions(page_html: str) -> list[str]:
    """One line per collision in a page's diagrams, naming each diagram by its caption and
    the elements involved by their map.

    A comparison draws one diagram once per case, so a collision is reported once.
    An SVG that can't be measured (not one Typst drew) is skipped: one that isn't well-formed XML,
    whose viewBox or transforms are junk, or whose <use> refers back to itself. A map that isn't
    one typlore-keys.typ writes is ignored: the drawing is checked as one with no map.
    """
    maps = {m.end(): m.group(1) for m in _DRAWING.finditer(page_html)}   # by where its SVG starts
    lines: list[str] = []
    for n, m in enumerate(_SVG_RE.finditer(page_html), 1):
        svg = m.group(0)
        try:
            frame, drawn = items(svg)
            found = _collide(frame, drawn, _read_map(maps.get(m.start())))
        except (ET.ParseError, ValueError, LookupError, TypeError, RecursionError):
            continue
        name = _caption_of(page_html, svg) or f"diagram {n}"
        for what, box, who in found:
            line = f"{name}: {what} at {where(box, frame)}" + (f" ({', '.join(who)})" if who else "")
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
