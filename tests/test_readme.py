import unittest
from pathlib import Path

from helpers import SHA, captured, make_repo, make_wiki, mark, page, script, temp_dir
from typlore.built_page import parse
from typlore.cites import Citations
from typlore.config import Config, load_config
from typlore.findings import CheckError
from typlore.markdown import Converter, code_span, escape
from typlore.readme import compose, main, write_summary

OTHER_SHA = "a" * 40

HOME = f"""<main class="tl-main"><h2>What?</h2>
<section class="tl-answer"><p>It waits <strong>its</strong> turn with <code>a_b</code> and *stars* [x] {mark(1)}. See
<a href="other.html#other">Other page</a> and <a href="https://example.com/a(b)">outside</a>.</p>
<p>Second paragraph. {mark(2)}</p>
<ul><li>One reason. {mark(3)}<ul><li>nested</li></ul></li><li>Two <svg><text>drawn</text></svg></li></ul>
<ol><li value="3">Third</li><li>Fourth</li></ol>
<p class="tl-scope">Scope: only the CLI.</p></section>
<pre><code data-lang="sh"><span style="color: red">echo</span> "a &lt; b"
  indented</code></pre>
<figure class="tl-example"><div class="tl-example-sides">
<div class="tl-example-side"><p class="tl-example-label">What goes in</p><code>run it</code> {mark(4)}</div>
<div class="tl-example-side"><p class="tl-example-label">What comes out</p><pre><code>done</code></pre></div>
</div><figcaption>A real run.</figcaption></figure>
<section class="tl-sources"><ol><li>hidden source list</li></ol></section></main>"""

MORE = f"""<main><section class="tl-answer"><p>Also this {mark(1)}.</p><ul><li>and that</li></ul>
<p class="tl-scope">Scope: more.</p></section></main>"""

DEEP = '<main><section class="tl-answer"><p>Deep only.</p></section></main>'

PAGES = [
    {"slug": "deep", "title": "How it works", "layer": "L2", "summary": "Parts."},
    {"slug": "home", "title": "What it is", "layer": "L0", "summary": "It waits."},
    {"slug": "more", "title": "More", "layer": "L0", "summary": ""},
]
HTML = {"home": HOME, "more": MORE, "deep": DEEP}
CITES = Citations([
    {"page": "home", "n": 1, "path": "src/a b.py", "lines": [2, 4], "commit": SHA},
    {"page": "home", "n": 2, "kind": "url", "url": "https://ex.org/x", "title": "Outside [doc]"},
    {"page": "home", "n": 3, "path": "src/a b.py", "lines": [2, 4], "commit": SHA},
    {"page": "home", "n": 4, "path": "README.md", "commit": SHA},
    {"page": "more", "n": 1, "path": "x.py", "lines": 7, "commit": OTHER_SHA},
])


def config(**kw) -> Config:
    return Config(name="demo", repo=Path("."), entry=Path("wiki.typ"), root=Path("."), **kw)


def summary(citations=False, **kw) -> str:
    return compose(config(**kw), PAGES, HTML, CITES, citations=citations)[0]


def markdown(html: str) -> str:
    """The Markdown of a piece of page HTML: its blocks, a blank line between them."""
    return "\n\n".join(Converter(set(), None, Citations([]), None).blocks(parse(html).children))


