"""Tests for the check run (src/typlore/run.py) through a fake Host: no typst needed."""

import unittest
from pathlib import Path
from unittest import mock

from helpers import commit_files, make_repo, temp_dir
from typlore.check import RULES, Outcome, Rule
from typlore.cites import Citations
from typlore.findings import CheckError, Finding
from typlore.hosts import Built, Progress
from typlore.layout import LOOSE, Collision
from typlore.run import run_check


class FakeHost:
    """A Host with its pages in memory: one step, then hands over what it was given."""

    steps = ("Build the fake site",)

    def __init__(self, wiki: Path, repo: Path, sha: str, example=True, error=None, skip_step=False):
        self.wiki, self.repo = wiki, repo
        self.error, self.skip_step = error, skip_step
        self.pages = [{"kind": "page", "slug": "intro", "layer": "L0", "commit": sha,
                       "sources": [], "up": None, "down": []}]
        self.cites = [{"kind": "repo", "page": "intro", "path": "README.md", "lines": [1, 1], "commit": sha}]
        self.examples = [{"kind": "example", "page": "intro"}] if example else []

    def build(self, progress: Progress, site: Path) -> Built:
        if not self.skip_step:
            progress.step()
        if self.error:
            raise self.error
        site.mkdir(parents=True)
        progress.ok("1 page built")
        return Built(self.pages, Citations(self.cites), self.examples, {"intro": "<p>Hello.</p>"}, site)

    def read(self) -> Built:
        return Built(self.pages, Citations(self.cites), self.examples, {"intro": "<p>Hello.</p>"})


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = temp_dir(self)
        root = self.tmp
        self.repo = root / "repo"
        self.sha = make_repo(self.repo, {"README.md": "Hello.\n"})
        self.wiki = root / "wiki"
        self.wiki.mkdir()

    def run_host(self, host, **kw) -> tuple[int, list[str]]:
        lines: list[str] = []
        return run_check(host, say=lines.append, **kw), lines

    def host(self, **kw) -> FakeHost:
        return FakeHost(self.wiki, self.repo, self.sha, **kw)


def stand_in(title: str, *findings: Finding, note: str = "ok: nothing found", error: Exception | None = None,
             seen: list | None = None) -> Rule:
    """A rule that finds what the test says. `seen` collects (title, what the rule was handed)."""
    def find(checked) -> Outcome:
        if seen is not None:
            seen.append((title, checked))
        if error:
            raise error
        return Outcome(list(findings), note)
    return Rule(title, find)


