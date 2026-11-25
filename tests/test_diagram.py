"""Tests for the diagram kit (src/typlore-diagram.typ): checks, walkthroughs, theming."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from helpers import make_repo, make_wiki, page
from test_template import SHA, build
from typlore_run import main as check
from typlore_claims import all_text, extract_claims, parse, walk
from typlore_search import page_sections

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

    def test_compare_draws_the_diagram_once_per_case_and_lights_each_with_css(self):
        body = ('#compare(d, caption: [Two], cases: ((title: [Start], node: "a", body: [One.]), '
                '(title: [Whole], route: ("a", "b"))))')
        result, dist = self.compile(body)
        self.assertEqual(result.returncode, 0, result.stderr)
        html = (dist / "intro.html").read_text()
        self.assertEqual(html.count("<svg"), 2)
        self.assertEqual(html.count("<figcaption"), 1)  # one figure, two cases
        self.assertIn('class="tl-diagram tl-compare tl-compare-side" id="tl-cmp-1"', html)
        self.assertIn("#tl-cmp-1 .tl-compare-case svg", html)        # dims every case
        self.assertIn("#tl-cmp-1-2.tl-compare-case svg", html)       # re-lights case 2's part
        # case 1 lights node a only; case 2 also lights node b (store fill, second element: #ece4fd)
        case1, case2 = (next(line for line in html.splitlines() if line.startswith(f"#tl-cmp-1-{n}.") and "opacity" in line)
                        for n in (1, 2))
        self.assertNotIn("#ece4fd", case1)
        self.assertIn("#ece4fd", case2)

    def test_compare_needs_two_cases(self):
        result, _ = self.compile('#compare(d, cases: ((title: [One], node: "a"),))')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("two or more cases", result.stderr)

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

    def test_node_source_is_a_citation_with_a_hidden_link_keyed_by_colour(self):
        flow = FLOW.replace('kind: "actor"', 'kind: "actor", src: ("README.md", (2, 3))')
        wiki = make_wiki(self.project, self.project / "repo",
                         {"intro": flow + page("intro", SHA, body='#diagram-figure(d)\nClaim.#src("b.md", lines: 1)')})
        result = build(wiki)
        self.assertEqual(result.returncode, 0, result.stderr)
        html = (wiki / "dist" / "intro.html").read_text()
        # the node's link carries its colour keys (fill first) and where its lines are
        self.assertIn('data-tl-keys="#dbeaff ', html)
        self.assertIn(f'href="source/{SHA}/README.md.html#L2-L3"', html)
        self.assertIn('data-tl-lines="2-3"', html)
        self.assertIn('fill="#dbeaff"', html)          # the node is drawn with that key
        self.assertIn("cursor: pointer", html)
        # the link's text is the node's label: what the claim review holds the code to
        node = next(c for c in extract_claims(html) if c.kind == "node")
        self.assertEqual(node.claim, "Diagram box: Alpha")
        self.assertIn("Click a box to see its code", html)
        # it is citation 1 in the source list; the text citation after it is 2
        self.assertIn('<li id="intro--src-1">', html)
        self.assertIn('aria-label="Source 2"', html)

    def test_checker_verifies_a_node_source_like_any_citation(self):
        repo = self.project / "repo"
        sha = make_repo(repo, {"README.md": "one\ntwo\nthree\n"})
        for lines, code in (("(2, 3)", 0), ("(2, 9)", 1)):
            with self.subTest(lines=lines):
                project = self.project / f"p{code}"
                flow = FLOW.replace('kind: "actor"', f'kind: "actor", src: ("README.md", {lines})')
                wiki = make_wiki(project, repo, {"intro": flow + page("intro", sha, body="#diagram-figure(d)")})
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(check([str(wiki)]), code, out.getvalue())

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

    def test_steps_and_cases_say_what_they_highlight(self):
        result, dist = self.compile(f"#walkthrough(d, {STEPS})")
        self.assertEqual(result.returncode, 0, result.stderr)
        html = (dist / "intro.html").read_text()
        self.assertEqual(text_versions(html)[1:], ["Highlighted: Alpha.", "Highlighted: Alpha to Beta."])
        result, dist = self.compile('#compare(d, cases: ((title: [One], node: "a"), '
                                    '(title: [Two], routes: (("a", "b"), ("b", "a")))))')
        self.assertEqual(result.returncode, 0, result.stderr)
        html = (dist / "intro.html").read_text()
        self.assertEqual(html.count("<svg"), 2)
        self.assertEqual(text_versions(html)[1:], ["Highlighted: Alpha.", "Highlighted: Alpha to Beta; Beta to Alpha."])

    def test_the_text_version_is_neither_a_claim_nor_search_text(self):
        steps = STEPS.replace("[First.]", '[First.#src("README.md", lines: 1)]')
        result, dist = self.compile(f'#walkthrough(d, {steps})\n\n#diagram-figure(d)\n#src("README.md", lines: 2)')
        self.assertEqual(result.returncode, 0, result.stderr)
        html = (dist / "intro.html").read_text()
        step, after = extract_claims(html)
        self.assertEqual(step.claim, 'Step "A": First.')
        self.assertNotIn("Highlighted", step.context)    # the block's text is part of the claim's id
        self.assertNotIn("as text", after.claim)       # a marker after a diagram claims the figure, not its text version
        self.assertNotIn("Highlighted", " ".join(s["text"] for s in page_sections(html)))

    def test_dark_theme_recolours_the_palette_instead_of_inverting(self):
        result, dist = self.compile("#diagram-figure(d, caption: [Flow])")
        self.assertEqual(result.returncode, 0, result.stderr)
        css = (dist / "typlore.css").read_text()
        self.assertIn('.tl-diagram svg [fill="#dbeafe"]', css)  # actor fill
        self.assertIn("var(--tl-darkness, 0%)", css)
        self.assertIn('fill="#dbeafe"', (dist / "intro.html").read_text())


if __name__ == "__main__":
    unittest.main()
