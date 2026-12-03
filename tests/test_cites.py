import re
import tempfile
import unittest
from pathlib import Path

from helpers import build, make_repo, make_wiki, page
from typlore.config import load_config
from typlore.typst import Typst
from typlore.check import declared_sources
from typlore.cites import Citations, repo_relative

SHA, OTHER = "a" * 40, "b" * 40


def meta(page="intro", n=None, kind="repo", path="a.md", lines=(1, 2), commit=SHA, **extra):
    shown = list(lines) if isinstance(lines, tuple) else lines
    m = {"kind": kind, "page": page, "path": path, "lines": shown, "commit": commit, **extra}
    return m if n is None else {**m, "n": n}


class Index(unittest.TestCase):
    def test_a_repo_citation_that_cannot_be_checked_says_why_and_stays_out_of_the_views(self):
        cites = Citations([meta(n=1), meta(n=2, path="../x.md"), meta(n=3, commit="main"),
                           meta(n=4, kind="url", path=None, url="https://example.com")])
        self.assertEqual([c.n for c in cites.repo()], [1])
        self.assertEqual([c.problem for c in cites.problems()], [
            "'../x.md' is not a repo-relative path (like \"src/a.py\")",
            "a.md is cited at 'main', not a full 40-character commit SHA",
        ])
        self.assertEqual(len(cites), 4)

    def test_views_by_page_by_number_and_by_file(self):
        cites = Citations([meta(page="b", n=2, path="z.md"), meta(page="a", n=1),
                           meta(page="b", n=1, path="a.md", commit=OTHER), meta(page="b", n=3, path="z.md")])
        self.assertEqual([c.n for c in cites.on("b")], [1, 2, 3])      # by the page's own numbers
        self.assertEqual([c.n for c in cites.repo("a")], [1])
        self.assertEqual(cites.files(), [(SHA, "a.md"), (SHA, "z.md"), (OTHER, "a.md")])

    def test_metadata_without_numbers_is_numbered_in_page_order_and_one_line_is_a_range(self):
        cites = Citations([meta(page="a", lines=3), meta(page="b"), meta(page="a")])
        self.assertEqual([(c.page, c.n) for c in cites], [("a", 1), ("b", 1), ("a", 2)])
        self.assertEqual(next(iter(cites)).lines, (3, 3))


class RepoRelative(unittest.TestCase):
    def test_a_folder_path_ends_with_one_slash_after_a_real_name(self):
        self.assertIs(repo_relative("a/b/"), True)
        self.assertIs(repo_relative("a//"), False)
        self.assertIs(repo_relative("a/./"), False)

    def test_a_source_that_is_not_text_is_refused_without_a_crash(self):
        self.assertIs(repo_relative(5), False)
        self.assertIsNone(declared_sources({"sources": ["a.py", 5]}))


PAGE_BODY = '''Plain claim.#src("README.md", lines: 1)

Outside fact.#src-url("https://example.com", "Example")

#diagram-figure(flow(
  nodes: (
    a: (pos: (0, 0), label: [Reader], kind: "actor", src: ("README.md", (2, 2))),
    b: (pos: (1, 0), label: [Wiki], kind: "component"),
  ),
  edges: (("a", "b"),),
), caption: [Who reads])

Last claim.#src("README.md", lines: (1, 2))'''


class PageNumbers(unittest.TestCase):
    """The page gives each citation its number once; the metadata, the marker and the
    source list all carry that same number, whatever kind of citation it is."""

    def test_each_citation_records_the_number_its_marker_and_source_entry_show(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            sha = make_repo(project / "repo", {"README.md": "one\ntwo\n"})
            wiki = make_wiki(project, project / "repo", {"intro": page("intro", sha, body=PAGE_BODY)})
            self.assertEqual(build(wiki).returncode, 0)
            cfg = load_config(wiki)
            found = Typst(cfg.entry, cfg.root).query("typlore-cite")
            html = (wiki / "dist" / "intro.html").read_text()
        self.assertEqual([(m["kind"], m["n"]) for m in found], [("repo", 1), ("url", 2), ("repo", 3), ("repo", 4)])
        self.assertEqual(sorted(set(re.findall(r'aria-label="Source (\d+)"', html))), ["1", "2", "3", "4"])
        self.assertIn('class="tl-node-src"', html)                      # 3 is the node's hidden link
        self.assertEqual(re.findall(r'<li id="intro--src-(\d+)"', html), ["1", "2", "3", "4"])


if __name__ == "__main__":
    unittest.main()
