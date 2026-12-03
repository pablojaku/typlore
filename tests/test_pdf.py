"""Tests for the PDF of a wiki (src/typlore-print.typ), built beside the site."""

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import SHA, make_repo, make_wiki, page, script, temp_dir
from typlore.config import Config, load_config
from typlore.findings import CheckError
from typlore.hosts import BundleHost, Progress
from typlore.typst import Typst

# A page that uses every part of the template, so none of them can lose its print version.
EVERY_PART = '''#answer(scope: [The demo repo.])[The demo explains itself.#src("README.md", lines: 1)]

#panel[What goes in and what comes out?][
  #example(caption: [A run.])[```sh
demo run
```#src("README.md", lines: 1)][```
done
```#src("README.md", lines: 2)]
  Outside fact.#src-url("https://example.com", "Example")
  #callout[A note.]
  #callout(kind: "warning")[A warning.]
  #callout(kind: "planned")[Planned.]
]

#panel[How does it flow?][
  #let d = flow(
    nodes: (
      a: (pos: (0, 0), label: [Reader], kind: "actor", src: ("README.md", (2, 2))),
      b: (pos: (1, 0), label: [Wiki], kind: "component"),
      c: (pos: (2, 0), label: [Repo], kind: "store"),
    ),
    edges: (("a", "b", [reads]), ("b", "c")),
    phases: ((label: [Read], nodes: ("a", "b")),),
  )
  #diagram-figure(d, caption: [Who reads.#src("README.md", lines: 1)])
  #walkthrough(d, caption: [The steps.], steps: (
    (node: "a", title: [Ask], body: [The reader asks.#src("README.md", lines: 1)]),
    (route: ("a", "b"), title: [Read], body: [The wiki answers.]),
  ))
  #compare(d, caption: [Two cases.], cases: (
    (title: [Reads], route: ("a", "b"), body: [Fine.#src("README.md", lines: 2)]),
    (title: [Stored], node: "c", body: [Also fine.]),
  ))
  #concept-figure(caption: [A box.])[#box(stroke: 1pt, inset: 6pt)[Concept]]
]

#panel[What happens in order?][
  #sequence-figure(sequence(
    participants: (a: (label: [Reader], kind: "actor"), b: (label: [Wiki], kind: "component")),
    messages: ((from: "a", to: "b", label: [asks], body: [The reader asks.#src("README.md", lines: 1)]),
               (from: "b", to: "a", label: [answers], reply: true)),
  ), caption: [One question.])
  #timeline(caption: [Its history.], events: (
    (at: [v1], title: [First page], body: [It began.#src("README.md", lines: 2)]),
    (at: [v2], title: [Second page], kind: "store"),
  ))
]

Last claim.#src("README.md", lines: (1, 2))'''


def cite_metadata(cfg: Config, *target: str) -> list[dict]:
    res = subprocess.run(["typst", "query", str(cfg.entry), "<typlore-cite>", "--field", "value",
                          "--root", str(cfg.root), "--features", "bundle,html", *target],
                         capture_output=True, text=True, check=True)
    return json.loads(res.stdout)


def poppler(tool: str, *args: str) -> str:
    """What pdftotext or pdfinfo (poppler) prints. Without poppler these tests fail: nothing else reads a PDF."""
    return subprocess.run([tool, *args], capture_output=True, text=True, check=True).stdout


def stand_in(folder: Path, body: str) -> str:
    """A shell script in place of the typst binary, for what the real one can't be made to do on demand."""
    fake = folder / "typst"
    fake.write_text("#!/bin/sh\n" + body)
    fake.chmod(0o755)
    return str(fake)


class PdfBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        project = cls.tmp
        cls.sha = make_repo(project / "repo", {"README.md": "one\ntwo\n"})
        intro = page("intro", cls.sha, body=EVERY_PART).replace("sources: ()", "sources: (), down: (<deep>,)")
        deep = page("deep", cls.sha, layer="L1", up="<intro>", body='Deeper.#src("README.md", lines: 2)')
        cls.wiki = make_wiki(project, project / "repo", {"intro": intro, "deep": deep})
        cls.result = script("build.sh", str(cls.wiki), "-y")
        cls.pdf = cls.wiki / "dist" / "demo-wiki.pdf"

    def test_the_build_puts_the_pdf_in_the_site_and_every_page_links_to_it(self):
        self.assertEqual(self.result.returncode, 0, self.result.stdout)
        self.assertEqual(self.pdf.read_bytes()[:5], b"%PDF-")
        self.assertRegex(self.result.stdout, r"(?m)^      ok: demo-wiki\.pdf \(\d+ KB\), linked from every page's sidebar$")
        self.assertIn("\n      ok: 2 wiki pages, 13 repo citations, 1 external\n", self.result.stdout)
        for name in ("index", "intro", "deep"):
            html = (self.wiki / "dist" / f"{name}.html").read_text()
            self.assertIn('<a href="demo-wiki.pdf" download>The whole wiki as a PDF</a>', html)

    def test_no_part_of_a_page_is_left_out_of_the_pdf(self):
        self.assertNotIn("left out of the PDF", self.result.stdout)

    def test_the_pdf_numbers_each_citation_as_the_site_does(self):
        cfg = load_config(self.wiki)
        site = cite_metadata(cfg, "--target", "bundle")
        paper = cite_metadata(cfg, "--target", "paged", "--input", "typlore-target=pdf")
        self.assertEqual(len(site), 14)
        self.assertEqual(paper, site)

    def test_the_pdf_has_a_contents_page_then_every_page_with_its_parts_and_sources(self):
        text = poppler("pdftotext", "-layout", str(self.pdf), "-")
        flat = " ".join(text.split())
        for words in ("Contents", "L0 · What for anyone · from " + self.sha[:7], "Page intro", "Page deep",
                      "The demo explains itself. [1]", "Scope: The demo repo.", "WHAT GOES IN", "WHAT COMES OUT",
                      "Planned, not built yet", "Figure 1: Who reads. [5]", "Code behind the boxes: Reader[6]",
                      "Ask The reader asks. [8]", "Reads", "Stored", "Go deeper: Page deep",
                      "Step back: Page intro", "[4] Example (external, not checked)", "Figure 5: One question.",
                      "asks The reader asks. [11]", "v1 First page It began. [12]", "[13] README.md lines 1–2"):
            self.assertIn(words, flat)
        self.assertLess(flat.index("Contents"), flat.index("The demo explains itself"))
        self.assertLess(flat.index("The demo explains itself"), flat.index("Deeper."))
        self.assertNotIn("Play", flat)          # site-only controls stay on the site
        self.assertNotIn("The diagram as text", flat)
        self.assertNotIn("The sequence as text", flat)
        # the walkthrough: both steps start at Reader, so its box carries 1 and 2, and its phase, Read,
        # heads the numbered lines of the steps. The comparison's two cases sit side by side
        self.assertIn("1 2 Reader", flat)
        self.assertIn(" Read ", flat[flat.index("Reader[7]"):flat.index("1 Ask The reader asks.")])
        self.assertIn("1 Ask The reader asks. [8] 2 Read The wiki answers.", flat)
        self.assertIn("Reads Stored", flat)
        self.assertIn("1 asks The reader asks. [11]", flat)   # an explained message's line has its arrow's number


class LeftOut(unittest.TestCase):
    def test_html_written_on_a_page_itself_is_reported_with_its_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            sha = make_repo(project / "repo", {"README.md": "one\n"})
            body = 'Claim.#src("README.md", lines: 1)\n\n  #html.elem("div")[Only on the site]\n\n  #html.elem("p")[Nor this]'
            wiki = make_wiki(project, project / "repo", {"intro": page("intro", sha, body=body)})
            cfg = load_config(wiki)
            left_out = Typst(cfg.entry, cfg.root).pdf(project / "out.pdf")
        self.assertEqual(["/".join(where.split("/")[-3:]) for where in left_out],
                         ["wiki/pages/intro.typ:5:3", "wiki/pages/intro.typ:7:3"])

    def test_the_pdf_is_named_after_the_wiki(self):
        named = lambda name: Config(name, Path("r"), Path("e"), Path("r")).pdf
        self.assertEqual(named("ghr"), "ghr-wiki.pdf")
        self.assertEqual(named("My App 2!"), "my-app-2-wiki.pdf")
        self.assertEqual(named("…"), "wiki.pdf")


