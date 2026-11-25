"""Unit tests for typlore_claims: which text each citation marker has to support."""

import unittest

import helpers  # noqa: F401  (puts src/ on the path)
from typlore_claims import extract_claims


def mark(n: int) -> str:
    return f'<sup class="tl-cite"><a href="#s{n}" aria-label="Source {n}">[{n}]</a></sup>'


def claims(html: str) -> dict[int, object]:
    return {c.n: c for c in extract_claims(html)}


class ClaimText(unittest.TestCase):
    def test_a_marker_claims_the_text_since_the_marker_before_it(self):
        found = claims(f"<p>Alpha runs first. {mark(1)} Beta waits, then runs. {mark(2)}</p>")
        self.assertEqual(found[1].claim, "Alpha runs first.")
        self.assertEqual(found[2].claim, "Beta waits, then runs.")
        self.assertEqual(found[2].context, "Alpha runs first. Beta waits, then runs.")

    def test_a_claim_that_is_the_whole_block_has_no_separate_context(self):
        self.assertEqual(claims(f"<p>Alpha runs first. {mark(1)}</p>")[1].context, "")

    def test_markers_side_by_side_form_one_group_with_one_claim(self):
        found = claims(f"<p>Alpha runs first. {mark(1)} {mark(2)} Beta waits. {mark(3)}</p>")
        self.assertEqual(found[2].claim, "Alpha runs first.")
        self.assertEqual([found[n].group for n in (1, 2, 3)], [1, 1, 3])

    def test_each_list_item_is_its_own_block(self):
        found = claims(f"<ul><li>One. {mark(1)}<ul><li>Inner. {mark(2)}</li></ul></li><li>Two. {mark(3)}</li></ul>")
        self.assertEqual([found[n].claim for n in (1, 2, 3)], ["One.", "Inner.", "Two."])

    def test_code_keeps_its_backticks_and_styles_are_ignored(self):
        found = claims(f"<p>Runs <code>gh api</code> only.<style>p {{ color: red }}</style> {mark(1)}</p>")
        self.assertEqual(found[1].claim, "Runs `gh api` only.")

    def test_a_step_title_is_named_as_a_label(self):
        found = claims(f'<ol><li data-step="1"><strong>Guard <code>x</code></strong>Refuses writes. {mark(1)}</li></ol>')
        self.assertEqual(found[1].claim, 'Step "Guard `x`": Refuses writes.')

    def test_the_nearest_heading_above_is_recorded(self):
        found = claims(f"<h2>Page</h2><h3>Why wait?</h3><p>It waits. {mark(1)}</p><h3>Next</h3>")
        self.assertEqual(found[1].heading, "Why wait?")

    def test_the_source_list_is_not_a_claim(self):
        html = f'<p>It waits. {mark(1)}</p><section class="tl-sources"><ol><li id="s1">a.py lines 1</li></ol></section>'
        self.assertEqual(list(claims(html)), [1])


class TablesAndFigures(unittest.TestCase):
    TABLE = ("<table><thead><tr><th>Answer</th><th>Action{head}</th></tr></thead><tbody>"
             "<tr><td>502</td><td>Stop. {cell}</td></tr><tr><td>200</td><td>Return it.</td></tr></tbody></table>{after}")

    def test_a_body_cell_comes_with_its_row_and_the_header(self):
        found = claims(self.TABLE.format(head="", cell=mark(1), after=""))
        self.assertEqual(found[1].claim, "Stop.")
        self.assertEqual(found[1].context, "Answer | Action\n502 | Stop.")

    def test_a_header_cell_comes_with_the_whole_table(self):
        found = claims(self.TABLE.format(head=mark(1), cell="", after=""))
        self.assertEqual(found[1].claim, "Action")
        self.assertEqual(found[1].context, "Answer | Action\n502 | Stop.\n200 | Return it.")

    def test_a_marker_on_its_own_line_claims_the_table_before_it(self):
        found = claims(self.TABLE.format(head="", cell="", after=f"<p>{mark(1)}</p>"))
        self.assertEqual(found[1].claim, "Answer | Action\n502 | Stop.\n200 | Return it.")

    def test_a_node_link_claims_its_box_and_shows_the_figure_caption(self):
        html = ('<div class="tl-diagram"><figure><svg><text>ignored</text></svg>'
                "<figcaption>One call, start to end.</figcaption></figure>"
                '<span class="tl-node-sources"><a class="tl-node-src" aria-label="Source 4" '
                'data-tl-keys="#fff">Queue and<br>lock</a></span></div>')
        found = claims(html)[4]
        self.assertEqual((found.kind, found.claim), ("node", "Diagram box: Queue and lock"))
        self.assertEqual(found.context, "One call, start to end.")


if __name__ == "__main__":
    unittest.main()
