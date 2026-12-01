"""Tests for the diagram layout check (src/typlore/layout.py): labels and boxes that collide."""

import html
import json
import re
import unittest
from pathlib import Path

from helpers import build, captured, drawings, make_repo, make_wiki, page, temp_dir
from typlore.run import main as check
from typlore.layout import Box, collisions, items, page_collisions

GLYPH = '<symbol id="g" overflow="visible"><path d="M 0 0m 0 0h 5v 7h -5Z"/></symbol>'


def svg(*body: str, w: float = 200, h: float = 100) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {w} {h}"><defs>{GLYPH}</defs><g>{"".join(body)}</g></svg>')


def text(x: float, top: float, n: int = 4, fill: str = "#000000") -> str:
    """A run of n glyphs, each 5 wide and 7 tall, set the way Typst sets text (y flipped, a fill
    on each glyph). It covers x to x + 6n - 1, and top to top + 7."""
    uses = "".join(f'<use xlink:href="#g" x="{6 * i}" y="0" fill="{fill}"/>' for i in range(n))
    return f'<g transform="matrix(1 0 0 -1 {x} {top + 7})">{uses}</g>'


def rect(x: float, y: float, w: float, h: float, fill: str = "none", stroke: str = "#9aa5b1") -> str:
    dash = ' stroke-dasharray="3 3"' if fill == "none" else ""
    return f'<path fill="{fill}" stroke="{stroke}"{dash} transform="translate({x} {y})" d="M 0 0h {w}v {h}h -{w}Z"/>'


class Drawing:
    """A drawing written by hand the way the kit draws: each element paints colours of its own,
    and the map names them (what typlore-keys.typ writes in data-tl-key-map)."""

    def __init__(self, w: float = 200, h: float = 100):
        self.w, self.h, self.body, self.elements, self.keys = w, h, [], [], {}

    def element(self, kind: str, name: str) -> int:
        self.elements.append([kind, name])
        return len(self.elements) - 1

    def paint(self, owner: int, role: str) -> str:
        colour = f"#{len(self.keys) + 1:06x}"
        self.keys[colour] = [owner, role]
        return colour

    def node(self, x: float, y: float, n: int = 4, name: str = "a", width: float | None = None) -> "Drawing":
        """A box with its label inside, padded 7 on every side like the kit's nodes."""
        el = self.element("node", name)
        self.body += [rect(x, y, width or 6 * n - 1 + 14, 21, fill=self.paint(el, "fill")),
                      text(x + 7, y + 7, n, fill=self.paint(el, "ink"))]
        return self

    def tag(self, x: float, y: float, n: int = 4, kind: str = "edge", name: str = "a → b", drop: float = 1) -> "Drawing":
        """A label on its own plate, 9 tall: an edge's, or with kind="phase" a phase's.
        drop: how far below the plate's top the text starts (1 centres it)."""
        el = self.element(kind, name) if kind == "edge" else self.elements.index([kind, name])
        self.body += [rect(x, y, 6 * n - 1 + 4, 9, fill=self.paint(el, "plate")),
                      text(x + 2, y + drop, n, fill=self.paint(el, "ink"))]
        return self

    def phase(self, x: float, y: float, w: float, h: float, name: str = "Prepare") -> "Drawing":
        """A phase's dashed outline. Its own label: tag(..., kind="phase", name=name)."""
        el = self.element("phase", name)
        self.body.append(rect(x, y, w, h, stroke=self.paint(el, "line")))
        return self

    def add(self, *body: str) -> "Drawing":
        """Anything in no element's colours: text or shapes drawn by hand."""
        self.body += body
        return self

    def collisions(self) -> list[tuple[str, Box, list[str]]]:
        return collisions(svg(*self.body, w=self.w, h=self.h), {"elements": self.elements, "keys": self.keys})

    def found(self) -> list[str]:
        return [what for what, _, _ in self.collisions()]


