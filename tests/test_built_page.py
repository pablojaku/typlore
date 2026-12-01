"""Tests for the built-page reader (src/typlore/built_page.py): the tree of a built page, what a
reader never sees, a marker's number, and a page's drawings."""

import unittest

from helpers import mark
from typlore.built_page import Node, all_text, clean, hidden, is_marker, marker_number, parse, walk


def tags(node: Node) -> list[str]:
    return [n.tag for n in walk(node)]


class Tree(unittest.TestCase):
    def test_text_and_elements_stay_in_page_order_and_entities_are_read(self):
        (p,) = parse("<p>One &amp; <b>two</b> three</p>").children
        self.assertEqual([c if isinstance(c, str) else c.tag for c in p.children], ["One & ", "b", " three"])
        self.assertIs(p.children[1].parent, p)

    def test_a_void_element_holds_nothing_and_an_end_tag_closes_what_is_open_inside_it(self):
        root = parse('<p>a<br>b<img src="x">c</p><div><span>d</div>e')
        p, div, tail = root.children
        self.assertEqual([c if isinstance(c, str) else c.tag for c in p.children], ["a", "br", "b", "img", "c"])
        self.assertEqual(tail, "e")                       # </div> closed the open <span> too
        self.assertEqual(tags(root), ["p", "br", "img", "div", "span"])

    def test_an_end_tag_that_opens_nothing_is_ignored(self):
        self.assertEqual(parse("<p>a</b>b</p>").children[0].children, ["a", "b"])

    def test_walk_lists_a_drawing_a_style_and_a_script_but_nothing_inside_them(self):
        root = parse("<div><svg><g><path/></g></svg><style>p{}</style><script>x</script><p><i>t</i></p></div>")
        self.assertEqual(tags(root), ["div", "svg", "style", "script", "p", "i"])

    def test_classes_are_the_words_of_the_class_attribute(self):
        (div,) = parse('<div class="tl-panel  wide">x</div>').children
        self.assertEqual(div.classes, {"tl-panel", "wide"})
        self.assertEqual(parse("<div>x</div>").children[0].classes, set())


class WhatAReaderSees(unittest.TestCase):
    def test_styles_scripts_drawings_source_lists_and_text_versions_are_hidden(self):
        for html in ("<style>p{}</style>", "<script>x</script>", "<svg></svg>", "<template>x</template>",
                     '<section class="tl-sources">x</section>', '<ul class="tl-node-sources"></ul>',
                     '<div class="tl-sr">x</div>'):
            with self.subTest(html):
                self.assertTrue(hidden(parse(html).children[0]))
        for html in ("<p>x</p>", '<div class="tl-panel">x</div>', '<sup class="tl-cite">x</sup>'):
            with self.subTest(html):
                self.assertFalse(hidden(parse(html).children[0]))

    def test_all_text_leaves_out_markers_hidden_parts_and_what_skip_accepts(self):
        root = parse(f'<main><h2>Why wait?</h2><p>It waits {mark(1)}.</p><nav>Menu</nav>'
                     '<div class="tl-sr">Boxes: a.</div><svg><text>drawn</text></svg><style>p{}</style>'
                     '<ul><li>One</li><li>Two</li></ul></main>')
        self.assertEqual(all_text(root), "Why wait? It waits. Menu One Two")
        self.assertEqual(all_text(root, skip=lambda n: n.tag in ("nav", "h2")), "It waits. One Two")

    def test_clean_makes_one_line_with_no_space_before_punctuation(self):
        self.assertEqual(clean("  It\n waits  , then\truns ( fast ) .  "), "It waits, then runs ( fast).")


class Markers(unittest.TestCase):
    def test_a_marker_is_a_sup_with_the_marker_class(self):
        self.assertTrue(is_marker(parse(mark(4)).children[0]))
        self.assertFalse(is_marker(parse('<sup>2</sup>').children[0]))
        self.assertFalse(is_marker(parse('<span class="tl-cite">[1]</span>').children[0]))

    def test_a_markers_number_is_the_one_its_links_label_ends_with(self):
        self.assertEqual(marker_number(parse(mark(12)).children[0]), 12)
        shown_differs = '<sup class="tl-cite"><a aria-label="Source 7">[9]</a></sup>'
        self.assertEqual(marker_number(parse(shown_differs).children[0]), 7)     # the label, not the text shown
        node_link = '<a class="tl-node-src" aria-label="Source 3" data-tl-keys="#fff">Queue</a>'
        self.assertEqual(marker_number(parse(node_link).children[0]), 3)

    def test_a_markers_link_is_found_however_deep_it_sits(self):
        deeper = '<sup class="tl-cite"><span><a aria-label="Source 3">[3]</a></span></sup>'
        self.assertEqual(marker_number(parse(deeper).children[0]), 3)

    def test_space_after_the_number_in_the_label_is_ignored(self):
        trailing = '<sup class="tl-cite"><a aria-label="Source 3 ">[3]</a></sup>'
        self.assertEqual(marker_number(parse(trailing).children[0]), 3)

    def test_a_marker_with_no_link_or_no_number_has_none(self):
        for html in ('<sup class="tl-cite">[1]</sup>', '<sup class="tl-cite"><a>[1]</a></sup>',
                     '<sup class="tl-cite"><a aria-label="Source">[1]</a></sup>',
                     '<sup class="tl-cite"><a aria-label="3 sources">[1]</a></sup>'):
            with self.subTest(html):
                self.assertIsNone(marker_number(parse(html).children[0]))


if __name__ == "__main__":
    unittest.main()