class StandInRules(Run):
    def test_the_host_steps_and_the_rules_are_numbered_as_one_plan(self):
        rules = (stand_in("One"), stand_in("Two", Finding("WARN", "intro", "from two"), note="1 findings"))
        code, lines = self.run_host(self.host(), rules=rules)
        self.assertEqual(code, 0, lines)
        self.assertEqual(lines, [
            f"typlore check: {self.wiki}",
            "Plan (read-only for the documented repo):",
            "  1. Build the fake site",
            "  2. One",
            "  3. Two",
            "",
            "[1/3] Build the fake site",
            "  ok: 1 page built",
            "[2/3] One",
            "  ok: nothing found",
            "[3/3] Two",
            "  1 findings",
            "  WARN intro: from two",
            "PASS (1 pages, 1 citations, 0 failures, 1 warnings)",
        ])

    def test_each_rule_is_handed_the_wiki_what_the_host_built_and_the_repo_in_list_order(self):
        seen: list = []
        host = self.host()
        self.run_host(host, rules=(stand_in("One", seen=seen), stand_in("Two", seen=seen)))
        self.assertEqual([title for title, _ in seen], ["One", "Two"])
        for title, checked in seen:
            self.assertEqual(
                (checked.wiki, checked.git.repo, checked.built.pages, checked.built.html),
                (self.wiki, self.repo, host.pages, {"intro": "<p>Hello.</p>"}), title)

    def test_findings_of_every_rule_are_reported_failures_first_and_counted(self):
        rules = (stand_in("One", Finding("WARN", "intro", "warned by one")),
                 stand_in("Two", Finding("FAIL", "intro", "failed by two"), Finding("WARN", "intro", "warned by two")))
        code, lines = self.run_host(self.host(), rules=rules)
        self.assertEqual((code, lines[-4:]), (1, [
            "  FAIL intro: failed by two",
            "  WARN intro: warned by one",
            "  WARN intro: warned by two",
            "FAIL (1 pages, 1 citations, 1 failures, 2 warnings)",
        ]))

    def test_a_warning_from_a_rule_fails_only_a_strict_run_and_finish_runs_only_on_a_pass(self):
        rules = (stand_in("One", Finding("WARN", "intro", "a warning")),)
        seen: list = []
        code, lines = self.run_host(self.host(), rules=rules, finish=lambda built, git: seen.append("wrote"))
        self.assertEqual((code, seen), (0, ["wrote"]), lines)
        code, lines = self.run_host(self.host(), rules=rules, strict=True,
                                    finish=lambda built, git: seen.append("wrote"))
        self.assertEqual((code, seen), (1, ["wrote"]))                   # not called again
        self.assertEqual(lines[-1], "FAIL (1 pages, 1 citations, 0 failures, 1 warnings); nothing written")

    def test_a_rule_that_stops_the_run_ends_with_fail_and_no_later_rule_runs(self):
        seen: list = []
        rules = (stand_in("One", Finding("WARN", "intro", "warned by one"), seen=seen),
                 stand_in("Two", error=CheckError("reviews.json is not valid JSON"), seen=seen),
                 stand_in("Three", seen=seen))
        code, lines = self.run_host(self.host(), rules=rules)
        self.assertEqual((code, lines[-3:]), (1, ["[3/4] Two", "  reviews.json is not valid JSON", "FAIL"]))
        self.assertEqual([title for title, _ in seen], ["One", "Two"])
        self.assertNotIn("  WARN intro: warned by one", lines)


