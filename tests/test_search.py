"""Also covers navigation in a bundle build: the sidebar and the pager."""

import json
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, SHA, build, captured, make_repo, make_wiki, mark, page, temp_dir
from typlore.run import main as check
from typlore.search import INDEX, build_index, page_sections, write_search

PAGE = f"""<html><body><header class="tl-site"><a href="index.html">demo wiki</a></header>
<div class="tl-layout"><nav class="tl-sidebar"><a href="other.html">Other page</a></nav>
<main class="tl-main"><h2 id="intro">What is it?</h2>
<section class="tl-answer"><p>It waits its turn. {mark(1)}</p><ul><li>One reason.</li></ul></section>
<section class="tl-panel" id="intro--q1"><h3>Why wait?</h3><p>The queue is shared.</p>
<aside class="tl-callout"><p class="tl-callout-title">Note</p><p>Inside the panel.</p></aside>
<svg><text>drawn label</text></svg></section>
<aside class="tl-callout tl-warning"><p class="tl-callout-title">Known limit</p><p>Roughly in order.</p></aside>
<nav class="tl-pager"><a href="other.html">Next Other page</a></nav>
<section class="tl-sources"><ol><li>a.py lines 1</li></ol></section></main></div></body></html>"""


class Sections(unittest.TestCase):
    def test_a_page_splits_into_its_top_its_panels_and_its_callouts(self):
        top, panel, callout = page_sections(PAGE)
        self.assertEqual(top, {"id": "", "heading": "", "text": "It waits its turn. One reason."})
        self.assertEqual(panel, {"id": "intro--q1", "heading": "Why wait?",
                                 "text": "The queue is shared. Note Inside the panel."})
        self.assertEqual(callout, {"id": "", "heading": "Known limit", "text": "Roughly in order."})

    def test_navigation_sources_markers_and_drawings_are_not_indexed(self):
        text = json.dumps(page_sections(PAGE))
        for unwanted in ("Other page", "a.py", "[1]", "drawn label", "demo wiki"):
            self.assertNotIn(unwanted, text)

    def test_only_what_is_inside_main_is_the_top_of_the_page(self):
        html = ("<html><head><title>T</title></head><body><header>SITENAME</header>"
                "<main>The answer.</main></body></html>")
        self.assertEqual(page_sections(html), [{"id": "", "heading": "", "text": "The answer."}])

    def test_a_page_with_nothing_to_search_still_has_its_top_section(self):
        self.assertEqual(page_sections("<main></main>"), [{"id": "", "heading": "", "text": ""}])

    def test_a_panel_with_only_a_heading_or_only_text_is_kept_and_an_empty_one_is_dropped(self):
        html = ('<main><section class="tl-panel" id="p"><h3>Head</h3></section>'
                '<section class="tl-panel" id="q"><p>Words.</p></section>'
                '<section class="tl-panel" id="e"></section></main>')
        self.assertEqual(page_sections(html), [{"id": "", "heading": "", "text": ""},
                                               {"id": "p", "heading": "Head", "text": ""},
                                               {"id": "q", "heading": "", "text": "Words."}])

    def test_a_callout_deep_inside_a_panel_is_part_of_the_panel_only(self):
        html = ('<main><section class="tl-panel" id="p"><h3>Why?</h3><div><aside class="tl-callout">'
                '<p class="tl-callout-title">Note</p><p>Deep inside.</p></aside></div></section></main>')
        self.assertEqual(page_sections(html), [{"id": "", "heading": "", "text": ""},
                                               {"id": "p", "heading": "Why?", "text": "Note Deep inside."}])

    def test_a_heading_that_is_not_first_stays_in_the_panels_text(self):
        html = '<main><section class="tl-panel" id="p"><p>Lead in.</p><h3>Head</h3><p>Body.</p></section></main>'
        self.assertEqual(page_sections(html), [{"id": "", "heading": "", "text": ""},
                                               {"id": "p", "heading": "Head", "text": "Lead in. Head Body."}])

    def test_the_index_lists_pages_in_reading_order(self):
        pages = [{"slug": "deep", "title": "Deep", "layer": "L2", "summary": "s"},
                 {"slug": "intro", "title": "Intro", "layer": "L0", "summary": "t"},
                 {"slug": "unbuilt", "title": "Gone", "layer": "L1", "summary": "u"}]
        index = build_index(pages, {"deep": PAGE, "intro": PAGE})
        self.assertEqual([p["slug"] for p in index["pages"]], ["intro", "deep"])
        self.assertEqual(index["pages"][0]["sections"][1]["heading"], "Why wait?")


