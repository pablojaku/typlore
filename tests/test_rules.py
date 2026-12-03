"""Unit tests for the citation and page rules, with git mocked out."""

import unittest
from unittest.mock import Mock

import helpers  # noqa: F401  (puts src/ on sys.path)
from typlore.check import check_citations, check_pages, check_presents
from typlore.cites import Citations, repo_relative
from typlore.findings import Finding
from typlore.git import Git

SHA = "a" * 40
OLD = "b" * 40


def cite(path="README.md", lines=(1, 2), page="intro", commit=SHA):
    return {"kind": "repo", "page": page, "path": path, "lines": list(lines), "commit": commit}


def page(slug="intro", layer="L0", commit=SHA, sources=(), up=None):
    return {"kind": "page", "slug": slug, "layer": layer, "commit": commit,
            "sources": list(sources), "up": up, "down": []}


def fake_git(commits=(SHA, OLD), files=None, changed=(), uncommitted=(), missing=()):
    files = {"README.md": 10} if files is None else files
    git = Mock(spec=Git)
    git.commit_exists.side_effect = lambda sha: sha in commits
    git.line_count.side_effect = lambda sha, path: files.get(path)
    git.changed_since.return_value = list(changed)
    git.uncommitted.return_value = list(uncommitted)
    git.path_exists.side_effect = lambda sha, path: path not in missing
    return git


class CitationRules(unittest.TestCase):
    def test_valid_citation_has_no_findings(self):
        self.assertEqual(check_citations(Citations([cite()]), fake_git()), [])

    def test_citation_at_a_branch_name_fails_without_asking_git(self):
        git = fake_git(commits=("main", SHA))
        (finding,) = check_citations(Citations([cite(commit="main")]), git)
        self.assertEqual(finding.level, "FAIL")
        self.assertIn("not a full 40-character commit SHA", finding.message)
        git.line_count.assert_not_called()

    def test_page_at_a_short_sha_fails(self):
        findings = check_pages([page(commit="aaaaaaa")], Citations([cite()]), fake_git(commits=("aaaaaaa",)))
        self.assertEqual(findings, [Finding("FAIL", "intro", "page commit 'aaaaaaa' is not a full 40-character SHA")])

    def test_path_missing_at_commit_fails(self):
        findings = check_citations(Citations([cite(path="gone.md")]), fake_git())
        self.assertEqual([f.level for f in findings], ["FAIL"])
        self.assertIn("gone.md", findings[0].message)
        self.assertIn("not found", findings[0].message)

    def test_lines_past_end_of_file_fail(self):
        findings = check_citations(Citations([cite(lines=(9, 12))]), fake_git())
        self.assertEqual([f.level for f in findings], ["FAIL"])
        self.assertIn("10 lines", findings[0].message)

    def test_unknown_commit_fails_without_reading_files(self):
        git = fake_git(commits=())
        findings = check_citations(Citations([cite()]), git)
        self.assertEqual([f.level for f in findings], ["FAIL"])
        git.line_count.assert_not_called()

    def test_citation_without_lines_only_needs_the_file(self):
        c = cite()
        c["lines"] = None
        self.assertEqual(check_citations(Citations([c]), fake_git()), [])

    def test_external_citation_is_not_checked(self):
        git = fake_git()
        url = {"kind": "url", "page": "intro", "url": "https://x.invalid", "title": "X"}
        self.assertEqual(check_citations(Citations([url]), git), [])
        git.commit_exists.assert_not_called()