class Sections(unittest.TestCase):
    def test_the_headings_come_in_the_order_of_a_github_readme(self):
        heads = [line for line in summary().splitlines() if line.startswith("#")]
        self.assertEqual(heads, ["# demo", "## Overview", "## Example", "## Documentation",
                                 "### L0 · What", "### L2 · Architecture"])

    def test_it_starts_with_the_marker_that_lets_the_next_run_replace_it(self):
        self.assertEqual(summary().splitlines()[0], "<!-- typlore-readme: written from the demo wiki by "
                         "scripts/readme.sh. Edit the wiki, then run it again. -->")

    def test_the_description_is_the_answer_before_its_list_and_the_scope_line_is_left_out(self):
        text = summary()
        description = text.split("# demo\n\n")[1].split("\n\n## Overview")[0]
        self.assertEqual(description, "It waits **its** turn with `a_b` and \\*stars\\* \\[x\\]. See Other page and "
                                      "[outside](https://example.com/a%28b%29).\n\nSecond paragraph.")
        self.assertNotIn("One reason", description)
        self.assertNotIn("Scope", text)

    def test_the_overview_has_the_first_pages_reasons_then_the_next_pages_whole_answer(self):
        overview = summary().split("## Overview\n\n")[1].split("\n\n## Example")[0]
        self.assertEqual(overview, "- One reason.\n  - nested\n- Two\n\n3. Third\n4. Fourth\n\n"
                                   "Also this.\n\n- and that")

    def test_the_example_shows_what_goes_in_what_comes_out_and_its_caption(self):
        example = summary().split("## Example\n\n")[1].split("\n\n## Documentation")[0]
        self.assertEqual(example, "**What goes in**\n\n`run it`\n\n**What comes out**\n\n```\ndone\n```\n\n*A real run.*")

    def test_the_example_comes_from_the_first_l0_page_that_has_one(self):
        text = compose(config(), [PAGES[2], PAGES[1], PAGES[0]], HTML, CITES, citations=False)[0]
        self.assertIn("\n\n## Example\n\n**What goes in**\n\n`run it`\n\n**What comes out**\n\n```\ndone\n```\n\n"
                      "*A real run.*\n\n## Documentation\n\n", text)

    def test_a_wiki_with_no_example_or_overview_leaves_those_sections_out(self):
        text = compose(config(), [PAGES[2], PAGES[0]], {"more": "<main></main>", "deep": DEEP}, CITES,
                       citations=False)[0]
        self.assertNotIn("## Example", text)
        self.assertNotIn("## Overview", text)
        self.assertIn("## Documentation", text)

    def test_the_documentation_lists_pages_by_layer_with_their_summaries(self):
        docs = summary().split("## Documentation\n\n")[1]
        self.assertIn("### L0 · What\n\n- **What it is**: It waits.\n- **More**\n\n### L2 · Architecture\n\n"
                      "- **How it works**: Parts.", docs)

    def test_with_a_site_url_pages_link_to_the_site_and_the_pdf_is_named(self):
        docs = summary(site_url="https://o.github.io/repo").split("## Documentation\n\n")[1]
        self.assertEqual(docs.split("\n\n")[0],
                         "The demo wiki explains the project at four depths, from what it does to its code. "
                         "Read it at <https://o.github.io/repo>, or as one PDF: "
                         "[demo-wiki.pdf](https://o.github.io/repo/demo-wiki.pdf).")
        self.assertIn("- [What it is](https://o.github.io/repo/home.html): It waits.", docs)

    def test_every_layer_with_a_page_gets_its_heading_in_layer_order(self):
        pages = [{"slug": slug, "title": title, "layer": layer, "summary": ""} for slug, title, layer in
                 [("d", "Functions", "L3"), ("b", "Ideas", "L1"), ("c", "Parts", "L2"), ("a", "Start", "L0")]]
        docs = compose(config(), pages, {}, Citations([]), citations=False)[0].split("## Documentation\n\n")[1]
        self.assertEqual(docs, "The demo wiki explains the project at four depths, from what it does to its code.\n\n"
                               "### L0 · What\n\n- **Start**\n\n### L1 · Concepts\n\n- **Ideas**\n\n"
                               "### L2 · Architecture\n\n- **Parts**\n\n### L3 · Code\n\n- **Functions**\n")


