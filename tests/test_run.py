"""Tests for the check run (src/typlore/run.py) through a fake Host: no typst needed."""

import tempfile
import unittest
from pathlib import Path

from helpers import make_repo
from typlore.cites import Citations
from typlore.findings import CheckError
from typlore.hosts import Built, Progress
from typlore.run import SHARED_STEPS, run_check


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


class RunCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.repo = root / "repo"
        self.sha = make_repo(self.repo, {"README.md": "Hello.\n"})
        self.wiki = root / "wiki"
        self.wiki.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def run_host(self, host, **kw) -> tuple[int, list[str]]:
        lines: list[str] = []
        return run_check(host, say=lines.append, **kw), lines

    def host(self, **kw) -> FakeHost:
        return FakeHost(self.wiki, self.repo, self.sha, **kw)

    def test_the_host_steps_and_the_shared_steps_are_numbered_as_one_plan(self):
        code, lines = self.run_host(self.host())
        self.assertEqual(code, 0, lines)
        total = 1 + len(SHARED_STEPS)
        self.assertIn(f"  1. Build the fake site", lines)
        self.assertIn(f"[1/{total}] Build the fake site", lines)
        self.assertIn(f"[{total}/{total}] {SHARED_STEPS[-1]}", lines)
        self.assertEqual(lines[-1], "PASS (1 pages, 1 citations, 0 failures, 0 warnings)")

    def test_warnings_pass_unless_strict_and_failures_always_fail(self):
        code, lines = self.run_host(self.host(example=False))          # no example on the L0 page: a WARN
        self.assertEqual(code, 0)
        self.assertIn("  WARN intro: no L0 page shows the project in use", "\n".join(lines))
        self.assertEqual(self.run_host(self.host(example=False), strict=True)[0], 1)
        bad = self.host()
        bad.cites[0]["lines"] = [5, 9]                                  # past the end of README.md: a FAIL
        code, lines = self.run_host(bad)
        self.assertEqual(code, 1)
        self.assertTrue(lines[-1].startswith("FAIL (1 pages, 1 citations, 1 failures"), lines[-1])

    def test_failures_are_listed_before_warnings(self):
        host = self.host(example=False)
        host.cites[0]["lines"] = [5, 9]
        findings = [line for line in self.run_host(host)[1] if line.startswith(("  FAIL", "  WARN"))]
        self.assertEqual([f.split()[0] for f in findings], ["FAIL", "WARN"])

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
        empty = Path(self.tmp.name) / "empty"
        empty.mkdir()
        code, lines = self.run_host(FakeHost(self.wiki, empty, self.sha))
        self.assertEqual(code, 1)
        self.assertIn(f"  {empty} is not a git repository with commits", lines)
        self.assertNotIn("[1/5] Build the fake site", lines)


if __name__ == "__main__":
    unittest.main()
