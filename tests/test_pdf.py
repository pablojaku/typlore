"""Tests for the PDF of a wiki (src/typlore-print.typ), built beside the site."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import SHA, make_repo, make_wiki, page, script
from typlore.config import Config, load_config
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


class PdfBuild(unittest.TestCase):
    """One build of a wiki whose pages use every part."""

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
        self.assertIn("ok: demo-wiki.pdf (", self.result.stdout)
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

    @unittest.skipUnless(shutil.which("pdftotext"), "needs pdftotext (poppler)")
    def test_the_pdf_has_a_contents_page_then_every_page_with_its_parts_and_sources(self):
        text = subprocess.run(["pdftotext", "-layout", str(self.pdf), "-"],
                              capture_output=True, text=True, check=True).stdout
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
            body = 'Claim.#src("README.md", lines: 1)\n\n#html.elem("div")[Only on the site]'
            wiki = make_wiki(project, project / "repo", {"intro": page("intro", sha, body=body)})
            cfg = load_config(wiki)
            left_out = Typst(cfg.entry, cfg.root).pdf(project / "out.pdf")
        self.assertEqual(len(left_out), 1)
        self.assertIn("intro.typ:", left_out[0])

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


if __name__ == "__main__":
    unittest.main()