class Geometry(unittest.TestCase):
    def test_boxes_are_exact_for_curves_and_arcs_and_follow_every_transform(self):
        arch = '<path fill="#dbeafe" d="M 0 50 C 0 -10 60 -10 60 50 Z"/>'    # control points at y -10, top at 5
        dome = '<path fill="#dbeafe" transform="translate(100 20)" d="M 0 0 A 10 10 0 0 1 20 0 Z"/>'
        lean = '<path fill="none" stroke="#9AA5B1" transform="translate(150 60) skewX(45)" d="M 0 0h 10v 10h -10Z"/>'
        frame, found = items(svg(arch, dome, lean, text(10, 70, fill="#1F2933")))
        got = [(i.kind, tuple(round(v, 3) for v in (i.box.x0, i.box.y0, i.box.x1, i.box.y1)), i.fill, i.stroke)
               for i in found]
        self.assertEqual(frame, Box(0, 0, 200, 100))
        self.assertEqual(got, [("shape", (0, 5, 60, 50), "#dbeafe", None), ("shape", (100, 10, 120, 20), "#dbeafe", None),
                               ("shape", (150, 60, 170, 70), None, "#9aa5b1"), ("text", (10, 70, 33, 77), "#1f2933", None)])

    def test_a_view_box_that_starts_off_zero_is_measured_from_its_own_corner(self):
        # svgelements moves everything by the viewBox's origin, so the frame starts at 0 0 too
        drawing = Drawing().node(30, 20)
        shifted = svg(*drawing.body).replace('viewBox="0 0 200 100"', 'viewBox="20 10 200 100"')
        frame, found = items(shifted)
        self.assertEqual(frame, Box(0, 0, 200, 100))
        self.assertEqual(found[0].box, Box(10, 10, 47, 31))
        self.assertEqual(collisions(shifted, {"elements": drawing.elements, "keys": drawing.keys}), [])


