"""Tests for the colour keys (src/typlore-keys.typ), through the interface a figure uses. The
drawing here is a stand-in: two boxes and a line drawn with plain rectangles, so neither a flow
nor a sequence is involved."""

import html as html_lib
import json
import re
import shutil
import subprocess
import unittest
from typing import Any

from helpers import ROOT, colour_rules, painted, temp_dir

SRC = ROOT / "src"

# Elements a, b (boxes) and e0 (a line with a plate), in the kit's own palette colours. Their keys,
# worked out by hand (blue moves by the element's number plus one, down when it would pass ff):
#   a:  fill #dbeafe -> #dbeaff, ink #1f2933 -> #1f2934
#   b:  fill #dbeafe -> #dbeafc, ink #1f2933 -> #1f2935
#   e0: line #5f7183 -> #5f7186, plate #fffffe -> #fffffb
STAND_IN = '''
import "/typlore-keys.typ": *
let c(light, dark) = (light: rgb(light), dark: rgb(dark))
let (fill, ink, line, plate) = (c("#dbeafe", "#1c3554"), c("#1f2933", "#e5e9ee"), c("#5f7183", "#9aabbd"), c("#fffffe", "#16181b"))
let elements = (
  (id: "a", kind: "node", name: "a", roles: (fill: fill, ink: ink)),
  (id: "b", kind: "node", name: "b", roles: (fill: fill, ink: ink)),
  (id: "e0", kind: "edge", name: "a → b", roles: (line: line, plate: plate)),
)
let keys = colour-keys(elements, (fill, ink, line, plate), plate)
let draw(paint) = stack(dir: ltr, spacing: 4pt,
  rect(width: 20pt, height: 10pt, fill: paint("a", "fill"), stroke: paint("a", "ink")),
  rect(width: 20pt, height: 10pt, fill: paint("e0", "plate"), stroke: paint("e0", "line")),
  rect(width: 20pt, height: 10pt, fill: paint("b", "fill"), stroke: paint("b", "ink")))
'''
SPARED = ':not([fill="#fffffb"], [fill="#fffffe"])'   # e0's plate, and the palette's own
SHAPES = " svg :is(path, use):not(defs *)" + SPARED


def run(code: str) -> subprocess.CompletedProcess:
    """Evaluate Typst `code` with the colour keys and the stand-in drawing in scope."""
    return subprocess.run(["typst", "eval", STAND_IN + code, "--root", str(SRC), "--features", "html"],
                          capture_output=True, text=True)


def ask(code: str) -> Any:
    res = run(code)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


