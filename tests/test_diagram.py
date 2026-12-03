import json
import re
import subprocess
import unittest
from typing import Any

from helpers import ROOT, SHA, build, captured, colour_rules, drawings, make_repo, make_wiki, page, painted, temp_dir, text_versions
from typlore.run import main as check
from typlore.claims import extract_claims
from typlore.search import page_sections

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

# The kit's colours, each (light, dark), typed by hand: a kind's fill and outline, then the roles every kind shares.
KINDS = {
    "actor": (("#dbeafe", "#1c3554"), ("#3b7fc4", "#7db4e6")),
    "component": (("#d5f5e6", "#143a2c"), ("#2f8a63", "#6fd1a4")),
    "store": (("#ece4fb", "#30244a"), ("#7a55b8", "#b89be6")),
    "external": (("#fde8d8", "#462915"), ("#b8642a", "#f0a873")),
    "decision": (("#fdf3c8", "#403311"), ("#a8820c", "#e8c45a")),
    "stop": (("#fde2e5", "#471c23"), ("#b8404f", "#f08c98")),
    "note": (("#eef1f4", "#252a30"), ("#8795a3", "#7d8b99")),
}
INK, LINE, PAGE = ("#1f2933", "#e5e9ee"), ("#5f7183", "#9aabbd"), ("#fffffe", "#16181b")
BADGE, BADGE_INK = ("#2563eb", "#7db4e6"), ("#fefefe", "#0f1720")
PHASE_LINE, PHASE_INK = ("#9aa5b1", "#66727f"), ("#52606d", "#aab4bf")