class Collisions(unittest.TestCase):
    def test_labels_inside_their_boxes_and_apart_collide_with_nothing(self):
        self.assertEqual(Drawing().node(10, 10).node(80, 10, name="b").tag(52, 2, 3).found(), [])

    def test_an_edge_label_wider_than_the_gap_overlaps_both_boxes_and_names_them(self):
        # boxes end at x=47 and start at x=60; the label spans 45 to 72
        found = Drawing().node(10, 10).node(60, 10, name="b").tag(45, 2).collisions()
        self.assertEqual([(what, who) for what, _, who in found],
                         [("a label overlaps a box", ["edge a → b", "node a"]),
                          ("a label overlaps a box", ["edge a → b", "node b"])])

    def test_labels_that_overlap_and_boxes_that_overlap_are_reported(self):
        self.assertEqual(Drawing().tag(10, 10).tag(25, 12, name="b → c").found(), ["two labels overlap"])
        self.assertEqual(Drawing().node(10, 10).node(30, 20, name="b").found(), ["two boxes overlap"])
        # nodes never nest, so a box inside another is two boxes on top of each other
        self.assertEqual(Drawing().node(5, 5, width=100).node(10, 10, name="b").found(), ["two boxes overlap"])

    def test_a_label_that_runs_past_its_box_or_its_plate_is_reported(self):
        self.assertEqual(Drawing().node(10, 10, width=20).found(), ["a label runs over the edge of a box"])
        # the tails of g, j, p, q and y below the plate (text 7 tall, starting 3 into a plate 9 tall)
        self.assertEqual(Drawing().tag(10, 10, drop=3).found(), ["a label runs over the edge of a box"])

    def test_only_a_phases_own_label_may_sit_on_its_outline(self):
        def drawing():
            return Drawing().phase(20, 20, 120, 50).tag(29, 15.5, kind="phase", name="Prepare").node(40, 35)
        self.assertEqual(drawing().found(), [])
        self.assertEqual(drawing().tag(130, 40).found(), ["a label crosses a phase outline"])
        self.assertEqual(drawing().node(125, 35, name="b").found(), ["a box crosses a phase outline"])
        # An edge's label is not the phase's, even where the phase's label goes: 9 in, centred on the edge.
        self.assertEqual(Drawing().phase(20, 20, 120, 50).tag(29, 15.5).collisions()[0][::2],
                         ("a label crosses a phase outline", ["edge a → b", "phase Prepare"]))

    def test_a_phase_label_may_sit_on_its_own_outline_only(self):
        drawing = Drawing().phase(20, 10, 120, 40, name="Upper").phase(20, 52, 120, 40, name="Lower")
        drawing.tag(29, 47.5, kind="phase", name="Lower")   # the lower phase's label, reaching 2.5 into the upper
        self.assertEqual([(what, who) for what, _, who in drawing.collisions()],
                         [("a label crosses a phase outline", ["phase Lower", "phase Upper"])])

    def test_a_phase_label_must_end_before_its_outlines_right_corner(self):
        # the outline ends at x 140, its 7 pt corner starts at 133: 16 glyphs end at 128, 17 at 134
        def found(n: int) -> list[str]:
            return Drawing().phase(20, 20, 120, 50).tag(29, 15.5, n, kind="phase", name="Prepare").found()
        self.assertEqual(found(16), [])
        self.assertEqual(found(17), ["a label crosses a phase outline"])
        late = Drawing().phase(20, 20, 120, 50).tag(29, 15.5, 17, kind="phase", name="Prepare").collisions()
        self.assertEqual(late[0][2], ["phase Prepare"])   # its own outline: the phase is named once

    def test_step_numbers_stay_inside_their_node(self):
        drawing = Drawing().node(10, 10, width=50)
        drawing.add(rect(40, 13, 10, 8, fill=drawing.paint(0, "badge")), text(42, 13.5, 1, fill=drawing.paint(0, "badge-ink")))
        self.assertEqual(drawing.found(), [])
        # a pill that pokes past its node's edge (at 60), though its number stays inside
        drawing = Drawing().node(10, 10, width=50)
        drawing.add(rect(52, 13, 10, 8, fill=drawing.paint(0, "badge")), text(53, 13.5, 1, fill=drawing.paint(0, "badge-ink")))
        self.assertEqual(drawing.found(), ["a label runs over the edge of a box"])

    def test_anything_past_the_drawing_edge_sticks_out(self):
        self.assertEqual(Drawing(w=40).node(10, 10).found(), ["a box sticks out of the drawing"])

    def test_arrowheads_lines_and_shapes_in_no_elements_colour_may_touch_anything(self):
        drawing = Drawing().node(10, 10).tag(60, 14)
        line = drawing.paint(1, "line")
        arrow = f'<path fill="{line}" transform="translate(40 15)" d="M 0 0l 5 2l -5 2Z"/>'
        drawing.add(arrow, f'<path fill="none" stroke="{line}" transform="translate(0 15)" d="M 0 0h 200"/>')
        drawing.add(rect(15, 12, 60, 12, fill="#dbeafe"))   # drawn by hand, over both labels
        self.assertEqual(drawing.found(), [])

    def test_an_edges_arrowhead_or_hollow_mark_is_neither_a_box_nor_a_phase_outline(self):
        # an edge with no label: its arrowhead pokes 3 into node a, which ends at 47
        drawing = Drawing().node(10, 10)
        line = drawing.paint(drawing.element("edge", "b → a"), "line")
        drawing.add(f'<path fill="{line}" transform="translate(44 18)" d="M 0 0l 6 2l -6 2Z"/>')
        self.assertEqual(drawing.found(), [])
        # a hollow circle mark ("o-o"): closed, unfilled, in the edge's line colour, under its label
        drawing = Drawing().tag(30, 10)
        drawing.add(rect(25, 5, 20, 20, stroke=drawing.paint(0, "line")))
        self.assertEqual(drawing.found(), [])

    def test_an_elements_text_with_no_box_or_plate_is_checked_as_it_is(self):
        drawing = Drawing().node(10, 10)
        ink = drawing.paint(drawing.element("node", "c"), "ink")   # a node drawn with no fill: text alone
        drawing.add(text(40, 12, fill=ink))
        self.assertEqual([(what, who) for what, _, who in drawing.collisions()],
                         [("a label overlaps a box", ["node c", "node a"])])
        drawing.add(text(190, 80, fill=ink))
        self.assertEqual(drawing.found()[-1], "a label sticks out of the drawing")
        # two runs of one element's text never collide with each other
        alone = Drawing()
        ink = alone.paint(alone.element("node", "c"), "ink")
        self.assertEqual(alone.add(text(40, 12, fill=ink), text(45, 14, fill=ink)).found(), [])

    def test_an_elements_largest_shape_in_its_fill_is_its_box(self):
        # a cylinder draws its top as a second, smaller shape in the same fill
        drawing = Drawing().node(10, 10, width=60)
        drawing.body.insert(0, rect(10, 10, 10, 5, fill=drawing.paint(0, "fill")))
        self.assertEqual(drawing.found(), [])

    def test_text_in_no_elements_colour_is_checked_only_against_other_such_text_and_the_drawing(self):
        styled = Drawing().node(10, 10, width=60).add(text(30, 17, 2))   # a word styled apart, in a node's label
        self.assertEqual(styled.found(), [])
        self.assertEqual(Drawing().add(text(10, 10), text(25, 12)).found(), ["two labels overlap"])
        self.assertEqual(Drawing(w=30).add(text(10, 10)).found(), ["a label sticks out of the drawing"])


