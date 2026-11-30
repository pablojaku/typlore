"""Tests for the diagram layout check (src/typlore/layout.py): labels and boxes that collide."""

import re
import unittest
from pathlib import Path

from helpers import build, captured, make_repo, make_wiki, page, temp_dir
from typlore.run import main as check
from typlore.layout import Box, collisions, items, page_collisions

GLYPH = '<symbol id="g" overflow="visible"><path d="M 0 0m 0 0h 5v 7h -5Z"/></symbol>'


def svg(*body: str, w: float = 200, h: float = 100) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {w} {h}"><defs>{GLYPH}</defs><g>{"".join(body)}</g></svg>')


def text(x: float, top: float, n: int = 4) -> str:
    """A run of n glyphs, each 5 wide and 7 tall, set the way Typst sets text (y flipped).
    It covers x to x + 6n - 1, and top to top + 7."""
    uses = "".join(f'<use xlink:href="#g" x="{6 * i}" y="0"/>' for i in range(n))
    return f'<g transform="matrix(1 0 0 -1 {x} {top + 7})">{uses}</g>'


def rect(x: float, y: float, w: float, h: float, dashed: bool = False) -> str:
    paint = 'fill="none" stroke="#9aa5b1" stroke-dasharray="3 3"' if dashed else 'fill="#dbeafe" stroke="#3b7fc4"'
    return f'<path {paint} transform="translate({x} {y})" d="M 0 0h {w}v {h}h -{w}Z"/>'


def node(x: float, y: float, n: int = 4) -> str:
    """A box with its label inside, padded 7 on every side like the kit's nodes."""
    return rect(x, y, 6 * n - 1 + 14, 21) + text(x + 7, y + 7, n)


def tag(x: float, y: float, n: int = 4) -> str:
    """An edge label: text on its own tight background."""
    return rect(x, y, 6 * n - 1 + 4, 9) + text(x + 2, y + 1, n)


def found(*body: str, **size) -> list[str]:
    return [what for what, _ in collisions(svg(*body, **size))]


class Geometry(unittest.TestCase):
    def test_boxes_are_exact_for_curves_and_arcs_and_follow_every_transform(self):
        arch = '<path fill="#dbeafe" d="M 0 50 C 0 -10 60 -10 60 50 Z"/>'    # control points at y -10, top at 5
        dome = '<path fill="#dbeafe" transform="translate(100 20)" d="M 0 0 A 10 10 0 0 1 20 0 Z"/>'
        lean = '<path fill="#dbeafe" transform="translate(150 60) skewX(45)" d="M 0 0h 10v 10h -10Z"/>'
        frame, found = items(svg(arch, dome, lean, text(10, 70)))
        got = [(i.kind, tuple(round(v, 3) for v in (i.box.x0, i.box.y0, i.box.x1, i.box.y1))) for i in found]
        self.assertEqual(frame, Box(0, 0, 200, 100))
        self.assertEqual(got, [("box", (0, 5, 60, 50)), ("box", (100, 10, 120, 20)),
                               ("box", (150, 60, 170, 70)), ("label", (10, 70, 33, 77))])

    def test_a_view_box_that_starts_off_zero_is_measured_from_its_own_corner(self):
        # svgelements moves everything by the viewBox's origin, so the frame starts at 0 0 too
        shifted = svg(node(30, 20)).replace('viewBox="0 0 200 100"', 'viewBox="20 10 200 100"')
        frame, found = items(shifted)
        self.assertEqual(frame, Box(0, 0, 200, 100))
        self.assertEqual(found[0].box, Box(10, 10, 47, 31))
        self.assertEqual(collisions(shifted), [])