class DiagramKit(unittest.TestCase):
    def setUp(self):
        self.project = temp_dir(self)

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
        self.assertIn('#tl-walk-1[data-step="2"]', html)  # the second step's lighting rule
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
        # the first case lights only node a, the second also node b, drawn with the store fill
        # nudged for the second element, #ece4fd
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
                got, out = captured(check, [str(wiki)])
                self.assertEqual(got, code, out)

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
            '(from: "a", to: "b", marks: "-"), (from: "b", to: "a", marks: "<|-|>"), (from: "a", to: "b", marks: "<-"))')
        wiki = make_wiki(self.project, self.project / "repo",
                         {"intro": flow + page("intro", SHA, body="#diagram-figure(d, caption: [Flow])")})
        result = build(wiki)
        self.assertEqual(result.returncode, 0, result.stderr)
        html = (wiki / "dist" / "intro.html").read_text()
        # Typst draws labels as glyph outlines: the drawing says nothing, so it is hidden
        self.assertEqual(len(re.findall(r'<div class="tl-drawing" aria-hidden="true"[^>]*><svg', html)), html.count("<svg"))
        (text,) = text_versions(html)
        self.assertEqual(text, "The diagram as text. Boxes: Alpha (Agent or person, in Prepare) Beta (Stored state) "
                               "Connections: Alpha to Beta: goes Beta to Alpha (dashed) Alpha, linked to Beta "
                               "Beta to Alpha and back Beta to Alpha")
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

    def test_each_key_shows_its_palette_colour_in_either_theme(self):
        # a key is a nudged copy of a palette colour: the page shows the palette colour itself,
        # light or dark, in every kind of drawing, for every key (plates included)
        flow = FLOW.replace("  edges:", '  phases: ((label: [Prepare], nodes: ("a",)),),\n  edges:')
        body = ("#diagram-figure(d, caption: [Still])\n" + f"#walkthrough(d, {STEPS})\n"
                '#compare(d, cases: ((title: [One], node: "a"), (title: [Two], node: "b")))')
        wiki = make_wiki(self.project, self.project / "repo", {"intro": flow + page("intro", SHA, body=body)})
        result = build(wiki)
        self.assertEqual(result.returncode, 0, result.stderr)
        html = (wiki / "dist" / "intro.html").read_text()
        palette = colour_rules((wiki / "dist" / "typlore.css").read_text(), ".tl-diagram")
        self.assertEqual(palette[("fill", "#dbeafe")], ("#dbeafe", "#1c3554"))   # the actor fill
        found = drawings(html)
        for sel, (keys, _) in zip(("#tl-dia-1", "#tl-walk-2", "#tl-cmp-3"), found):
            rules = colour_rules(html, sel)
            for key in keys["keys"]:
                with self.subTest(sel=sel, key=key):
                    light, dark = rules[("fill", key)]
                    self.assertEqual(rules[("stroke", key)], (light, dark))
                    self.assertEqual(palette[("fill", light)], (light, dark))
        # node a paints the actor fill nudged by one step, and shows the actor fill; a plate shows the page's colour
        self.assertIn('fill="#dbeaff"', html)
        self.assertNotIn('fill="#dbeafe"', html)
        still = colour_rules(html, "#tl-dia-1")
        self.assertEqual(still[("fill", "#dbeaff")], ("#dbeafe", "#1c3554"))
        plate = next(c for c, (_, role) in found[0][0]["keys"].items() if role == "plate")
        self.assertEqual(still[("fill", plate)], ("#fffffe", "#16181b"))

    def test_each_part_of_a_flow_shows_the_kits_colour_for_its_role(self):
        nodes = ", ".join(f'{kind}: (pos: ({x}, 0), label: [N], kind: "{kind}")' for x, kind in enumerate(KINDS))
        result, dist = self.compile(f'#diagram-figure(flow(nodes: ({nodes}), edges: (("actor", "component", [goes]),), '
                                    'phases: ((label: [Prepare], nodes: ("actor",)),)))')
        self.assertEqual(result.returncode, 0, result.stderr)
        html = (dist / "intro.html").read_text()
        (keys, _), = drawings(html)
        rules = colour_rules(html, "#tl-dia-1")
        shown = {(keys["elements"][owner][1], role): rules[("fill", key)] for key, (owner, role) in keys["keys"].items()}
        expected = {("actor → component", "line"): LINE, ("actor → component", "ink"): INK, ("actor → component", "plate"): PAGE,
                    ("Prepare", "line"): PHASE_LINE, ("Prepare", "ink"): PHASE_INK, ("Prepare", "plate"): PAGE}
        for kind, (fill, stroke) in KINDS.items():
            expected |= {(kind, "fill"): fill, (kind, "stroke"): stroke, (kind, "ink"): INK,
                         (kind, "badge"): BADGE, (kind, "badge-ink"): BADGE_INK}
        self.assertEqual(shown, expected)

    def test_a_walkthrough_and_a_compare_of_a_flow_four_columns_wide_are_stacked(self):
        wide = '#let wide = flow(nodes: (a: (pos: (0, 0), label: [A]), b: (pos: (3, 0), label: [B])), edges: (("a", "b"),))\n'
        result, dist = self.compile(wide + f'#walkthrough(d, {STEPS})\n#walkthrough(wide, steps: ((node: "a", body: [x]),))\n'
                                    '#compare(wide, cases: ((title: [One], node: "a"), (title: [Two], node: "b")))')
        self.assertEqual(result.returncode, 0, result.stderr)
        layouts = re.findall(r'class="tl-diagram tl-(walk|compare) tl-\1-(\w+)"', (dist / "intro.html").read_text())
        self.assertEqual(layouts, [("walk", "side"), ("walk", "stack"), ("compare", "stack")])

    def test_every_drawing_maps_each_colour_it_paints_to_an_element_and_a_role(self):
        flow = FLOW.replace("  edges:", '  phases: ((label: [Prepare _it_], nodes: ("a",)),),\n  edges:')
        body = ("#diagram-figure(d, caption: [Still])\n" + f"#walkthrough(d, {STEPS})\n"
                '#compare(d, cases: ((title: [One], node: "a"), (title: [Two], node: "b")))')
        wiki = make_wiki(self.project, self.project / "repo", {"intro": flow + page("intro", SHA, body=body)})
        result = build(wiki)
        self.assertEqual(result.returncode, 0, result.stderr)
        found = drawings((wiki / "dist" / "intro.html").read_text())
        self.assertEqual(len(found), 4)   # the still, the walkthrough, and the compare's two cases
        for keys, svg in found:
            self.assertEqual(keys["elements"], [["node", "a"], ["node", "b"], ["edge", "a → b"], ["phase", "Prepare it"]])
            self.assertLessEqual(painted(svg), set(keys["keys"]))
            roles = {tuple(keys["keys"][c]) for c in painted(svg)}
            # the plates under the edge's and the phase's labels are their own, not the page's colour
            self.assertLessEqual({(0, "fill"), (0, "ink"), (2, "line"), (2, "ink"), (2, "plate"),
                                  (3, "line"), (3, "ink"), (3, "plate")}, roles)

    def test_dimming_spares_the_plates_and_lighting_shows_a_part_whole(self):
        flow = FLOW.replace("  edges:", '  phases: ((label: [Prepare], nodes: ("a",)),),\n  edges:')
        body = (f"#walkthrough(d, {STEPS})\n"
                '#compare(d, cases: ((title: [One], node: "a"), (title: [Two], node: "b")))')
        wiki = make_wiki(self.project, self.project / "repo", {"intro": flow + page("intro", SHA, body=body)})
        self.assertEqual(build(wiki).returncode, 0)
        html = (wiki / "dist" / "intro.html").read_text()
        keys = drawings(html)[0][0]["keys"]
        key = {tuple(v): c for c, v in keys.items()}   # (element, role) -> its colour
        plates = sorted(c for c, (_, role) in keys.items() if role == "plate")
        self.assertEqual(plates, ["#fffffa", "#fffffb"])   # the page's #fffffe, nudged for edge 0 and phase 0
        lines = html.splitlines()
        # the walkthrough's and the compare's dimming: never a plate (it keeps hiding what it covers)
        spared = ' svg :is(path, use):not(defs *):not([fill="#fffffb"], [fill="#fffffa"], [fill="#fffffe"])'
        self.assertEqual([line for line in lines if "opacity: 0.18" in line],
                         ['#tl-walk-1[data-step]:not([data-step="0"])' + spared + " { opacity: 0.18; }"])
        self.assertEqual([line for line in lines if "opacity: 0.22" in line],
                         ["#tl-cmp-2 .tl-compare-case" + spared + " { opacity: 0.22; }"])
        # the walkthrough's first step and the compare's first case light node a: its box and label
        # by their fill, and its phase's outline and label
        for lit in (next(line for line in lines if line.startswith('#tl-walk-1[data-step="1"]') and "opacity: 1" in line),
                    next(line for line in lines if line.startswith("#tl-cmp-2-1.") and "opacity: 1" in line)):
            for part in (f'[fill="{key[0, "fill"]}"]', f'[fill="{key[0, "ink"]}"]',
                         f'[stroke="{key[3, "line"]}"]', f'[fill="{key[3, "ink"]}"]'):
                self.assertIn(part, lit)
            self.assertNotIn(key[1, "fill"], lit)   # node b stays dim

    def test_a_step_widens_the_line_of_each_edge_it_lights_not_its_plate(self):
        result, dist = self.compile(f"#walkthrough(d, {STEPS})")
        self.assertEqual(result.returncode, 0, result.stderr)
        html = (dist / "intro.html").read_text()
        wider = re.findall(r'#tl-walk-1\[data-step="2"\][^{}]*\{ stroke-width: [^}]*\}', html)
        # the route a -> b widens a's and b's outlines and edge 0's line: #3b7fc4, #7a55b8 and
        # #5f7183 nudged by elements 0, 1 and 2. Edge 0's plate (#fffffe nudged down to #fffffb) only
        # hides what its label covers, so it is spared, never widened.
        self.assertEqual(wider, ['#tl-walk-1[data-step="2"]:not([data-step="0"]) svg :is(path, use):not(defs *)'
                                 ':not([fill="#fffffb"], [fill="#fffffe"])'
                                 ':is([stroke="#3b7fc5"], [stroke="#7a55ba"], [stroke="#5f7186"]) { stroke-width: 1.8px; }'])

    def test_a_drawing_has_at_most_255_parts(self):
        # each part paints its own copy of each colour, a step apart in one channel: 255 fit
        def flow(edges: int) -> str:
            return ('#let d = flow(nodes: (a: (pos: (0, 0), label: [A]), b: (pos: (1, 0), label: [B])), '
                    'edges: (' + '("a", "b"),' * edges + '))\n#diagram-figure(d)')
        result, dist = self.compile(flow(253))
        self.assertEqual(result.returncode, 0, result.stderr)
        (keys, svg), = drawings((dist / "intro.html").read_text())
        self.assertEqual(len(keys["elements"]), 255)
        self.assertEqual(len(keys["keys"]), 2 * 5 + 253 * 3)   # every key its own colour
        self.assertLessEqual(painted(svg), set(keys["keys"]))
        result, _ = self.compile(flow(254))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("a drawing has 256 parts (nodes, edges and phases, or participants and messages); "
                      "at most 255 fit; split it", result.stderr)

    def test_keys_that_would_collide_stop_the_build(self):
        # the kit's palette can't collide (each colour has its own red and green, and only blue
        # moves): two colours that differ in blue alone show the check is there
        result, _ = self.compile(
            '#import "../../src/typlore-keys.typ": colour-keys\n'
            '#let (one, two) = ((light: rgb("#102030"), dark: black), (light: rgb("#102031"), dark: black))\n'
            '#colour-keys(((id: "a", kind: "node", name: "a", roles: (fill: one)),), (one, two), one)')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("typlore: diagram colour keys collide", result.stderr)

    def test_a_phase_is_named_by_all_its_words(self):
        flow = ('#let d = flow(\n'
                '  nodes: (a: (pos: (0, 0), label: [A]), b: (pos: (1, 0), label: [B]), c: (pos: (2, 0), label: [C]),\n'
                '          e: (pos: (3, 0), label: [E])),\n'
                '  edges: (("a", "b"), ("b", "c"), ("c", "e")),\n'
                '  phases: ((label: [Don\'t "stop"], nodes: ("a",)), (label: [#text(weight: "bold")[Build] it], nodes: ("b",)),\n'
                '           (label: [#upper[Ship] it], nodes: ("c",)), (label: box(width: 8pt, height: 6pt), nodes: ("e",))),\n'
                ')\n#diagram-figure(d)')
        result, dist = self.compile(flow)
        self.assertEqual(result.returncode, 0, result.stderr)
        (keys, _), = drawings((dist / "intro.html").read_text())
        # styled words and quotes are kept; a label of no words is named by the phase's number
        self.assertEqual([name for kind, name in keys["elements"] if kind == "phase"],
                         ['Don\'t "stop"', "Build it", "Ship it", "4"])