class BundleNavigation(unittest.TestCase):
    """A real typst build: what the reader gets without any script."""

    def setUp(self):
        self.project = temp_dir(self)
        body = "Text.\n#panel[Why wait?][Because.]\n#panel[And then?][It calls.]"
        self.wiki = make_wiki(self.project, self.project / "repo", {
            "deep": page("deep", SHA, layer="L2", up="<intro>", body=body),   # included first, read last
            "intro": page("intro", SHA),
            "mid": page("mid", SHA, layer="L1", up="<intro>"),
        })
        result = build(self.wiki)
        self.assertEqual(result.returncode, 0, result.stderr)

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

    def test_links_are_relative_so_the_site_works_under_any_path(self):
        for name in ("index", "mid", "deep"):
            html = self.html(name)
            self.assertNotIn('href="/', html)
            self.assertNotIn('src="/', html)
        for shipped in ("typlore.css", "typlore.js", "typlore-search.js"):
            self.assertTrue((self.wiki / "dist" / shipped).is_file(), shipped)

    def test_the_page_has_a_search_box_and_a_pages_button(self):
        intro = self.html("intro")
        self.assertIn('class="tl-search-input"', intro)
        self.assertIn('<label for="tl-nav-toggle" class="tl-nav-button">Pages</label>', intro)


class SearchIndexFile(unittest.TestCase):
    def test_the_index_is_written_compact_with_letters_as_they_are(self):
        site = temp_dir(self)
        (site / "intro.html").write_text("<main>Un café.</main>", encoding="utf-8")
        pages = [{"slug": "intro", "title": "Café", "layer": "L0", "summary": "Résumé."}]
        self.assertEqual(write_search(site, pages), 1)
        self.assertEqual((site / "search-index.js").read_text(encoding="utf-8"),
                         'window.typloreSearchIndex = {"pages":[{"slug":"intro","title":"Café","layer":"L0",'
                         '"summary":"Résumé.","sections":[{"id":"","heading":"","text":"Résumé. Un café."}]}]};\n')


class SearchIndexInTheBuild(unittest.TestCase):
    def test_a_build_writes_an_index_the_script_can_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            sha = make_repo(project / "repo", {"a.md": "one\ntwo\n"})
            body = 'It waits.#src("a.md", lines: 1)\n#panel[Why wait?][The queue is shared </script>.]'
            wiki = make_wiki(project, project / "repo", {"intro": page("intro", sha, body=body)})
            code, out = captured(check, [str(wiki), "--out", str(wiki / "dist")])
            self.assertEqual(code, 0, out)
            self.assertIn("search index written (2 sections)", out)
            text = (wiki / "dist" / INDEX).read_text()
            self.assertTrue(text.startswith("window.typloreSearchIndex = "))
            self.assertNotIn("</script>", text)      # the index is loaded as a script
            index = json.loads(text[len("window.typloreSearchIndex = "):].rstrip().rstrip(";"))
            (entry,) = index["pages"]
            self.assertEqual(entry["title"], "Page intro")
            self.assertEqual(entry["sections"][1]["id"], "intro--q1")
            self.assertIn("The queue is shared", entry["sections"][1]["text"])
            self.assertTrue(entry["sections"][0]["text"].startswith("About intro."))  # the summary

    def test_the_search_script_has_no_syntax_errors(self):
        import shutil
        import subprocess
        if not shutil.which("node"):
            self.skipTest("needs node")
        res = subprocess.run(["node", "--check", str(ROOT / "src" / "typlore-search.js")],
                             capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)


if __name__ == "__main__":
    unittest.main()