class PaperCompare(unittest.TestCase):
    def test_on_paper_each_case_shows_its_part_in_full_colour_and_the_rest_faded(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            body = ('#let d = flow(nodes: (a: (pos: (0, 0), label: [A], kind: "actor"), b: (pos: (1, 0), label: [B], kind: "store")),\n'
                    '  edges: (("a", "b"),))\n'
                    '#compare(d, legend: false, cases: ((title: [One], node: "a"), (title: [Both], route: ("a", "b"))))')
            wiki = make_wiki(project, project / "repo", {"intro": page("intro", SHA, body=body)})
            res = subprocess.run(["typst", "compile", "wiki.typ", "sheet-{p}.svg", "-f", "svg", "--root", "..",
                                  "--features", "bundle,html", "--input", "typlore-target=pdf"],
                                 cwd=wiki, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            sheets = "".join(p.read_text() for p in sorted(wiki.glob("sheet-*.svg")))
        # two drawings, one per case. The actor is lit in both, so its fill is whole twice; the store
        # is lit only in case Both, so in case One its fill and outline are mixed towards white
        self.assertEqual(sheets.count('fill="#dbeafe"'), 2)
        self.assertEqual(sheets.count('fill="#ece4fb"'), 1)
        self.assertEqual(sheets.count('stroke="#7a55b8"'), 1)


class Paper(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        project = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.sha = make_repo(project / "repo", {"README.md": "one\ntwo\n"})
        figure = "#concept-figure(caption: [A box.])[#box(width: 20pt, height: 10pt, stroke: 1pt)]"
        wiki = make_wiki(project, project / "repo", {
            "intro": page("intro", cls.sha, body=f'{figure}\n  {figure}\n  One.#src("README.md", lines: 1)'),
            "deep": page("deep", cls.sha, layer="L1", up="<intro>",
                         body=f'{figure}\n  Two.#src("README.md", lines: 2) Out.#src-url("https://example.org/x", "Example")'),
        })
        entry = wiki / "wiki.typ"
        entry.write_text(entry.read_text().replace("name: cfg.name", 'name: cfg.name, repo-url: "https://example.com/demo"'))
        cfg = load_config(wiki)
        cls.pdf = project / "out.pdf"
        Typst(cfg.entry, cfg.root).pdf(cls.pdf)
        cls.sheets = poppler("pdftotext", "-layout", str(cls.pdf), "-").split("\f")

    def test_the_contents_give_the_sheet_each_page_starts_on(self):
        starts = [(title, n) for n, sheet in enumerate(self.sheets, 1) for title in re.findall(r"(?m)^\s*(Page \w+)\s*$", sheet)]
        self.assertEqual(starts, [("Page intro", 3), ("Page deep", 4)], "after the title sheet and the contents sheet")
        self.assertEqual(re.findall(r"(Page \w+)[ .]+(\d+)", self.sheets[1]), [("Page intro", "3"), ("Page deep", "4")])

    def test_figures_number_from_one_on_every_page_of_the_pdf(self):
        self.assertEqual([re.findall(r"Figure\s(\d+)", sheet) for sheet in self.sheets[2:4]], [["1", "2"], ["1"]])

    def test_on_paper_a_citation_links_straight_to_the_repos_web_host_or_the_outside_page(self):
        links = [tuple(row.split()[::2]) for row in poppler("pdfinfo", "-url", str(self.pdf)).splitlines()[1:]]
        blob = f"https://example.com/demo/blob/{self.sha}/README.md"
        self.assertEqual(links, [("3", blob + "#L1-L1")] * 4
                         + [("4", blob + "#L2-L2"), ("4", "https://example.org/x")]
                         + [("4", blob + "#L2-L2")] * 3 + [("4", "https://example.org/x")],
                         "on each sheet its markers, then its source entries: a repo entry is three runs of text")


class BuildSteps(unittest.TestCase):
    def test_the_build_says_the_pdfs_size_what_it_left_out_and_how_many_citations_of_each_kind(self):
        project, tools = temp_dir(self), temp_dir(self)
        sha = make_repo(project / "repo", {"README.md": "one\ntwo\n"})
        body = 'A.#src("README.md", lines: 1) B.#src("README.md", lines: 2) C.#src-url("https://example.org/x", "Example")'
        wiki = make_wiki(project, project / "repo", {"intro": page("intro", sha, body=body)})
        (tools / "stderr").write_text(
            "warning: elem was ignored during paged export\n"
            "  ┌─ wiki/pages/intro.typ:5:3\n"
            "  │\n"
            '5 │   #html.elem("div")[Only on the site]\n'
            "  │    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\n"
            "\n"
            "warning: elem was ignored during paged export\n"
            "  ┌─ wiki/pages/intro.typ:7:3\n"
            "  │\n"
            '7 │   #html.elem("p")[Nor this]\n'
            "  │    ^^^^^^^^^^^^^^^^^^^^^^^^\n")
        typst = stand_in(tools, f'if [ "$1 $5" = "compile pdf" ]; then head -c 2048 /dev/zero > "$3"; cat "{tools}/stderr" >&2\n'
                              'else exec typst "$@"; fi\n')
        said: list[str] = []
        BundleHost(wiki, typst=typst).build(Progress(BundleHost.steps, said.append), project / "site")
        self.assertEqual(said, [
            "[1/3] Build the site (every page link and reference must resolve)",
            "  ok: 2 HTML pages built",
            "[2/3] Build the PDF of the whole wiki",
            "  ok: demo-wiki.pdf (2 KB), linked from every page's sidebar",
            "  left out of the PDF (HTML only, no print version): wiki/pages/intro.typ:5:3",
            "  left out of the PDF (HTML only, no print version): wiki/pages/intro.typ:7:3",
            "[3/3] Read page and citation metadata",
            "  ok: 1 wiki pages, 2 repo citations, 1 external"])


class TypstFails(unittest.TestCase):
    def failing(self, stderr: str) -> Typst:
        folder = temp_dir(self)
        (folder / "stderr").write_text(stderr)
        return Typst(folder / "wiki.typ", folder, stand_in(folder, f'cat "{folder}/stderr" >&2\nexit 1\n'))

    def test_a_failed_pdf_build_and_a_failed_query_say_which_failed_and_show_typsts_error(self):
        typst = self.failing("error: boom\n")
        with self.assertRaises(CheckError) as pdf:
            typst.pdf(Path("out.pdf"))
        with self.assertRaises(CheckError) as query:
            typst.query("typlore-page")
        self.assertEqual((str(pdf.exception), str(query.exception)),
                         ("PDF build failed:\nerror: boom", "query <typlore-page> failed:\nerror: boom"))

    def test_a_failure_shows_typsts_words_from_its_first_error_or_all_of_them_when_it_names_none(self):
        for stderr, shown in (
            ("warning: bundle export is experimental\n = hint: it may change\nerror: unknown variable: x\n  ┌─ wiki.typ:1:1\n",
             "error: unknown variable: x\n  ┌─ wiki.typ:1:1"),
            ("thread 'main' panicked\nnote: this is a bug in typst\n", "thread 'main' panicked\nnote: this is a bug in typst"),
            ("", "typst failed without a message"),
        ):
            with self.subTest(stderr=stderr):
                with self.assertRaises(CheckError) as build:
                    self.failing(stderr).build(Path("site"))
                self.assertEqual(str(build.exception), "build failed:\n" + shown)


if __name__ == "__main__":
    unittest.main()