class Collisions(unittest.TestCase):
    def test_labels_inside_their_boxes_and_apart_collide_with_nothing(self):
        self.assertEqual(found(node(10, 10), node(80, 10), tag(52, 2, 3)), [])

    def test_an_edge_label_wider_than_the_gap_overlaps_both_boxes(self):
        # boxes end at x=47 and start at x=60; the label spans 45 to 72
        self.assertEqual(found(node(10, 10), node(60, 10), tag(45, 2)), ["a label overlaps a box"] * 2)

    def test_bare_labels_that_overlap_or_cross_a_box_edge_are_reported(self):
        self.assertEqual(found(text(10, 10), text(25, 12)), ["two labels overlap"])
        self.assertEqual(found(rect(10, 10, 30, 21), text(30, 17)), ["a label runs over the edge of a box"])

    def test_boxes_that_partly_overlap_are_reported_but_a_box_inside_another_is_not(self):
        self.assertEqual(found(node(10, 10), node(30, 20)), ["two boxes overlap"])
        self.assertEqual(found(rect(5, 5, 100, 60) + node(10, 10)), [])

    def test_only_a_phase_label_may_sit_on_a_phase_outline(self):
        outline = rect(20, 20, 120, 50, dashed=True)
        legend = tag(29, 16)                       # set into the top edge, 9 in, where the kit puts it
        self.assertEqual(found(outline, legend, node(40, 35)), [])
        self.assertEqual(found(outline, legend, node(40, 35), tag(130, 40)), ["a label crosses a phase outline"])
        self.assertEqual(found(outline, node(125, 35)), ["a box crosses a phase outline"])
        # Only a label with its own plate may sit there, 9 in on the edge: not loose text, not a box.
        self.assertEqual(found(outline, text(29, 16.5)), ["a label crosses a phase outline"])
        self.assertEqual(found(outline, node(29, 9.5)), ["a box crosses a phase outline"])

    def test_a_label_near_a_phase_edge_but_not_on_it_is_not_the_phases_label(self):
        outline = rect(20, 20, 120, 50, dashed=True)   # edges at y 20 and 70; a tag is 9 tall
        # A label 9 in, where a phase label starts, its middle 0.8 or 0.6 above the top edge, or 0.8 above or
        # below the bottom one: off the edge by more than 0.5, so not the phase's own.
        for y in (14.7, 14.9, 64.7, 66.3):
            with self.subTest(middle=y + 4.5):
                self.assertEqual(found(outline, tag(29, y)), ["a label crosses a phase outline"])

    def test_a_phase_label_may_sit_on_its_own_outline_only(self):
        upper, lower = rect(20, 10, 120, 40, dashed=True), rect(20, 52, 120, 40, dashed=True)
        label = tag(29, 47.5)                      # the lower phase's label, reaching 2.5 into the upper phase
        self.assertEqual(found(upper, lower, label), ["a label crosses a phase outline"])
        self.assertEqual(found(lower, label), [])

    def test_a_phase_label_is_known_by_its_place_9_in_and_one_to_a_phase(self):
        outline = rect(20, 20, 120, 50, dashed=True)   # its own label would start 9 in, at x 29
        for x in (24, 37, 60, 28.4, 29.6):             # a label centred on the top edge, off the place by over 0.5
            with self.subTest(x=x):
                self.assertEqual(found(outline, tag(x, 15.5)), ["a label crosses a phase outline"])
        for x in (28.6, 29.4):                         # within 0.5 of the place: the phase's own
            with self.subTest(x=x):
                self.assertEqual(found(outline, tag(x, 15.5)), [])
        # It must end before the outline's 7 pt right corner (x 133): 16 glyphs end at 128, 17 at 134.
        self.assertEqual(found(outline, tag(29, 15.5, 16)), [])
        self.assertEqual(found(outline, tag(29, 15.5, 17)), ["a label crosses a phase outline"])
        # Two labels where a phase's own label goes, one on each edge: neither is known to be the phase's.
        self.assertEqual(found(outline, tag(29, 15.5), tag(29, 65.5)), ["a label crosses a phase outline"] * 2)
        # Two stacked outlines 0.4 apart: a label on both their edges belongs to neither.
        upper, lower = rect(20, 10, 120, 40, dashed=True), rect(20, 50.4, 120, 40, dashed=True)
        self.assertEqual(found(upper, lower, tag(29, 45.9)), ["a label crosses a phase outline"] * 2)

    def test_anything_past_the_drawing_edge_sticks_out(self):
        self.assertEqual(found(node(10, 10), w=40), ["a box sticks out of the drawing"])

    def test_arrowheads_and_lines_may_touch_anything(self):
        arrow = '<path fill="#5f718a" transform="translate(20 15)" d="M 0 0l 5 2l -5 2Z"/>'
        line = '<path fill="none" stroke="#5f718a" transform="translate(0 15)" d="M 0 0h 200"/>'
        self.assertEqual(found(text(10, 10), arrow, line), [])


