"""Tests for the source pages that citation clicks and hover previews open."""

import json
import unittest
from pathlib import Path

from helpers import commit_files, make_repo, temp_dir
from typlore.cites import Citations
from typlore.git import Git
from typlore.sources import name_clashes, render_page, site_path, write_sources


def read_preview(path: Path) -> dict:
    """The data a preview script (source/<sha>/<path>.js) hands to typloreSource()."""
    text = path.read_text()
    assert text.startswith("typloreSource(") and text.endswith(");\n"), text[:40]
    return json.loads(text[len("typloreSource("):-len(");\n")])


class Cited:
    """Stands in for Citations, to hand write_sources a path that Citations.files() never lists."""

    def __init__(self, *files: tuple[str, str]):
        self._files = list(files)

    def files(self) -> list[tuple[str, str]]:
        return self._files


class SourcePages(unittest.TestCase):
    def setUp(self):
        self.tmp = temp_dir(self)
        root = self.tmp
        self.repo = root / "repo"
        self.sha = make_repo(self.repo, {"docs/a.md": "one\n<two>\nthree\n"})
        self.site = root / "site"
        self.site.mkdir()
        self.git = Git(self.repo)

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

    def test_a_source_page_numbers_its_rows_from_1_and_names_the_commit_by_7_characters(self):
        page = render_page("docs/a.md", "0123456789abcdef0123456789abcdef01234567", ["one", "<two>"])
        self.assertIn('<main><table>\n'
                      '<tr id="L1"><td class="n"><a href="#L1">1</a></td><td>one</td></tr>\n'
                      '<tr id="L2"><td class="n"><a href="#L2">2</a></td><td>&lt;two&gt;</td></tr>\n'
                      '</table></main>', page)
        self.assertIn("<title>docs/a.md at 0123456</title>", page)
        self.assertIn("<p>At commit <code>0123456</code> (<code>0123456789abcdef0123456789abcdef01234567</code>), "
                      "the version the wiki cites.", page)

    def test_two_cited_files_in_one_folder_each_get_a_page_and_a_preview(self):
        sha = commit_files(self.repo, {"docs/b.md": "b\n"})
        cites = Citations([{"kind": "repo", "page": "p", "path": path, "lines": [1, 1], "commit": sha}
                           for path in ("docs/a.md", "docs/b.md")])
        self.assertEqual(write_sources(self.site, cites, self.git), 2)
        self.assertEqual(sorted(p.name for p in (self.site / "source" / sha / "docs").iterdir()),
                         ["a.md.html", "a.md.js", "b.md.html", "b.md.js"])

    def test_a_preview_cannot_end_its_script_early(self):
        sha = commit_files(self.repo, {"docs/end.html": "</script>\n"})
        write_sources(self.site, Citations([{"kind": "repo", "page": "p", "path": "docs/end.html", "lines": [1, 1],
                                             "commit": sha}]), self.git)
        preview = self.site / "source" / sha / "docs" / "end.html.js"
        self.assertEqual(preview.read_text(), 'typloreSource({"path": "docs/end.html", "commit": "' + sha
                         + '", "lines": ["<\\/script>"]});\n')
        self.assertEqual(read_preview(preview)["lines"], ["</script>"])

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

    def test_a_missing_file_does_not_stop_the_files_after_it(self):
        cites = Citations([self.cite("docs/a.md"), self.cite("0-missing.md")])
        self.assertEqual(cites.files(), [(self.sha, "0-missing.md"), (self.sha, "docs/a.md")])
        self.assertEqual(write_sources(self.site, cites, self.git), 1)
        self.assertEqual(sorted(p.name for p in (self.site / "source" / self.sha / "docs").iterdir()),
                         ["a.md.html", "a.md.js"])

    def test_a_path_outside_the_repo_is_never_written(self):
        # the check FAILs such a citation (typlore_cites), so it never reaches the site
        self.assertEqual(write_sources(self.site, Citations([self.cite("../../escape.md")]), self.git), 0)
        self.assertEqual(list(self.site.parent.glob("**/escape.md*")), [])

    def test_a_path_with_dot_dot_parts_stops_the_build(self):
        with self.assertRaises(ValueError) as stop:
            write_sources(self.site, Cited((self.sha, "../../escape.md")), self.git)
        self.assertEqual(str(stop.exception), "citation path escapes the site: '../../escape.md'")

    def test_an_absolute_path_stops_the_build(self):
        with self.assertRaises(ValueError) as stop:
            write_sources(self.site, Cited((self.sha, "/etc/x")), self.git)
        self.assertEqual(str(stop.exception), "citation path escapes the site: '/etc/x'")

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

    def test_a_page_name_may_be_255_bytes_and_no_longer(self):
        a = "a" * 40
        self.assertEqual(name_clashes([(a, "n" * 250)]), [])                  # with ".html": 255 bytes
        self.assertEqual(name_clashes([(a, "n" * 251)]), [
            (a, "n" * 251, "n" * 251 + ": a name in it, nnnnnnnnnnnnnnnnnnnnnnnn..., is longer than 255 bytes")])

    def test_the_limit_counts_bytes_so_a_name_of_two_byte_letters_is_too_long_at_126(self):
        a, e = "a" * 40, "\u00e9"                                             # é: 2 bytes in UTF-8
        self.assertEqual(name_clashes([(a, e * 125)]), [])                    # with ".html": 255 bytes
        self.assertEqual(name_clashes([(a, e * 126)]), [
            (a, e * 126, e * 126 + ": a name in it, " + e * 24 + "..., is longer than 255 bytes")])

    def test_a_folder_name_too_long_anywhere_in_a_path_is_named_by_its_first_24_characters(self):
        a, path = "a" * 40, "a/" + "n" * 256 + "/f.md"
        self.assertEqual(name_clashes([(a, path)]), [
            (a, path, path + ": a name in it, nnnnnnnnnnnnnnnnnnnnnnnn..., is longer than 255 bytes")])

    def test_a_name_too_long_does_not_hide_the_clashes_after_it(self):
        a, long = "a" * 40, "n" * 256
        self.assertEqual(name_clashes([(a, long), (a, "README"), (a, "readme")]), [
            (a, long, long + ": a name in it, nnnnnnnnnnnnnnnnnnnnnnnn..., is longer than 255 bytes"),
            (a, "readme", "README and readme differ only in letter case or Unicode form; on macOS and Windows "
                          "their source pages would be one file, showing one file's text for both")])

    def test_ignores_external_citations(self):
        url = {"kind": "url", "page": "p", "url": "https://example.com", "title": "x"}
        self.assertEqual(write_sources(self.site, Citations([url]), self.git), 0)


if __name__ == "__main__":
    unittest.main()