class ColourKeys(unittest.TestCase):
    def test_each_element_gets_keys_of_its_own_with_its_first_role_first(self):
        # typlore.js sits a node's code next to the shape painted with the link's first key
        self.assertEqual(ask('("a", "b", "e0").map(id => keys-of(keys, id))'),
                         [["#dbeaff", "#1f2934"], ["#dbeafc", "#1f2935"], ["#5f7186", "#fffffb"]])

    def test_the_drawing_is_painted_with_its_keys_and_carries_their_map(self):
        project = temp_dir(self)
        shutil.copy(SRC / "typlore-keys.typ", project)
        (project / "page.typ").write_text("#{" + STAND_IN + "key-drawing(keys, draw)\n}\n", encoding="utf-8")
        res = subprocess.run(["typst", "compile", "page.typ", "page.html", "-f", "html", "--features", "html"],
                             cwd=project, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)
        page = (project / "page.html").read_text(encoding="utf-8")
        # the layout check finds a drawing by this div and reads the map from it (layout.py)
        (key_map, svg), = re.findall(r'<div class="tl-drawing" aria-hidden="true" data-tl-key-map="([^"]*)">\s*(<svg\b.*?</svg>)',
                                     page, re.S)
        self.assertEqual(json.loads(html_lib.unescape(key_map)), {
            "elements": [["node", "a"], ["node", "b"], ["edge", "a → b"]],
            "keys": {"#dbeaff": [0, "fill"], "#1f2934": [0, "ink"], "#dbeafc": [1, "fill"], "#1f2935": [1, "ink"],
                     "#5f7186": [2, "line"], "#fffffb": [2, "plate"]}})
        self.assertEqual(painted(svg), {"#dbeaff", "#1f2934", "#dbeafc", "#1f2935", "#5f7186", "#fffffb"})

    def test_each_key_shows_its_palette_colour_in_either_theme(self):
        rules = colour_rules("\n".join(ask('key-css("#x", keys)')), "#x")
        shown = {"#dbeaff": ("#dbeafe", "#1c3554"), "#dbeafc": ("#dbeafe", "#1c3554"),
                 "#1f2934": ("#1f2933", "#e5e9ee"), "#1f2935": ("#1f2933", "#e5e9ee"),
                 "#5f7186": ("#5f7183", "#9aabbd"), "#fffffb": ("#fffffe", "#16181b")}
        self.assertEqual(rules, {(attr, key): pair for key, pair in shown.items() for attr in ("fill", "stroke")})

    def test_a_selector_matches_everything_the_named_elements_painted(self):
        self.assertEqual(ask('key-sel(keys, ("b", "e0"))'),
                         ':is([fill="#dbeafc"], [stroke="#dbeafc"], [fill="#1f2935"], [stroke="#1f2935"], '
                         '[fill="#5f7186"], [stroke="#5f7186"], [fill="#fffffb"], [stroke="#fffffb"])')

    def test_dimming_spares_every_plate_and_the_glyph_outlines(self):
        self.assertEqual(ask('key-dim("#x .case", keys, "0.22")'), "#x .case" + SHAPES + " { opacity: 0.22; }")
        # a drawing with no plate of its own still spares the palette's plate colour
        self.assertEqual(ask('key-dim("#x", colour-keys(elements.slice(0, 1), (fill, ink, plate), plate), "0.18")'),
                         '#x svg :is(path, use):not(defs *):not([fill="#fffffe"]) { opacity: 0.18; }')

    def test_lighting_shows_the_lit_elements_whole_and_widens_only_the_outlines_named(self):
        relit, wider = ask('key-light("#x-1", keys, (ids: ("a", "e0"), wide: (("a", "ink"), ("e0", "line"))))')
        self.assertEqual(relit, "#x-1" + SHAPES + ':is([fill="#dbeaff"], [stroke="#dbeaff"], [fill="#1f2934"], '
                         '[stroke="#1f2934"], [fill="#5f7186"], [stroke="#5f7186"], [fill="#fffffb"], [stroke="#fffffb"])'
                         " { opacity: 1; }")   # nothing of b's
        self.assertEqual(wider, "#x-1" + SHAPES + ':is([stroke="#1f2934"], [stroke="#5f7186"]) { stroke-width: 1.8px; }')

    def test_lighting_with_no_outline_to_widen_gives_only_the_opacity_rule(self):
        self.assertEqual(ask('key-light("#x-1", keys, (ids: ("b",), wide: ()))'),
                         ["#x-1" + SHAPES + ':is([fill="#dbeafc"], [stroke="#dbeafc"], [fill="#1f2935"], '
                          '[stroke="#1f2935"]) { opacity: 1; }'])

    def test_paper_shows_palette_colours_and_fades_what_a_case_does_not_light(self):
        # no keys on paper; a faded colour is a quarter of itself on white (Typst mixes in Oklab)
        self.assertEqual(ask('(paper-paint(elements))("b", "fill").to-hex()'), "#dbeafe")
        lit = 'paper-paint(elements, lit: (ids: ("a",), wide: (("a", "ink"),)))'
        self.assertEqual(ask(f'(("a", "fill"), ("b", "fill"), ("e0", "line")).map(p => ({lit})(..p).to-hex())'),
                         ["#dbeafe", "#f6faff", "#d5dadf"])

    def test_two_elements_whose_keys_meet_stop_the_build(self):
        # element 0's #102030 moves up 1 and element 1's #10202f up 2: both land on #102031,
        # which is no palette colour, so only the keys meet each other
        res = run('let (one, two) = (c("#102030", "#000000"), c("#10202f", "#000000"))\n'
                  'colour-keys(((id: "a", kind: "node", name: "a", roles: (fill: one)),\n'
                  '  (id: "b", kind: "node", name: "b", roles: (fill: two))), (one, two), one)')
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("typlore: diagram colour keys collide", res.stderr)


if __name__ == "__main__":
    unittest.main()
