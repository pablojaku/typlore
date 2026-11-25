"""Tests for the diagram layout check (src/typlore/layout.py): labels and boxes that collide."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from helpers import make_repo, make_wiki, page
from test_template import build
from typlore.run import main as check
from typlore.layout import Box, bounds, collisions, page_collisions, parse_transform, path_points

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
    def test_paths_are_read_with_relative_commands_curves_and_transforms(self):
        points = path_points("M 0 0m 7 0c -3.8 0 -7 3.1 -7 7v 35h 10q 5 0 5 -5Z")
        self.assertEqual(bounds(points, parse_transform(None)), Box(0, 0, 15, 42))
        moved = parse_transform("translate(10 20) matrix(1 0 0 -1 2 8)")   # Typst's flipped text
        self.assertEqual(bounds([(0, 0), (5, 7)], moved), Box(12, 21, 17, 28))
        with self.assertRaises(ValueError):
            parse_transform("skewX(10)")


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
        legend = tag(30, 16)                       # set into the top edge, near the left end
        self.assertEqual(found(outline, legend, node(40, 35)), [])
        self.assertEqual(found(outline, legend, node(40, 35), tag(130, 40)), ["a label crosses a phase outline"])
        self.assertEqual(found(outline, node(125, 35)), ["a box crosses a phase outline"])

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


class RealDiagrams(unittest.TestCase):
    """The kit's own drawings, compiled by Typst."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def wiki(self, spacing: str) -> Path:
        project = self.project / f"wiki{len(list(self.project.iterdir()))}"
        sha = make_repo(project / "repo", {"README.md": "Agent and GitHub.\n"})
        body = 'Agents call GitHub.#src("README.md", lines: 1)\n' + CRAMPED.replace("SPACING", spacing)
        return make_wiki(project, project / "repo", {"intro": page("intro", sha, body=body)})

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
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check([str(self.wiki("(6mm, 9mm)"))])
        self.assertEqual(code, 0, out.getvalue())                  # a warning, not a failure
        self.assertIn('WARN intro: diagram "Figure 1: Tight": a label overlaps a box', out.getvalue())
        self.assertIn("widen the diagram's `spacing:` or shorten the label", out.getvalue())


if __name__ == "__main__":
    unittest.main()