class PageCollisions(unittest.TestCase):
    def test_a_page_names_each_diagram_by_its_caption_and_reports_a_collision_once(self):
        bad = svg(node(10, 10), node(60, 10), tag(45, 2))
        page_html = (f"<figure>{bad}<figcaption>Figure 1: Two cases</figcaption></figure>"
                     f"<figure>{bad}<figcaption>Figure 1: Two cases</figcaption></figure>"
                     "<svg><not xml</svg>")
        # one label over two boxes is one line; the second figure repeats it, so it isn't listed again
        self.assertEqual(page_collisions(page_html), ['"Figure 1: Two cases": a label overlaps a box at 29% across, 6% down'])

    def test_an_svg_the_parser_cannot_measure_is_skipped(self):
        ns = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
        box = '<path fill="#dbeafe" d="M 0 0h 9v 9h -9Z"/>'
        broken = {
            "junk viewBox": f'<svg {ns} viewBox="a b c d">{box}</svg>',                # TypeError
            "short viewBox": f'<svg {ns} viewBox="0 0 200">{box}</svg>',
            "short matrix": f'<svg {ns} viewBox="0 0 9 9"><g transform="matrix(1 0 0)">{box}</g></svg>',  # IndexError
            "use of itself": f'<svg {ns} viewBox="0 0 9 9"><g id="a"><use xlink:href="#a"/></g></svg>',  # RecursionError
            "uses in a loop": (f'<svg {ns} viewBox="0 0 9 9"><g id="a"><use xlink:href="#b"/></g>'
                               '<g id="b"><use xlink:href="#a"/></g></svg>'),
        }
        for name, bad in broken.items():
            with self.subTest(name):
                self.assertEqual(page_collisions(f"<figure>{bad}</figure>{svg(node(10, 10), node(12, 12))}"),
                                 ["diagram 2: two labels overlap at 14% across, 20% down",
                                  "diagram 2: two boxes overlap at 15% across, 22% down"])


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

    def test_every_phase_label_sits_on_its_outline_however_tall_the_phase(self):
        wiki = self.wiki("", PHASES)
        self.assertEqual(build(wiki).returncode, 0)
        html = (wiki / "dist" / "intro.html").read_text()
        self.assertEqual(page_collisions(html), [])
        drawing = re.search(r"<svg[\s\S]*?</svg>", html)
        assert drawing is not None
        _, found = items(drawing.group(0))
        outlines = sorted((i.box for i in found if i.kind == "outline"), key=lambda o: o.x0)
        plates = [i.box for i in found if i.kind == "box"]
        self.assertEqual(len(outlines), 3)
        for o, edge in zip(outlines, ("bottom", "bottom", "top")):   # PHASES' `at:`, left to right
            label = [p for p in plates if o.x0 <= p.x0 <= o.x0 + 24 and p.y0 < max(o.y0, o.y1) and p.y1 > min(o.y0, o.y1)
                     and min(abs((p.y0 + p.y1) / 2 - o.y0), abs((p.y0 + p.y1) / 2 - o.y1)) < 5]
            self.assertEqual(len(label), 1, o)
            plate, y = label[0], o.y1 if edge == "bottom" else o.y0
            self.assertLess(abs((plate.y0 + plate.y1) / 2 - y), 0.5, (edge, o, plate))
            self.assertAlmostEqual(plate.x0 - o.x0, 9.0, delta=0.5, msg="9 pt in: clear of the 7 pt corner")
            text = [i.box for i in found if i.kind == "label" and plate.holds(i.box)]
            top, bottom = min(t.y0 for t in text), max(t.y1 for t in text)
            self.assertLess(abs((top + bottom) / 2 - y), 0.5, "the text, not only its plate, is centred on the edge")
            self.assertTrue(all(0.5 < pad < 1.5 for pad in (top - plate.y0, plate.y1 - bottom)), "a 1 pt pad around the text")

    def test_a_phase_label_adds_no_blank_space_beside_the_drawing(self):
        wiki = self.wiki("", PHASES)   # its leftmost and rightmost parts are phases
        self.assertEqual(build(wiki).returncode, 0)
        drawing = re.search(r"<svg[\s\S]*?</svg>", (wiki / "dist" / "intro.html").read_text())
        assert drawing is not None
        frame, found = items(drawing.group(0))
        outlines = [i.box for i in found if i.kind == "outline"]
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