class PageRules(unittest.TestCase):
    def test_grounded_l0_page_has_no_findings(self):
        self.assertEqual(check_pages([page()], Citations([cite()]), fake_git()), [])

    def test_unknown_page_commit_fails(self):
        findings = check_pages([page(commit="c" * 40)], Citations([cite(commit="c" * 40)]), fake_git())
        self.assertEqual(findings, [Finding("FAIL", "intro", "page commit ccccccc not found in the repo")])

    def test_stale_page_warns_and_names_changed_paths(self):
        git = fake_git(changed=["README.md"])
        findings = check_pages([page(sources=["go.mod"])], Citations([cite()]), git)
        self.assertEqual([f.level for f in findings], ["WARN"])
        self.assertIn("README.md", findings[0].message)
        sha, paths = git.changed_since.call_args.args
        self.assertEqual(sha, SHA)
        self.assertEqual(sorted(paths), ["README.md", "go.mod"])

    def test_sources_given_as_one_string_fail_and_are_not_used_as_paths(self):
        git = fake_git()
        findings = check_pages([page(sources=["x"]) | {"sources": "README.md"}], Citations([cite()]), git)
        self.assertEqual([f.level for f in findings], ["FAIL"])
        self.assertIn("trailing comma", findings[0].message)
        sha, paths = git.changed_since.call_args.args
        self.assertEqual(paths, ["README.md"])  # the cited path only, not R, E, A, ...

    def test_sources_and_cited_paths_must_be_written_one_way_inside_the_repo(self):
        for bad in ("", "/etc/x", "../x", "a/../b", "./a.md", "a//b"):
            with self.subTest(path=bad):
                self.assertFalse(repo_relative(bad))
                findings = check_pages([page(sources=[bad])], Citations([cite()]), fake_git())
                self.assertEqual([f.level for f in findings], ["FAIL"])
                (finding,) = check_citations(Citations([cite(path=bad)]), git := fake_git())
                self.assertIn("not a repo-relative path", finding.message)
                git.line_count.assert_not_called()
        for good in ("README.md", "docs/", "src/a.py", "app/[slug]/page.tsx", ":!x"):
            self.assertTrue(repo_relative(good), good)

    def test_declared_source_missing_at_the_commit_warns(self):
        findings = check_pages([page(sources=["docs/gone.md"])], Citations([cite()]), fake_git(missing=["docs/gone.md"]))
        self.assertEqual([f.level for f in findings], ["WARN"])
        self.assertIn("docs/gone.md", findings[0].message)

    def test_uncommitted_source_warns(self):
        findings = check_pages([page()], Citations([cite()]), fake_git(uncommitted=["README.md"]))
        self.assertEqual([f.level for f in findings], ["WARN"])
        self.assertIn("uncommitted", findings[0].message)

    def test_deeper_page_without_up_link_warns(self):
        findings = check_pages([page(layer="L1")], Citations([cite()]), fake_git())
        self.assertEqual([f.level for f in findings], ["WARN"])
        self.assertIn("up", findings[0].message)

    def test_page_without_citations_warns(self):
        findings = check_pages([page()], Citations([]), fake_git())
        self.assertEqual([f.level for f in findings], ["WARN"])
        self.assertIn("cites no", findings[0].message)

    def test_a_page_that_cites_only_outside_pages_warns(self):
        url = {"kind": "url", "page": "intro", "url": "https://x.invalid", "title": "X"}
        self.assertEqual(check_pages([page()], Citations([url]), fake_git()),
                         [Finding("WARN", "intro", "cites no repository sources")])

    def test_one_bad_path_among_good_sources_fails_the_list(self):
        findings = check_pages([page(sources=["README.md", "../x"])], Citations([cite()]), fake_git())
        self.assertEqual(findings, [Finding(
            "FAIL", "intro",
            "sources must be a list of repo-relative paths (no leading /, no . or .. parts), "
            """got ['README.md', '../x']. In Typst one path needs a trailing comma: ("a.md",)""")])

    def test_citations_of_other_pages_do_not_count(self):
        findings = check_pages([page()], Citations([cite(page="other")]), fake_git())
        self.assertIn("cites no", findings[0].message)


class PresentsTheProject(unittest.TestCase):
    """A wiki presents its project, not only its code: an L0 page shows it in use."""

    def example(self, page="intro"):
        return {"kind": "example", "page": page}

    def test_no_example_on_an_l0_page_warns(self):
        pages = [page(), page(slug="deep", layer="L1", up="intro")]
        (finding,) = check_presents(pages, [self.example("deep")])   # an L1 example doesn't count
        self.assertEqual((finding.level, finding.page), ("WARN", "intro"))
        self.assertIn("no L0 page shows the project in use", finding.message)
        self.assertIn("what goes in and what comes out", finding.message)

    def test_one_example_on_any_l0_page_is_enough(self):
        self.assertEqual(check_presents([page(), page(slug="why")], [self.example("why")]), [])

    def test_a_wiki_without_l0_pages_gets_no_example_warning(self):
        self.assertEqual(check_presents([page(layer="L2", up="x")], []), [])   # check_pages warns about up


if __name__ == "__main__":
    unittest.main()
