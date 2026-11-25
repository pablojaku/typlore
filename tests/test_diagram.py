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


STEPS = ('steps: ((node: "a", title: [A], body: [First.]), '
         '(route: ("a", "b"), title: [Go], body: [Second.]))')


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

    def test_walkthrough_draws_once_and_lights_each_step_with_css(self):
        body = ('#walkthrough(d, caption: [Flow], steps: ((node: "a", title: [A], body: [First.]), '
                '(route: ("a", "b"), title: [Go], body: [Second.])))')
        result, dist = self.compile(body)
        self.assertEqual(result.returncode, 0, result.stderr)
        html = (dist / "intro.html").read_text()
        self.assertEqual(html.count("<svg"), 1)  # one drawing, not one per step
        self.assertIn('id="tl-walk-1" data-step="0"', html)
        self.assertIn('#tl-walk-1[data-step="2"]', html)  # step 2's lighting rule
        self.assertIn('<li data-step="2" tabindex="0">', html)
        # node a (first element) paints the actor fill nudged by one step: #dbeaff
        self.assertIn('fill="#dbeaff"', html)
        self.assertIn('#tl-walk-1 svg [fill="#dbeaff"]', html)
        # every dim and re-light rule skips the glyph outlines in <defs>: Safari applies a
        # rule on them to every copy, which would keep a lit node's label dim
        rules = [line for line in html.splitlines() if line.startswith("#tl-walk-1[data-step")]
        self.assertGreaterEqual(len(rules), 5)
        self.assertTrue(all(":not(defs *)" in r for r in rules), rules)

    def test_walkthrough_with_several_steps_has_a_play_button(self):
        result, dist = self.compile(f"#walkthrough(d, {STEPS})")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('<button class="tl-walk-play" type="button" aria-pressed="false">', (dist / "intro.html").read_text())
        result, dist = self.compile('#walkthrough(d, steps: ((node: "a", body: [Only.]),))')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("tl-walk-play", (dist / "intro.html").read_text())

    def test_phases_box_their_nodes_and_head_their_steps(self):
        flow = FLOW.replace("  edges:", '  phases: ((label: [Prepare], nodes: ("a",)), (label: [Store], nodes: ("b",))),\n  edges:')
        steps = ('steps: ((node: "a", body: [One.]), (route: ("a", "b"), body: [Two.]), (node: "b", body: [Three.]))')
        wiki = make_wiki(self.project, self.project / "repo",
                         {"intro": flow + page("intro", SHA, body=f"#walkthrough(d, {steps})")})
        result = build(wiki)
        self.assertEqual(result.returncode, 0, result.stderr)
        html = (wiki / "dist" / "intro.html").read_text()
        # steps 1 and 2 start in Prepare, step 3 in Store: one heading before each group
        self.assertEqual(html.count('<li class="tl-walk-phase">'), 2)
        self.assertLess(html.index('<li class="tl-walk-phase">Prepare'), html.index('<li data-step="1"'))
        self.assertLess(html.index('<li data-step="2"'), html.index('<li class="tl-walk-phase">Store'))
        self.assertLess(html.index('<li class="tl-walk-phase">Store'), html.index('<li data-step="3"'))

    def test_phase_mistakes_are_compile_errors(self):
        for phases, message in (('((label: [P], nodes: ("zzz",)),)', "phase names unknown node"),
                                ('((label: [P], nodes: ("a",)), (label: [Q], nodes: ("a",)))', "is in two phases")):
            flow = f'#diagram-figure(flow(nodes: (a: (pos: (0, 0), label: [A])), phases: {phases}))'
            result, _ = self.compile(flow)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)

    def test_step_naming_an_unknown_node_is_a_compile_error(self):
        result, _ = self.compile('#walkthrough(d, steps: ((node: "zzz", body: [x]),))')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown node", result.stderr)

    def test_route_without_an_edge_is_a_compile_error(self):
        result, _ = self.compile('#walkthrough(d, steps: ((route: ("b", "b"), body: [x]),))')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("has no edge", result.stderr)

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