class Text(unittest.TestCase):
    def test_markdown_characters_in_text_are_escaped_and_code_is_not(self):
        text = summary()
        self.assertIn(r"with `a_b` and \*stars\* \[x\]", text)
        self.assertEqual(escape(r"a\b <c> `d` _e_"), r"a\\b \<c\> \`d\` \_e\_")

    def test_a_code_block_keeps_its_language_and_loses_its_colours(self):
        text = compose(config(), PAGES, {**HTML, "home": HOME.replace('<section class="tl-answer">',
                       '<section class="tl-answer">' + HOME[HOME.index("<pre>"):HOME.index("</pre>") + 6])},
                       CITES, citations=False)[0]
        self.assertIn('```sh\necho "a < b"\n  indented\n```', text)
        self.assertNotIn("color", text)

    def test_a_link_to_another_page_is_plain_text_without_a_site_url(self):
        text = summary()
        self.assertIn("See Other page and [outside](https://example.com/a%28b%29).", text)

    def test_a_link_to_another_page_points_at_the_site_with_a_site_url(self):
        pages = [*PAGES, {"slug": "other", "title": "Other", "layer": "L1", "summary": ""}]
        text = compose(config(site_url="https://o.io/r/"), pages, {**HTML, "other": DEEP}, CITES, citations=False)[0]
        self.assertIn("See [Other page](https://o.io/r/other.html) and", text)

    def test_hidden_text_never_appears(self):
        text = summary()
        for hidden in ("drawn", "hidden source list", "Scope"):
            self.assertNotIn(hidden, text)


class Conversion(unittest.TestCase):
    def test_text_after_a_drawing_is_kept(self):
        self.assertEqual(markdown("<p>Before.</p><svg><text>drawn</text></svg><p>After.</p>"), "Before.\n\nAfter.")
        self.assertEqual(markdown("<p>a <svg><text>drawn</text></svg>b</p>"), "a b")

    def test_a_container_keeps_the_blocks_before_it(self):
        self.assertEqual(markdown("<p>a</p><div><p>b</p></div><p>c</p>"), "a\n\nb\n\nc")

    def test_an_ordered_list_with_no_start_is_numbered_from_1(self):
        self.assertEqual(markdown("<ol><li>a</li><li>b</li></ol>"), "1. a\n2. b")

    def test_a_span_keeps_its_text_and_a_line_break_becomes_a_space(self):
        self.assertEqual(markdown("<p>a <span>b</span><br>c</p>"), "a b c")

    def test_a_code_block_that_holds_a_fence_gets_a_longer_one(self):
        self.assertEqual(markdown("<pre><code>```\nx\n```</code></pre>"), "````\n```\nx\n```\n````")

    def test_a_code_span_that_starts_or_ends_with_a_backtick_is_padded(self):
        self.assertEqual(code_span("`a"), "`` `a ``")
        self.assertEqual(code_span("a`"), "`` a` ``")


class Citations_(unittest.TestCase):
    def test_without_the_toggle_there_are_no_markers_and_no_footnotes(self):
        text = summary()
        self.assertNotIn("[^", text)
        self.assertNotIn("[1]", text)
        self.assertIn("It waits **its** turn with `a_b` and \\*stars\\* \\[x\\]. See", text)

    def test_with_the_toggle_a_marker_becomes_a_footnote_numbered_by_first_appearance(self):
        text = summary(citations=True)
        self.assertIn(r"\[x\][^1]. See", text)
        self.assertIn("Second paragraph.[^2]", text)
        self.assertIn("- One reason.[^1]", text)             # same lines as the first: the same footnote
        self.assertIn("`run it`[^4]", text)
        self.assertIn("Also this[^3].", text)

    def test_definitions_are_one_per_line_at_the_very_end(self):
        text = summary(citations=True)
        self.assertTrue(text.endswith(
            "\n\n[^1]: `src/a b.py` lines 2–4 at `811ed51`\n"
            "[^2]: [Outside \\[doc\\]](https://ex.org/x)\n"
            "[^3]: `x.py` line 7 at `aaaaaaa`\n"
            "[^4]: `README.md` whole file at `811ed51`\n"), text[-400:])

    def test_a_repo_url_links_each_footnote_to_its_lines_at_the_full_commit(self):
        text = summary(citations=True, repo_url="https://github.com/o/r/")
        self.assertIn(f"[^1]: [`src/a b.py` lines 2–4 at `811ed51`](https://github.com/o/r/blob/{SHA}/src/a%20b.py#L2-L4)",
                      text)
        self.assertIn(f"[^4]: [`README.md` whole file at `811ed51`](https://github.com/o/r/blob/{SHA}/README.md)", text)
        self.assertIn(f"/blob/{OTHER_SHA}/x.py#L7-L7)", text)

    def test_the_number_of_footnotes_is_reported(self):
        self.assertEqual(compose(config(), PAGES, HTML, CITES, citations=True)[2], 4)
        self.assertEqual(compose(config(), PAGES, HTML, CITES, citations=False)[2], 0)


