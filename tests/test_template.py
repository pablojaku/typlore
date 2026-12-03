import re
import subprocess
import unittest
from pathlib import Path

from helpers import SHA, build, make_wiki, page, temp_dir

class Template(unittest.TestCase):
    def setUp(self):
        self.project = temp_dir(self)

    def compile_pages(self, **pages: str) -> tuple[subprocess.CompletedProcess, Path]:
        self.builds = getattr(self, "builds", 0) + 1  # a fresh project per call
        project = self.project / f"build{self.builds}"
        wiki = make_wiki(project, project / "repo", pages)
        return build(wiki), wiki / "dist"

    def html(self, dist: Path, name: str) -> str:
        return (dist / f"{name}.html").read_text()

    def test_short_commit_is_a_compile_error(self):
        result, _ = self.compile_pages(intro=page("intro", "811ed51"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("full 40-character SHA", result.stderr)

    def test_unknown_layer_is_a_compile_error(self):
        result, _ = self.compile_pages(intro=page("intro", SHA, layer="L9"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("layer must be one of", result.stderr)

    def test_an_example_shows_what_goes_in_beside_what_comes_out(self):
        body = '#example(caption: [One run])[`ghr status`][A table of buckets.]'
        result, dist = self.compile_pages(intro=page("intro", SHA, body=body))
        self.assertEqual(result.returncode, 0, result.stderr)
        html = self.html(dist, "intro")
        self.assertIn('<figure class="tl-example">', html)
        sides = re.findall(r'<p class="tl-example-label">([^<]+)</p>', html)
        self.assertEqual(sides, ["What goes in", "What comes out"])
        self.assertLess(html.index("ghr status"), html.index("A table of buckets."))
        self.assertIn("<figcaption>One run</figcaption>", html)

    def test_an_example_outside_a_page_is_a_compile_error(self):
        result, _ = self.compile_pages(intro=page("intro", SHA) + "#example[in][out]\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("example() must be used inside wiki-page", result.stderr)

    def test_link_to_a_page_renders_its_title(self):
        result, dist = self.compile_pages(
            intro=page("intro", SHA, body="Read @deep."),
            deep=page("deep", SHA, layer="L1", up="<intro>"),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('<a href="deep.html#deep">Page deep</a>', self.html(dist, "intro"))
        self.assertIn("Step back:", self.html(dist, "deep"))

    def test_citations_number_per_page_and_list_their_sources(self):
        body = 'One.#src("a.md", lines: 5) Two.#src("b.md", lines: (2, 4))'
        result, dist = self.compile_pages(intro=page("intro", SHA, body=body),
                                          other=page("other", SHA, body='X.#src("c.md")'))
        self.assertEqual(result.returncode, 0, result.stderr)
        intro, other = self.html(dist, "intro"), self.html(dist, "other")
        shown = r'<sup class="tl-cite"><a [^>]*aria-label="Source (\d+)"[^>]*>\[(\d+)\]</a></sup>'
        self.assertEqual(re.findall(shown, intro), [("1", "1"), ("2", "2")])
        self.assertIn("line 5 at", intro)
        self.assertIn("lines 2–4 at", intro)
        self.assertEqual(re.findall(shown, other), [("1", "1")])
        self.assertEqual(re.findall(r'<li id="([^"]+)"', other), ["other--src-1"])

    def test_citation_opens_its_source_and_carries_a_preview(self):
        body = 'One.#src("docs/a.md", lines: (2, 4))'
        result, dist = self.compile_pages(intro=page("intro", SHA, body=body))
        self.assertEqual(result.returncode, 0, result.stderr)
        intro = self.html(dist, "intro")
        self.assertIn(f'href="source/{SHA}/docs/a.md.html#L2-L4" target="_blank"', intro)
        self.assertIn(f'data-tl-preview="source/{SHA}/docs/a.md.js"', intro)
        self.assertIn('data-tl-lines="2-4"', intro)
        self.assertIn('class="tl-cite-toggle" type="button" role="switch"', intro)
        self.assertIn('class="tl-switch-knob"', intro)
        self.assertIn('<script src="typlore.js"></script>', intro)
        self.assertTrue((dist / "typlore.js").is_file())

    def test_cited_paths_are_percent_encoded_in_links(self):
        body = 'One.#src("C#/a b?.cs", lines: 1) Two.#src("docs/ü%.md", lines: 1)'
        result, dist = self.compile_pages(intro=page("intro", SHA, body=body))
        self.assertEqual(result.returncode, 0, result.stderr)
        intro = self.html(dist, "intro")
        self.assertIn(f'href="source/{SHA}/C%23/a%20b%3F.cs.html#L1-L1"', intro)
        self.assertIn(f'data-tl-preview="source/{SHA}/C%23/a%20b%3F.cs.js"', intro)
        self.assertIn(f'href="source/{SHA}/docs/%C3%BC%25.md.html#L1-L1"', intro)
        self.assertIn("C#/a b?.cs · line 1", intro)  # the label shows the real name

    def test_a_byte_below_16_in_a_cited_path_keeps_both_hex_digits(self):
        body = 'One.#src("a\\tb.md", lines: 1) Two.#src("c\\rd.md", lines: 1)'
        result, dist = self.compile_pages(intro=page("intro", SHA, body=body))
        self.assertEqual(result.returncode, 0, result.stderr)
        links = re.findall(r'<sup class="tl-cite"><a href="([^"]*)"', self.html(dist, "intro"))
        self.assertEqual(links, [f"source/{SHA}/a%09b.md.html#L1-L1", f"source/{SHA}/c%0Dd.md.html#L1-L1"])

    def test_index_groups_pages_by_layer_with_summaries(self):
        result, dist = self.compile_pages(
            intro=page("intro", SHA),
            deep=page("deep", SHA, layer="L1", up="<intro>"),
            more=page("more", SHA, layer="L1"),
            code=page("code", SHA, layer="L3"),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        main = self.html(dist, "index").split('<main class="tl-main">')[1]
        self.assertEqual(re.findall(r"<h3>(.*?)</h3>", main), [
            '<span class="tl-layer tl-l0">L0 · What</span> Anyone',
            '<span class="tl-layer tl-l1">L1 · Concepts</span> An engineer new to the domain',
            '<span class="tl-layer tl-l3">L3 · Code</span> A maintainer'])
        self.assertEqual(re.findall(r"<ul>(.*?)</ul>", main), [
            '<li><a href="intro.html#intro">Page intro</a> — About intro.</li>',
            '<li><a href="deep.html#deep">Page deep</a> — About deep.</li>'
            '<li><a href="more.html#more">Page more</a> — About more.</li>',
            '<li><a href="code.html#code">Page code</a> — About code.</li>'])

    def test_figures_number_from_one_on_every_page(self):
        fig = '#concept-figure(caption: [A box])[#box(width: 20pt, height: 10pt, stroke: 1pt)]'
        result, dist = self.compile_pages(intro=page("intro", SHA, body=fig),
                                          other=page("other", SHA, body=fig))
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in ("intro", "other"):
            html = self.html(dist, name)
            self.assertIn("<svg", html)
            self.assertIn("Figure 1", html.replace("\u00a0", " "))
            self.assertNotIn("Figure 2", html.replace("\u00a0", " "))

    def test_index_title_is_the_document_title(self):
        wiki = make_wiki(self.project, self.project / "repo", {"intro": page("intro", SHA)})
        entry = wiki / "wiki.typ"
        entry.write_text(entry.read_text().replace("#index-page()", '#index-page(title: "demo wiki")'))
        result = build(wiki)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("<title>demo wiki</title>", self.html(wiki / "dist", "index"))

    def test_src_at_a_branch_name_is_a_compile_error(self):
        body = 'One.#src("a.md", lines: 1, commit: "refs/heads/main")'
        result, _ = self.compile_pages(intro=page("intro", SHA, body=body))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("src commit must be a full 40-character SHA", result.stderr)

    def test_sources_as_one_string_is_a_compile_error(self):
        result, _ = self.compile_pages(intro=page("intro", SHA, sources='("a.md")'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("trailing comma", result.stderr)

    def test_paths_outside_the_repo_or_written_two_ways_are_compile_errors(self):
        for bad in ('""', '"../x"', '"./a.md"', '"a//b"'):
            with self.subTest(path=bad):
                result, _ = self.compile_pages(intro=page("intro", SHA, body=f"One.#src({bad})"))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("src path must be repo-relative", result.stderr)
        result, _ = self.compile_pages(intro=page("intro", SHA, sources='("docs/../x",)'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no . or .. parts", result.stderr)
        result, _ = self.compile_pages(intro=page("intro", SHA, body='One.#src("a.md")', sources='("docs/",)'))
        self.assertEqual(result.returncode, 0, result.stderr)  # a folder, with its trailing /

    def errors(self, result: subprocess.CompletedProcess) -> list[str]:
        return [line for line in result.stderr.splitlines() if line.startswith("error")]

    def test_lines_that_are_not_a_range_from_1_up_are_a_compile_error(self):
        for bad in ("(0, 3)", "(5, 2)", '"x"'):
            with self.subTest(lines=bad):
                result, _ = self.compile_pages(intro=page("intro", SHA, body=f'One.#src("a.md", lines: {bad})'))
                self.assertEqual(result.returncode, 1)
                self.assertEqual(self.errors(result), [
                    "error: assertion failed: typlore: lines must be (start, end) with 1 <= start <= end"])

    def test_a_bad_slug_an_empty_summary_and_an_unknown_callout_kind_are_compile_errors(self):
        for name, intro, error in (
            ("slug", page("Bad Slug", SHA),
             'typlore: slug must be lowercase letters, digits and dashes, got: "Bad Slug"'),
            ("summary", page("intro", SHA).replace('summary: "About intro."', 'summary: ""'),
             "typlore: page intro needs a one-line summary"),
            ("callout", page("intro", SHA, body='#callout(kind: "bad")[Text.]'),
             "typlore: callout kind must be note, warning or planned"),
        ):
            with self.subTest(name):
                result, _ = self.compile_pages(intro=intro)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(self.errors(result), ["error: assertion failed: " + error])

    def test_a_callout_is_titled_by_its_kind_unless_the_page_titles_it(self):
        body = ('#callout[A.] #callout(kind: "warning")[B.] #callout(kind: "planned")[C.] '
                '#callout(kind: "warning", title: [Mind the gap])[D.]')
        result, dist = self.compile_pages(intro=page("intro", SHA, body=body))
        self.assertEqual(result.returncode, 0, result.stderr)
        titled = re.findall(r'<aside class="tl-callout tl-(\w+)"><p class="tl-callout-title">([^<]*)</p>',
                            self.html(dist, "intro"))
        self.assertEqual(titled, [("note", "Note"), ("warning", "Warning"), ("planned", "Planned, not built yet"),
                                  ("warning", "Mind the gap")])

    def test_src_outside_a_page_is_a_compile_error(self):
        wiki = make_wiki(self.project, self.project / "repo", {"intro": page("intro", SHA)})
        entry = wiki / "wiki.typ"
        entry.write_text(entry.read_text() + '#document("x.html")[#src("a.md")]\n')
        result = build(wiki)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("inside wiki-page", result.stderr)


if __name__ == "__main__":
    unittest.main()