# The flow the scene tests ask about: Alpha and Beta are in the phase Prepare, Gamma in the phase
# Store, Loose in none. Labels, titles and bodies are plain strings, so they come back as JSON strings.
SCENES = '''
import "/typlore-diagram.typ": *
let d = flow(
  nodes: (a: (pos: (0, 0), label: "Alpha", kind: "store"), b: (pos: (1, 0), label: "Beta", kind: "actor", src: "b.py"),
          c: (pos: (2, 0), label: "Gamma", kind: "store"), x: (pos: (1, 1), label: "Loose", kind: "note")),
  edges: (("a", "b"), ("b", "c"), ("b", "x")),
  phases: ((label: "Prepare", nodes: ("a", "b")), (label: "Store", nodes: ("c",))),
)
let wide = flow(nodes: (a: (pos: (0, 0), label: "A"), b: (pos: (3, 0), label: "B")), edges: (("a", "b"),))
let steps = ((node: "a", title: "One", body: "First."), (route: ("a", "b")), (route: ("b", "c")), (node: "c"),
             (node: "x"), (nodes: ("b", "a")))
let cases = ((title: "Start", node: "a"), (title: "Rest", route: ("b", "c"), body: "Second."))
'''


def scene(code: str) -> subprocess.CompletedProcess:
    """Evaluate Typst `code` with the kit and the flows, steps and cases of SCENES in scope."""
    return subprocess.run(["typst", "eval", SCENES + code, "--root", str(ROOT / "src"), "--features", "html"],
                          capture_output=True, text=True)