class PageCollisions(unittest.TestCase):
    def test_a_page_names_each_diagram_by_its_caption_its_parts_by_the_map_and_a_collision_once(self):
        drawing = Drawing().node(10, 10).node(60, 10, name="b").tag(45, 2)
        key_map = html.escape(json.dumps({"elements": drawing.elements, "keys": drawing.keys}))
        bad = f'<div class="tl-drawing" aria-hidden="true" data-tl-key-map="{key_map}">' + svg(*drawing.body) + "</div>"
        page_html = (f"<figure>{bad}<figcaption>Figure 1: Two cases</figcaption></figure>"
                     f"<figure>{bad}<figcaption>Figure 1: Two cases</figcaption></figure>"
                     "<svg><not xml</svg>")
        # one label over two boxes is two lines; the second figure repeats them, so they aren't listed again
        self.assertEqual(page_collisions(page_html), [
            '"Figure 1: Two cases": a label overlaps a box at 29% across, 6% down (edge a → b, node a)',
            '"Figure 1: Two cases": a label overlaps a box at 29% across, 6% down (edge a → b, node b)'])

    def test_a_drawing_that_repeats_is_named_by_its_first_caption_markers_and_all(self):
        drawing = Drawing().node(10, 10).node(12, 12, name="b")
        key_map = html.escape(json.dumps({"elements": drawing.elements, "keys": drawing.keys}))
        bad = f'<div class="tl-drawing" aria-hidden="true" data-tl-key-map="{key_map}">' + svg(*drawing.body) + "</div>"
        marker = '<sup class="tl-cite"><a href="#s2" aria-label="Source 2">[2]</a></sup>'
        long = f"<figure>{bad}<figcaption>Figure 2: The same flow, compared case by case, at length</figcaption></figure>"
        page_html = (f"{bad}<figure>{bad}</figure>"
                     f"<figure>{bad}<figcaption>Figure 1: A <code>still</code> one {marker}</figcaption></figure>" + long)
        self.assertEqual(page_collisions(page_html), [
            '"Figure 1: A still one [2]": two boxes overlap at 14% across, 20% down (node a, node b)'])
        self.assertEqual(page_collisions(long), [
            '"Figure 2: The same flow, compared case by case,…": two boxes overlap at 14% across, 20% down (node a, node b)'])
        fits = f"<figure>{bad}<figcaption>{'c' * 48}</figcaption></figure>"      # 48 characters are quoted whole
        self.assertEqual(page_collisions(fits), [f'"{"c" * 48}": two boxes overlap at 14% across, 20% down (node a, node b)'])

    def test_an_svg_the_parser_cannot_measure_is_skipped(self):
        word = text(1, 1)
        broken = {
            "junk viewBox": svg(word).replace('viewBox="0 0 200 100"', 'viewBox="a b c d"'),   # TypeError
            "short viewBox": svg(word).replace('viewBox="0 0 200 100"', 'viewBox="0 0 200"'),
            "short matrix": svg(word.replace("matrix(1 0 0 -1 1 8)", "matrix(1 0 0)")),           # IndexError
            "use of itself": svg('<g id="a"><use xlink:href="#a"/></g>'),                         # RecursionError
            "uses in a loop": svg('<g id="a"><use xlink:href="#b"/></g><g id="b"><use xlink:href="#a"/></g>'),
        }
        for name, bad in broken.items():
            with self.subTest(name):
                self.assertNotEqual(bad, svg(word))
                self.assertEqual(page_collisions(f"<figure>{bad}</figure>{svg(text(10, 10), text(25, 12))}"),
                                 ["diagram 2: two labels overlap at 11% across, 14% down"])

    def test_a_map_that_is_not_one_the_kit_writes_is_ignored(self):
        # with its map, two nodes on top of each other; without one, only their labels are checked
        drawing = Drawing().node(10, 10).node(12, 12, name="b")
        def lines(key_map: str | None) -> list[str]:
            attr = "" if key_map is None else f' data-tl-key-map="{html.escape(key_map)}"'
            return page_collisions(f'<div class="tl-drawing"{attr}>{svg(*drawing.body)}</div>')
        self.assertEqual(lines(json.dumps({"elements": drawing.elements, "keys": drawing.keys})),
                         ["diagram 1: two boxes overlap at 14% across, 20% down (node a, node b)"])
        fill = next(iter(drawing.keys))
        for name, key_map in {
            "none": None, "not JSON": "{elements", "a list": "[]", "a number": "5", "null": "null",
            "keys a list": '{"elements": [["node", "a"]], "keys": []}',
            "an element not a pair": '{"elements": [["node"]], "keys": {}}',
            "a key not a pair": json.dumps({"elements": drawing.elements, "keys": {fill: [0]}}),
            "an owner as a string": json.dumps({"elements": drawing.elements, "keys": {fill: ["0", "fill"]}}),
            "an owner as true": json.dumps({"elements": drawing.elements, "keys": {fill: [True, "fill"]}}),
            "an owner past the list": json.dumps({"elements": drawing.elements, "keys": {fill: [2, "fill"]}}),
            "an owner below 0": json.dumps({"elements": drawing.elements, "keys": {fill: [-1, "fill"]}}),
            "a role not a string": json.dumps({"elements": drawing.elements, "keys": {fill: [0, 1]}}),
        }.items():
            with self.subTest(name):
                self.assertEqual(lines(key_map), ["diagram 1: two labels overlap at 14% across, 20% down"])


