"""Tests for a wiki's citations (src/typlore_cites.py), and the numbers the page gives them."""

import unittest

import helpers  # noqa: F401  (puts src/ on sys.path)
from typlore_cites import Citations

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


if __name__ == "__main__":
    unittest.main()
