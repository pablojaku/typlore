"""Tests for the source pages that citation clicks and hover previews open."""

import json
import tempfile
import unittest
from pathlib import Path

from helpers import commit_files, make_repo
from typlore_cites import Citations
from typlore_git import Git
from typlore_sources import name_clashes, site_path, write_sources


def read_preview(path: Path) -> dict:
    """The data a preview script (source/<sha>/<path>.js) hands to typloreSource()."""
    text = path.read_text()
    assert text.startswith("typloreSource(") and text.endswith(");\n"), text[:40]
    return json.loads(text[len("typloreSource("):-len(");\n")])


class SourcePages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.repo = root / "repo"
        self.sha = make_repo(self.repo, {"docs/a.md": "one\n<two>\nthree\n"})
        self.site = root / "site"
        self.site.mkdir()
        self.git = Git(self.repo)

    def tearDown(self):
        self.tmp.cleanup()

    def cite(self, path: str, lines=(2, 2)) -> dict:
        return {"kind": "repo", "page": "p", "path": path, "lines": list(lines), "commit": self.sha}

    def test_writes_page_and_preview_from_the_pinned_commit(self):
        (self.repo / "docs/a.md").write_text("working tree only\n")
        n = write_sources(self.site, Citations([self.cite("docs/a.md"), self.cite("docs/a.md", (1, 3))]), self.git)
        self.assertEqual(n, 1)  # one file, cited twice
        base = self.site / "source" / self.sha / "docs" / "a.md"
        preview = read_preview(Path(f"{base}.js"))
        self.assertEqual(preview["lines"], ["one", "<two>", "three"])
        page = Path(f"{base}.html").read_text()
        self.assertIn('<tr id="L2">', page)
        self.assertIn("&lt;two&gt;", page)  # file text is escaped
        self.assertNotIn("working tree only", page)

    def test_preview_lines_match_git_line_numbers(self):
        (self.repo / "docs/ff.c").write_bytes(b"l1\r\nl2\r\n\fl3\r\nl4\r\n")
        sha = commit_files(self.repo, {})
        write_sources(self.site, Citations([{"kind": "repo", "page": "p", "path": "docs/ff.c", "lines": [3, 3], "commit": sha}]), self.git)
        data = read_preview(self.site / "source" / sha / "docs/ff.c.js")
        self.assertEqual(data["lines"], ["l1", "l2", "\fl3", "l4"])   # line 3 is git's line 3

    def test_a_dot_file_is_written_under_a_name_static_hosts_keep(self):
        self.assertEqual(site_path(".github/workflows/ci.yml"), "_.github/workflows/ci.yml")
        self.assertEqual(site_path("docs/.hidden/a.md"), "docs/_.hidden/a.md")
        self.assertEqual(site_path("docs/a.md"), "docs/a.md")
        # a cited _.github/x would land on .github/x's page: the check FAILs that pair
        ((_, path, problem),) = name_clashes([(self.sha, ".github/x"), (self.sha, "_.github/x")])
        self.assertEqual((path, problem), ("_.github/x", ".github/x and _.github/x would both be written to "
                                                         "_.github/x.html in the site"))

    def test_skips_files_missing_at_the_commit(self):
        self.assertEqual(write_sources(self.site, Citations([self.cite("missing.md")]), self.git), 0)

    def test_a_path_outside_the_repo_is_never_written(self):
        # the check FAILs such a citation (typlore_cites), so it never reaches the site
        self.assertEqual(write_sources(self.site, Citations([self.cite("../../escape.md")]), self.git), 0)
        self.assertEqual(list(self.site.parent.glob("**/escape.md*")), [])

    def test_names_that_would_share_a_file_on_macos_or_windows_clash(self):
        a, b = "a" * 40, "b" * 40
        clashes = lambda *files: [(path, problem) for _, path, problem in name_clashes(sorted(files))]
        ((path, problem),) = clashes((a, "README"), (a, "readme"))
        self.assertEqual(path, "readme")
        self.assertIn("README and readme differ only in letter case", problem)
        self.assertEqual(len(clashes((a, "café.md"), (a, "café.md"))), 1)   # NFC and NFD é
        self.assertIn("as a file and a folder", clashes((a, "x"), (a, "x.js/y"))[0][1])  # x's preview is x.js
        self.assertEqual(len(clashes((a, "Docs/a.md"), (a, "docs/b.md"))), 1)          # one folder, two spellings
        self.assertIn("longer than 255 bytes", clashes((a, "d/" + "n" * 253))[0][1])     # + ".html"
        # no clash: one file at two commits, two files in one folder, a name and its .js-less twin
        self.assertEqual(clashes((a, "README"), (b, "readme"), (a, "d/x"), (a, "d/y"), (a, "x"), (a, "x.html")), [])

    def test_ignores_external_citations(self):
        url = {"kind": "url", "page": "p", "url": "https://example.com", "title": "x"}
        self.assertEqual(write_sources(self.site, Citations([url]), self.git), 0)


if __name__ == "__main__":
    unittest.main()