CRAMPED = '''#let d = flow(
  nodes: (
    a: (pos: (0, 0), label: [Agent], kind: "actor"),
    b: (pos: (1, 0), label: [GitHub], kind: "external"),
  ),
  edges: (("a", "b", [a label much longer than the gap]),),
  spacing: SPACING,
)
#diagram-figure(d, caption: [Tight])
'''

# One wide phase and two tall ones: fletcher's corner anchors on a rounded box sit higher above
# the edge the taller the box is, so a label hung on them missed the edge of a tall phase. Each
# label is shorter than its phase, or it would run out of it.
PHASES = '''#let d = flow(
  nodes: (
    a: (pos: (0, 0), label: [Agent]), b: (pos: (1, 0), label: [Lock]), c: (pos: (2, 0), label: [Gap]),
    d: (pos: (4, 0), label: [Send]), e: (pos: (4, 1), label: [Answer]), f: (pos: (4, 2), label: [Record]),
    g: (pos: (6, 0), label: [Read]), h: (pos: (6, 1), label: [Print]),
  ),
  edges: (("a", "b"), ("b", "c"), ("c", "d"), ("d", "e"), ("e", "f"), ("f", "g"), ("g", "h")),
  phases: ((label: [Before the lock], nodes: ("a", "b", "c"), at: "bottom"),
           (label: [Locked], nodes: ("d", "e", "f"), at: "bottom"),
           (label: [After], nodes: ("g", "h"))),
)
#diagram-figure(d, caption: [Phases])
'''

# A phase around one small node, with a label that runs past the box's right end.
WIDE_LABEL = '''#let d = flow(
  nodes: (a: (pos: (0, 0), label: [Agent]), b: (pos: (0, 1), label: [Lock]), c: (pos: (3, 1), label: [Read])),
  edges: (("a", "b"), ("b", "c")),
  phases: ((label: [A label much wider than the box], nodes: ("b",), at: "bottom"),),
)
#diagram-figure(d, caption: [Wide])
'''

# The same, on the rightmost phase: the label runs past the drawing's right edge.
WIDE_LAST = '''#let d = flow(
  nodes: (a: (pos: (0, 0), label: [Agent]), b: (pos: (1, 0), label: [Lock])),
  edges: (("a", "b"),),
  phases: ((label: [A label much wider than the box], nodes: ("b",)),),
)
#diagram-figure(d, caption: [Wide])
'''

# Phase labels whose letters reach past the usual text box: an accent above É, the tails of g, p,
# q and y below the line the text sits on.
DESCENDERS = '''#let d = flow(
  nodes: (a: (pos: (0, 0), label: [Agent]), b: (pos: (1, 0), label: [Lock]), c: (pos: (2, 0), label: [Gap]),
          d: (pos: (4, 0), label: [Send]), e: (pos: (5, 0), label: [Answer])),
  edges: (("a", "b"), ("b", "c"), ("c", "d"), ("d", "e")),
  phases: ((label: [Prepare query], nodes: ("a", "b", "c"), at: "bottom"), (label: [Étape, typing], nodes: ("d", "e"))),
)
#diagram-figure(d, caption: [Descenders])
'''

