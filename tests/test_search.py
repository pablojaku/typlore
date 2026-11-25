"""Tests for navigation in a bundle build: the sidebar and the pager."""

import tempfile
import unittest
from pathlib import Path

from helpers import make_wiki, page
from test_template import SHA, build


class BundleNavigation(unittest.TestCase):
    """A real typst build: what the reader gets without any script."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)
        body = "Text.\n#panel[Why wait?][Because.]\n#panel[And then?][It calls.]"
        self.wiki = make_wiki(self.project, self.project / "repo", {
            "deep": page("deep", SHA, layer="L2", up="<intro>", body=body),   # included first, read last
            "intro": page("intro", SHA),
            "mid": page("mid", SHA, layer="L1", up="<intro>"),
        })
        result = build(self.wiki)
        self.assertEqual(result.returncode, 0, result.stderr)

    def tearDown(self):
        self.tmp.cleanup()

    def html(self, name: str) -> str:
        return (self.wiki / "dist" / f"{name}.html").read_text()

    def test_the_sidebar_lists_every_page_by_layer_and_marks_the_open_one(self):
        mid = self.html("mid")
        nav = mid[mid.index('<nav class="tl-sidebar"'):mid.index("</nav>")]
        self.assertLess(nav.index("L0 · What"), nav.index("L1 · Concepts"))
        self.assertLess(nav.index('href="intro.html"'), nav.index('href="deep.html"'))
        self.assertIn('<a href="mid.html" class="tl-nav-current" aria-current="page">Page mid</a>', nav)
        self.assertEqual(nav.count("aria-current"), 1)
        index = self.html("index")
        self.assertIn('<a href="index.html" class="tl-nav-current" aria-current="page">Overview</a>', index)

    def test_previous_and_next_follow_reading_order_not_include_order(self):
        mid = self.html("mid")
        self.assertIn('<a href="intro.html" class="tl-pager-prev" rel="prev">', mid)
        self.assertIn('<a href="deep.html" class="tl-pager-next" rel="next">', mid)
        self.assertNotIn("tl-pager-prev", self.html("intro"))
        self.assertNotIn("tl-pager-next", self.html("deep"))

    def test_panels_get_ids_a_link_can_point_at(self):
        deep = self.html("deep")
        self.assertIn('<section class="tl-panel" id="deep--q1">', deep)
        self.assertIn('<section class="tl-panel" id="deep--q2">', deep)


if __name__ == "__main__":
    unittest.main()