class ConfigKeys(unittest.TestCase):
    def wiki(self, extra: str) -> Path:
        wiki = temp_dir(self)
        (wiki / "typlore.toml").write_text(f'name = "n"\nrepo = "."\n{extra}')
        return wiki

    def test_repo_url_and_site_url_are_read(self):
        cfg = load_config(self.wiki('repo_url = "https://github.com/o/r"\nsite_url = "https://o.github.io/r/"\n'))
        self.assertEqual((cfg.repo_url, cfg.site_url), ("https://github.com/o/r", "https://o.github.io/r/"))

    def test_both_default_to_none(self):
        cfg = load_config(self.wiki(""))
        self.assertEqual((cfg.repo_url, cfg.site_url), (None, None))

    def test_a_value_that_is_not_a_string_fails_like_the_other_keys(self):
        for key in ("repo_url", "site_url"):
            with self.subTest(key), self.assertRaisesRegex(CheckError, f"`{key}` must be a quoted string"):
                load_config(self.wiki(f"{key} = 3\n"))


class Writing(unittest.TestCase):
    def test_a_summary_is_written_into_folders_that_do_not_exist_yet(self):
        target = temp_dir(self) / "a" / "b" / "s.md"
        write_summary(target, "x\n")
        self.assertEqual(target.read_text(), "x\n")