# Every way the kit draws phases: a still figure, a walkthrough and a compare (which recolour each
# part), and a phase around a decision (which gets a wider inset).
EVERY_WAY = '''#let d = flow(
  nodes: (a: (pos: (0, 0), label: [Ask]), b: (pos: (1, 0), label: [Allowed?], kind: "decision"),
          c: (pos: (2, 0), label: [Answer])),
  edges: (("a", "b"), ("b", "c")),
  phases: ((label: [Decide], nodes: ("b",)), (label: [Reply], nodes: ("c",), at: "bottom")),
)
#diagram-figure(d, caption: [Still])
#walkthrough(d, caption: [Walk], steps: ((node: "a", title: [Ask], body: [One.]), (route: ("b", "c"), title: [Decide], body: [Two.])))
#compare(d, caption: [Cases], cases: ((title: [Yes], route: ("a", "b"), body: [A.]), (title: [No], node: "c", body: [B.])))
'''

# Two phases, one above the other, both labelled at the top: the lower label sits on the edge
# the two phases face each other with.
STACKED = '''#let d = flow(
  nodes: (a: (pos: (0, 0), label: [Read the list]), b: (pos: (1, 0), label: [Rank them]),
          c: (pos: (0, 1), label: [Fetch details]), e: (pos: (1, 1), label: [Print])),
  edges: (("a", "b"), ("b", "c"), ("c", "e")),
  phases: ((label: [First board], nodes: ("a", "b")), (label: [Last board], nodes: ("c", "e"))),
  spacing: SPACING,
)
#diagram-figure(d, caption: [Stacked])
'''