class RunCheck(Run):
    """The check run with the rules every run uses (typlore/check.py)."""

    def test_a_clean_wiki_prints_each_rules_ok_note_under_its_own_step(self):
        code, lines = self.run_host(self.host())
        self.assertEqual(code, 0, lines)
        self.assertEqual(lines, [
            f"typlore check: {self.wiki}",
            "Plan (read-only for the documented repo):",
            "  1. Build the fake site",
            "  2. Verify every citation at its pinned commit",
            "  3. Flag stale pages and uncommitted sources",
            "  4. Check that an L0 page shows the project in use",
            "  5. Check that no label or box in a diagram collides with another",
            "  6. Report the claim review (reviews.json: do the cited lines support each claim?)",
            "",
            "[1/6] Build the fake site",
            "  ok: 1 page built",
            "[2/6] Verify every citation at its pinned commit",
            "  ok: all citations verified",
            "[3/6] Flag stale pages and uncommitted sources",
            f"  ok: nothing stale (repo HEAD {self.sha[:7]})",
            "[4/6] Check that an L0 page shows the project in use",
            "  ok: no example missing",
            "[5/6] Check that no label or box in a diagram collides with another",
            "  ok: no collisions",
            "[6/6] Report the claim review (reviews.json: do the cited lines support each claim?)",
            "  not reviewed yet (no reviews.json; see the skill's Review step)",
            "PASS (1 pages, 1 citations, 0 failures, 0 warnings)",
        ])

    def test_each_rule_counts_what_it_found_under_its_own_step(self):
        host = self.host(example=False)                                 # no example on the L0 page
        host.cites[0]["lines"] = [5, 9]                                 # past the end of README.md
        head = commit_files(self.repo, {"README.md": "Hello.\nMore.\n"})  # the page goes stale
        old, head7 = self.sha[:7], head[:7]
        overlap = [Collision("diagram 1", LOOSE, "two labels overlap", "11% across, 14% down")]
        with mock.patch("typlore.check.page_collisions", return_value=overlap):
            code, lines = self.run_host(host)
        self.assertEqual(code, 1)
        self.assertEqual(lines[9:], [
            "[1/6] Build the fake site",
            "  ok: 1 page built",
            "[2/6] Verify every citation at its pinned commit",
            "  1 problems",
            "[3/6] Flag stale pages and uncommitted sources",
            f"  1 findings (repo HEAD {head7})",
            "[4/6] Check that an L0 page shows the project in use",
            "  1 findings",
            "[5/6] Check that no label or box in a diagram collides with another",
            "  1 collisions",
            "[6/6] Report the claim review (reviews.json: do the cited lines support each claim?)",
            "  not reviewed yet (no reviews.json; see the skill's Review step)",
            f"  FAIL intro: README.md at {old}: lines 5-9 run past the end of the file (1 lines)",
            f"  WARN intro: stale: README.md changed since {old}. Re-check the claims, then move the page to the "
            "new commit",
            "  WARN intro: no L0 page shows the project in use: add an `example` with what goes in and what comes "
            "out (page-authoring.md, Present the project)",
            "  WARN intro: diagram 1: two labels overlap at 11% across, 14% down; write the label as plain text, or "
            "move or shorten hand-drawn text",
            "FAIL (1 pages, 1 citations, 1 failures, 3 warnings)",
        ])

    def test_warnings_pass_unless_strict_and_failures_always_fail(self):
        code, lines = self.run_host(self.host(example=False))          # no example on the L0 page: a WARN
        self.assertEqual(code, 0)
        self.assertIn("  WARN intro: no L0 page shows the project in use: add an `example` with what goes in and what "
                      "comes out (page-authoring.md, Present the project)", lines)
        self.assertEqual(self.run_host(self.host(example=False), strict=True)[0], 1)
        bad = self.host()
        bad.cites[0]["lines"] = [5, 9]                                  # past the end of README.md: a FAIL
        code, lines = self.run_host(bad)
        self.assertEqual(code, 1)
        self.assertEqual(lines[-1], "FAIL (1 pages, 1 citations, 1 failures, 0 warnings)")

    def test_failures_are_listed_before_warnings(self):
        host = self.host()
        host.cites[0]["lines"] = [5, 9]                                 # past the end of README.md: a FAIL
        early = stand_in("Warn before any rule fails", Finding("WARN", "intro", "found first"), note="1 findings")
        code, lines = self.run_host(host, rules=(early, *RULES))
        self.assertEqual((code, lines[-3:]), (1, [
            f"  FAIL intro: README.md at {self.sha[:7]}: lines 5-9 run past the end of the file (1 lines)",
            "  WARN intro: found first",
            "FAIL (1 pages, 1 citations, 1 failures, 1 warnings)",
        ]))

    def test_finish_runs_only_after_a_pass_and_gets_the_built_site(self):
        seen = []
        code, lines = self.run_host(self.host(), finish=lambda built, git: seen.append((built.site.is_dir(), git.repo)))
        self.assertEqual((code, seen), (0, [(True, self.repo)]))
        failing = self.host()
        failing.cites[0]["lines"] = [5, 9]
        code, lines = self.run_host(failing, finish=lambda built, git: seen.append("wrote"))
        self.assertEqual(len(seen), 1)                                    # not called again
        self.assertTrue(lines[-1].endswith("; nothing written"), lines[-1])

    def test_a_host_error_or_any_crash_still_ends_with_fail(self):
        code, lines = self.run_host(self.host(error=CheckError("shiroa build failed")))
        self.assertEqual((code, lines[-2:]), (1, ["  shiroa build failed", "FAIL"]))
        code, lines = self.run_host(self.host(error=OSError("disk full")))
        self.assertEqual((code, lines[-2:]), (1, ["  unexpected error: OSError: disk full", "FAIL"]))

    def test_a_host_that_skips_one_of_its_steps_fails(self):
        code, lines = self.run_host(self.host(skip_step=True))
        self.assertEqual((code, lines[-2:]), (1, ["  the host ran 0 of its 1 steps", "FAIL"]))

    def test_a_repo_without_commits_fails_before_building(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        code, lines = self.run_host(FakeHost(self.wiki, empty, self.sha))
        self.assertEqual(code, 1)
        self.assertIn(f"  {empty} is not a git repository with commits", lines)
        self.assertEqual([line for line in lines if line.startswith("[")], [], "no step ran")


if __name__ == "__main__":
    unittest.main()