class Command(unittest.TestCase):
    def setUp(self):
        self.project = temp_dir(self)
        self.sha = make_repo(self.project / "repo", {"a.py": "x\ny\nz\n"})
        body = ('It waits its turn.#src("a.py", lines: (1, 2))\n- Reason one.\n\n'
                '#example(caption: [A run.])[`go`][`done`]')
        self.wiki = make_wiki(self.project, self.project / "repo", {
            "intro": page("intro", self.sha, body=f"#answer[{body}]"),
            "deep": page("deep", self.sha, layer="L2", up="<intro>", body="Deep."),
        })

    def run_it(self, *args: str) -> tuple[int, str]:
        return captured(main, [str(self.wiki), *args])

    def test_a_passing_wiki_writes_the_summary_and_ends_with_pass(self):
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        lines = out.rstrip().splitlines()
        self.assertTrue(lines[0].startswith("typlore readme:"), out)
        self.assertEqual(lines[-1][:4], "PASS")
        self.assertIn(f"  ok: wrote {(self.wiki / 'readme-summary.md').resolve()} (3 sections, 0 footnotes)", out)
        text = (self.wiki / "readme-summary.md").read_text()
        heads = [line for line in text.splitlines() if line.startswith("#")]
        self.assertEqual(heads, ["# demo", "## Overview", "## Example", "## Documentation",
                                 "### L0 · What", "### L2 · Architecture"])
        self.assertIn("- **Page intro**: About intro.", text)
        self.assertNotIn("[^", text)

    def test_the_toggle_adds_footnotes_to_the_written_file(self):
        code, out = self.run_it("--citations")
        self.assertEqual(code, 0, out)
        text = (self.wiki / "readme-summary.md").read_text()
        self.assertIn("It waits its turn.[^1]", text)
        self.assertTrue(text.endswith(f"[^1]: `a.py` lines 1–2 at `{self.sha[:7]}`\n"), text)

    def test_out_writes_there_and_nowhere_else(self):
        target = self.project / "docs" / "SUMMARY.md"
        code, out = self.run_it("--out", str(target))
        self.assertEqual(code, 0, out)
        self.assertTrue(target.is_file())
        self.assertFalse((self.wiki / "readme-summary.md").exists())

    def test_a_failing_check_writes_nothing_and_says_so(self):
        (self.wiki / "pages" / "deep.typ").write_text(
            (self.wiki / "pages" / "deep.typ").read_text() + '#src("a.py", lines: (9, 12))\n')
        code, out = self.run_it()
        self.assertEqual(code, 1, out)
        self.assertTrue(out.rstrip().splitlines()[-1].startswith("FAIL"), out)
        self.assertIn("nothing written", out.rstrip().splitlines()[-1])
        self.assertFalse((self.wiki / "readme-summary.md").exists())

    def test_strict_fails_on_a_warning_and_writes_nothing(self):
        code, out = self.run_it("--strict")
        self.assertEqual(code, 1, out)
        self.assertIn("  WARN deep: cites no repository sources\n", out)
        self.assertEqual(out.rstrip().splitlines()[-1],
                         "FAIL (2 pages, 1 citations, 0 failures, 1 warnings); nothing written")
        self.assertFalse((self.wiki / "readme-summary.md").exists())

    def test_a_file_it_did_not_write_is_never_overwritten(self):
        mine = self.wiki / "readme-summary.md"
        mine.write_text("# My own README\n")
        code, out = self.run_it()
        self.assertEqual(code, 1, out)
        self.assertEqual(mine.read_text(), "# My own README\n")
        last = out.rstrip().splitlines()
        self.assertTrue(last[-1].startswith("FAIL"), out)
        self.assertIn("--out", out)
        self.assertIn("not overwritten", out)

    def test_a_file_it_wrote_is_replaced(self):
        mine = self.wiki / "readme-summary.md"
        mine.write_text("<!-- typlore-readme: old -->\nstale\n")
        code, out = self.run_it()
        self.assertEqual(code, 0, out)
        self.assertNotIn("stale", mine.read_text())

    def test_a_usage_mistake_ends_with_fail(self):
        code, out = captured(main, [str(self.wiki), "--nope"])
        self.assertEqual(code, 1)
        self.assertTrue(out.rstrip().splitlines()[-1].startswith("FAIL"), out)

    def test_help_describes_the_command(self):
        code, out = captured(main, ["--help"])
        self.assertEqual(code, 0)
        self.assertEqual(" ".join(out.split("\n\n")[1].split()),
                         "Write a project summary for a README from a typlore wiki, in GitHub's usual README layout.")


class Script(unittest.TestCase):
    def test_the_script_ends_with_pass_on_a_passing_wiki_and_fail_on_a_usage_mistake(self):
        project = temp_dir(self)
        sha = make_repo(project / "repo", {"a.py": "x\n"})
        wiki = make_wiki(project, project / "repo", {"intro": page("intro", sha, body="Text.")})
        result = script("readme.sh", str(wiki))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.rstrip().splitlines()[-1][:4], "PASS")
        self.assertTrue((wiki / "readme-summary.md").is_file())
        for args in ((), (str(wiki), "--nope")):
            with self.subTest(args=args):
                result = script("readme.sh", *args)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("usage:", result.stdout)
                self.assertTrue(result.stdout.rstrip().splitlines()[-1].startswith("FAIL"), result.stdout)


if __name__ == "__main__":
    unittest.main()