class RealDiagrams(unittest.TestCase):
    """The kit's own drawings, compiled by Typst."""

    def setUp(self):
        self.project = temp_dir(self)

    def wiki(self, spacing: str, figure: str = CRAMPED) -> Path:
        project = self.project / f"wiki{len(list(self.project.iterdir()))}"
        sha = make_repo(project / "repo", {"README.md": "Agent and GitHub.\n"})
        body = 'Agents call GitHub.#src("README.md", lines: 1)\n' + figure.replace("SPACING", spacing)
        return make_wiki(project, project / "repo", {"intro": page("intro", sha, body=body)})

    def phases(self, html: str) -> tuple[Box, list[dict[str, list[Box]]]]:
        """The drawing's frame, and what each phase paints in it: its outline, plate and text."""
        (key_map, drawing), = drawings(html)
        frame, found = items(drawing)
        out = []
        for n, (kind, _) in enumerate(key_map["elements"]):
            if kind == "phase":
                role = {colour: r for colour, (owner, r) in key_map["keys"].items() if owner == n}
                out.append({r: [i.box for i in found if role.get(i.stroke if r == "line" else i.fill) == r]
                            for r in ("line", "plate", "ink")})
        return frame, out

    def test_every_phase_label_sits_on_its_outline_however_tall_the_phase(self):
        wiki = self.wiki("", PHASES)
        self.assertEqual(build(wiki).returncode, 0)
        html = (wiki / "dist" / "intro.html").read_text()
        self.assertEqual(page_collisions(html), [])
        _, phases = self.phases(html)
        self.assertEqual(len(phases), 3)
        for phase, edge in zip(phases, ("bottom", "bottom", "top")):   # PHASES' `at:`, in order
            (o,), (plate,), text = phase["line"], phase["plate"], phase["ink"]
            y = o.y1 if edge == "bottom" else o.y0
            self.assertLess(abs((plate.y0 + plate.y1) / 2 - y), 0.5, (edge, o, plate))
            self.assertAlmostEqual(plate.x0 - o.x0, 9.0, delta=0.5, msg="9 pt in: clear of the 7 pt corner")
            top, bottom = min(t.y0 for t in text), max(t.y1 for t in text)
            self.assertLess(abs((top + bottom) / 2 - y), 0.5, "the text, not only its plate, is centred on the edge")
            self.assertTrue(all(0.5 < pad < 1.5 for pad in (top - plate.y0, plate.y1 - bottom)), "a 1 pt pad around the text")

    def test_a_phase_label_adds_no_blank_space_beside_the_drawing(self):
        wiki = self.wiki("", PHASES)   # its leftmost and rightmost parts are phases
        self.assertEqual(build(wiki).returncode, 0)
        frame, phases = self.phases((wiki / "dist" / "intro.html").read_text())
        outlines = [p["line"][0] for p in phases]
        self.assertLess(min(o.x0 for o in outlines) - frame.x0, 1, (frame, outlines))
        self.assertLess(frame.x1 - max(o.x1 for o in outlines), 1, (frame, outlines))

    def test_a_phase_label_with_accents_or_descenders_is_its_phases_own_label(self):
        wiki = self.wiki("", DESCENDERS)
        self.assertEqual(build(wiki).returncode, 0)
        self.assertEqual(page_collisions((wiki / "dist" / "intro.html").read_text()), [])

    def test_phase_labels_in_a_walkthrough_a_compare_and_around_a_decision_are_their_phases_own(self):
        wiki = self.wiki("", EVERY_WAY)
        self.assertEqual(build(wiki).returncode, 0)
        html = (wiki / "dist" / "intro.html").read_text()
        self.assertGreaterEqual(len(re.findall(r"<svg", html)), 3)
        self.assertEqual(page_collisions(html), [])

    def test_stacked_phases_whose_label_meets_the_other_phase_are_found_and_room_clears_them(self):
        close = self.wiki("(17mm, 9mm)", STACKED)   # the default spacing
        self.assertEqual(build(close).returncode, 0)
        lines = page_collisions((close / "dist" / "intro.html").read_text())
        self.assertTrue(lines and all(line.startswith('"Figure 1: Stacked": a label crosses a phase outline')
                                      for line in lines), lines)
        roomy = self.wiki("(17mm, 16mm)", STACKED)
        self.assertEqual(build(roomy).returncode, 0)
        self.assertEqual(page_collisions((roomy / "dist" / "intro.html").read_text()), [])

    def test_a_phase_label_wider_than_its_phase_is_found(self):
        wiki = self.wiki("", WIDE_LABEL)
        self.assertEqual(build(wiki).returncode, 0)
        lines = page_collisions((wiki / "dist" / "intro.html").read_text())
        self.assertTrue(lines and all(line.startswith('"Figure 1: Wide": a label crosses a phase outline') for line in lines),
                        lines)

    def test_a_phase_label_wider_than_the_last_phase_sticks_out_of_the_drawing(self):
        wiki = self.wiki("", WIDE_LAST)
        self.assertEqual(build(wiki).returncode, 0)
        lines = page_collisions((wiki / "dist" / "intro.html").read_text())
        self.assertEqual({line.split('": ', 1)[1].split(" at ")[0] for line in lines},
                         {"a label crosses a phase outline", "a label sticks out of the drawing"}, lines)

    def test_a_phase_label_starts_9_pt_in_with_right_to_left_text_too(self):
        wiki = self.wiki("", '#set text(lang: "ar")\n' + PHASES)
        self.assertEqual(build(wiki).returncode, 0)
        self.assertEqual(page_collisions((wiki / "dist" / "intro.html").read_text()), [])

    def test_a_label_longer_than_the_gap_is_found_and_room_clears_it(self):
        tight = self.wiki("(6mm, 9mm)")
        self.assertEqual(build(tight).returncode, 0)
        lines = page_collisions((tight / "dist" / "intro.html").read_text())
        self.assertTrue(lines and all(line.startswith('"Figure 1: Tight": a label overlaps a box') for line in lines),
                        lines)
        roomy = self.wiki("(70mm, 9mm)")
        self.assertEqual(build(roomy).returncode, 0)
        self.assertEqual(page_collisions((roomy / "dist" / "intro.html").read_text()), [])

    def test_the_check_warns_about_a_collision_and_says_how_to_fix_it(self):
        code, out = captured(check, [str(self.wiki("(6mm, 9mm)"))])
        self.assertEqual(code, 0, out)                  # a warning, not a failure
        self.assertIn('WARN intro: diagram "Figure 1: Tight": a label overlaps a box', out)
        self.assertIn("widen the diagram's `spacing:` or shorten the label", out)


if __name__ == "__main__":
    unittest.main()
