"""Tests for the diagram kit (src/typlore-diagram.typ): checks, walkthroughs, theming."""

import tempfile
import unittest
from pathlib import Path

from helpers import make_wiki, page
from test_template import SHA, build
from typlore_claims import all_text, parse, walk

FLOW = '''#let d = flow(
  nodes: (
    a: (pos: (0, 0), label: [Alpha], kind: "actor"),
    b: (pos: (1, 0), label: [Beta], kind: "store"),
  ),
  edges: (("a", "b", [goes]),),
)
'''


def text_versions(html: str) -> list[str]:
    """What a screen reader gets in place of each drawing, highlight and all, in page order."""
    return [all_text(n) for n in walk(parse(html)) if "tl-sr" in n.classes]


class DiagramKit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def compile(self, body: str):
        self.builds = getattr(self, "builds", 0) + 1  # a fresh project per call
        project = self.project / f"build{self.builds}"
        wiki = make_wiki(project, project / "repo", {"intro": FLOW + page("intro", SHA, body=body)})
        return build(wiki), wiki / "dist"

    def test_phase_mistakes_are_compile_errors(self):
        for phases, message in (('((label: [P], nodes: ("zzz",)),)', "phase names unknown node"),
                                ('((label: [P], nodes: ("a",)), (label: [Q], nodes: ("a",)))', "is in two phases")):
            flow = f'#diagram-figure(flow(nodes: (a: (pos: (0, 0), label: [A])), phases: {phases}))'
            result, _ = self.compile(flow)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)

    def test_edge_to_an_unknown_node_is_a_compile_error(self):
        result, _ = self.compile('#diagram-figure(flow(nodes: (a: (pos: (0, 0), label: [A])), edges: (("a", "nope"),)))')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown node", result.stderr)

    def test_unknown_kind_is_a_compile_error(self):
        result, _ = self.compile('#diagram-figure(flow(nodes: (a: (pos: (0, 0), label: [A], kind: "blob"))))')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown kind", result.stderr)

    def test_a_screen_reader_gets_the_diagram_as_text_instead_of_the_drawing(self):
        flow = FLOW.replace("  edges:", '  phases: ((label: [Prepare], nodes: ("a",)),),\n  edges:').replace(
            '(("a", "b", [goes]),)', '(("a", "b", [goes]), (from: "b", to: "a", dashed: true), '
            '(from: "a", to: "b", marks: "-"), (from: "b", to: "a", marks: "<|-|>"))')
        wiki = make_wiki(self.project, self.project / "repo",
                         {"intro": flow + page("intro", SHA, body="#diagram-figure(d, caption: [Flow])")})
        result = build(wiki)
        self.assertEqual(result.returncode, 0, result.stderr)
        html = (wiki / "dist" / "intro.html").read_text()
        # Typst draws labels as glyph outlines: the drawing says nothing, so it is hidden
        self.assertEqual(html.count('<div class="tl-drawing" aria-hidden="true"><svg'), html.count("<svg"))
        (text,) = text_versions(html)
        self.assertEqual(text, "The diagram as text. Boxes: Alpha (Agent or person, in Prepare) Beta (Stored state) "
                               "Connections: Alpha to Beta: goes Beta to Alpha (dashed) Alpha, linked to Beta "
                               "Beta to Alpha and back")
        self.assertIn(".tl-sr {", (wiki / "dist" / "typlore.css").read_text())   # hidden from sight

    def test_dark_theme_recolours_the_palette_instead_of_inverting(self):
        result, dist = self.compile("#diagram-figure(d, caption: [Flow])")
        self.assertEqual(result.returncode, 0, result.stderr)
        css = (dist / "typlore.css").read_text()
        self.assertIn('.tl-diagram svg [fill="#dbeafe"]', css)  # actor fill
        self.assertIn("var(--tl-darkness, 0%)", css)
        self.assertIn('fill="#dbeafe"', (dist / "intro.html").read_text())


if __name__ == "__main__":
    unittest.main()