def ask(code: str) -> Any:
    res = scene(code)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


class Scenes(unittest.TestCase):
    """A scene is what a figure shows, worked out once; the site and the print twin both draw it."""

    def test_each_step_puts_its_number_on_the_node_it_starts_at(self):
        # steps 1 and 2 start at a, steps 3 and 6 at b: a node carries every number that starts there
        self.assertEqual(ask("walk-scene(d, steps).badges"), {"a": [1, 2], "b": [3, 6], "c": [4], "x": [5]})
        self.assertEqual(ask("walk-scene(d, steps).steps.map(s => (s.n, s.title, s.body)).first()"), [1, "One", "First."])
        self.assertEqual(ask("walk-scene(d, steps).steps.map(s => (s.n, s.title)).last()"), [6, None])

    def test_a_phase_heads_the_first_step_of_each_run_of_steps_that_start_in_it(self):
        # Prepare heads step 1 and, after Store and a step outside every phase, step 6 again
        self.assertEqual(ask("walk-scene(d, steps).steps.map(s => s.heading)"),
                         ["Prepare", None, None, "Store", None, "Prepare"])

    def test_a_step_and_a_case_light_their_nodes_the_edges_between_them_and_their_phases(self):
        lit = {"ids": ["b", "c", "e1", "p0", "p1"], "wide": [["b", "stroke"], ["c", "stroke"], ["e1", "line"]]}
        self.assertEqual(ask("walk-scene(d, steps).steps.at(2).lit"), lit)
        self.assertEqual(ask("compare-scene(d, cases).cases.map(c => (c.n, c.title, c.body, c.lit))"),
                         [[1, "Start", None, {"ids": ["a", "p0"], "wide": [["a", "stroke"]]}], [2, "Rest", "Second.", lit]])

    def test_a_route_lights_its_edge_whichever_way_the_edge_was_declared(self):
        self.assertEqual(ask('walk-scene(d, ((route: ("b", "a")),)).steps.first().lit'),
                         {"ids": ["b", "a", "e0", "p0"], "wide": [["b", "stroke"], ["a", "stroke"], ["e0", "line"]]})

    def test_a_figure_is_stacked_when_its_flow_is_four_columns_wide_unless_the_page_says(self):
        # d's nodes span columns 0 to 2, wide's span 0 to 3
        self.assertEqual(ask('(walk-scene(d, steps), walk-scene(wide, ((node: "a"),)), '
                             'walk-scene(wide, ((node: "a"),), layout: "side"), compare-scene(d, cases), '
                             'compare-scene(wide, (cases.first(),) * 2), compare-scene(d, cases, layout: "stack")).map(s => s.layout)'),
                         ["side", "stack", "side", "side", "stack", "stack"])

    def test_a_scene_lists_the_kinds_in_the_kits_order_and_the_code_behind_nodes_only_when_it_can_be_cited(self):
        # the flow's first node is a store, but the kit's legend puts an actor first
        self.assertEqual(ask("diagram-scene(d)"), {"legend": ["actor", "store", "note"], "sourced": []})
        self.assertEqual(ask("compare-scene(d, cases, cite: (..spec) => none).sourced.map(((id, n)) => (id, n.src))"),
                         [["b", "b.py"]])

    def test_steps_and_cases_are_checked_before_anything_is_drawn(self):
        for code, message in (("walk-scene(d, ())", "typlore: walkthrough() needs steps"),
                              ('walk-scene(d, ((node: "zzz"),))', 'typlore: step names unknown node "zzz"'),
                              ("compare-scene(d, cases.slice(0, 1))", "typlore: compare() needs two or more cases"),
                              ('compare-scene(d, (cases.first(), (node: "b")))', "typlore: every compare() case needs a title")):
            with self.subTest(code=code):
                res = scene(code)
                self.assertNotEqual(res.returncode, 0)
                self.assertIn(message, res.stderr)

    def test_a_node_named_like_an_edge_or_a_phase_and_a_phase_misplaced_or_empty_are_errors(self):
        one = 'a: (pos: (0, 0), label: "A")'
        for code, message in (
            ('flow(nodes: (e1: (pos: (0, 0), label: "A")))',
             "typlore: node id e1 is reserved (e<n> and p<n> name edges and phases)"),
            ('flow(nodes: (p12: (pos: (0, 0), label: "A")))',
             "typlore: node id p12 is reserved (e<n> and p<n> name edges and phases)"),
            (f'flow(nodes: ({one}), phases: ((label: "P", nodes: ("a",), at: "middle"),))',
             'typlore: a phase\'s at: is "top" or "bottom"'),
            (f'flow(nodes: ({one}), phases: ((label: "P", nodes: ()),))',
             "typlore: a phase is (label: [...], nodes: (ids))"),
        ):
            with self.subTest(code=code):
                res = scene(code)
                self.assertEqual(res.returncode, 1)
                self.assertEqual([line for line in res.stderr.splitlines() if line.startswith("error")],
                                 ["error: assertion failed: " + message])
        self.assertEqual(ask('flow(nodes: (e: (pos: (0, 0), label: "A"), p1x: (pos: (1, 0), label: "B"))).nodes.keys()'),
                         ["e", "p1x"])


if __name__ == "__main__":
    unittest.main()
