"""End-to-end tests: a temp repo, a temp wiki, and the real typst binary."""

import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT, captured, commit_files, make_repo, make_wiki, page, temp_dir
from typlore.run import main

README = "".join(f"line {n}\n" for n in range(1, 11))


def _old_python() -> str | None:
    """A Python 3.9 already on this machine, as uv finds it (uv downloads nothing here), or None."""
    found = subprocess.run(["uv", "python", "find", "--no-project", "--no-python-downloads", "3.9"],
                           capture_output=True, text=True)
    return found.stdout.strip() if found.returncode == 0 else None


OLD_PYTHON = _old_python()


def run(*args: str) -> tuple[int, str]:
    return captured(main, list(args))


class CheckCommand(unittest.TestCase):
    def setUp(self):
        self.project = temp_dir(self)
        self.repo = self.project / "repo"
        self.sha = make_repo(self.repo, {"README.md": README})

    def wiki(self, **pages: str) -> str:
        return str(make_wiki(self.project, self.repo, pages))

    def grounded(self, slug="intro", lines="(2, 3)", **kw) -> str:
        return page(slug, self.sha, body=f'Claim.#src("README.md", lines: {lines})', **kw)

    def test_grounded_wiki_passes(self):
        code, out = run(self.wiki(intro=self.grounded()))
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines()[-1], "PASS (1 pages, 1 citations, 0 failures, 1 warnings)", out)

    def test_an_example_on_the_front_page_clears_the_present_the_project_warning(self):
        code, out = run(self.wiki(intro=self.grounded()))
        self.assertEqual(code, 0, out)
        self.assertIn("WARN intro: no L0 page shows the project in use", out)
        shown = 'Claim.#src("README.md", lines: (2, 3))\n\n#example[`run`][Done.]'
        code, out = run(str(make_wiki(self.project / "b", self.repo, {"intro": page("intro", self.sha, body=shown)})))
        self.assertEqual(code, 0, out)
        self.assertIn("0 failures, 0 warnings", out)

    def test_citation_past_end_of_file_fails(self):
        code, out = run(self.wiki(intro=self.grounded(lines="(9, 12)")))
        self.assertEqual(code, 1)
        self.assertIn(f"  FAIL intro: README.md at {self.sha[:7]}: lines 9-12 run past the end of the file (10 lines)",
                      out.splitlines())
        self.assertEqual(out.splitlines()[-1], "FAIL (1 pages, 1 citations, 1 failures, 1 warnings)")

    def test_a_missing_commit_does_not_hide_a_later_citations_failure(self):
        body = f'Old.#src("README.md", lines: 1, commit: "{"0" * 40}") Long.#src("README.md", lines: (1, 99))'
        code, out = run(self.wiki(intro=page("intro", self.sha, body=body)))
        self.assertEqual(code, 1)
        self.assertEqual([line for line in out.splitlines() if line.startswith("  FAIL")], [
            "  FAIL intro: commit 0000000 not found in the repo (cited for README.md)",
            f"  FAIL intro: README.md at {self.sha[:7]}: lines 1-99 run past the end of the file (10 lines)"])

    def test_broken_page_link_fails_the_build(self):
        bad = page("intro", self.sha, body='See @nowhere.#src("README.md", lines: 1)')
        code, out = run(self.wiki(intro=bad))
        self.assertEqual(code, 1)
        self.assertIn("error: label `<nowhere>` does not exist in the document", out.splitlines())
        self.assertEqual(out.splitlines()[-1], "FAIL")

    def test_stale_page_warns_and_strict_mode_fails(self):
        shown = 'Claim.#src("README.md", lines: (2, 3))\n\n#example[`run`][Done.]'   # staleness is the only warning
        wiki = self.wiki(intro=page("intro", self.sha, body=shown))
        commit_files(self.repo, {"README.md": README + "line 11\n"})
        code, out = run(wiki)
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines()[-2:], [
            f"  WARN intro: stale: README.md changed since {self.sha[:7]}. Re-check the claims, then move the page to "
            "the new commit",
            "PASS (1 pages, 1 citations, 0 failures, 1 warnings)"])
        code, out = run(wiki, "--strict")
        self.assertEqual(code, 1)
        self.assertEqual(out.splitlines()[-1], "FAIL (1 pages, 1 citations, 0 failures, 1 warnings)")

    def test_out_dir_keeps_the_built_site(self):
        wiki = self.wiki(intro=self.grounded())
        out_dir = self.project / "site"
        code, out = run(wiki, "--out", str(out_dir))
        self.assertEqual(code, 0, out)
        self.assertTrue((out_dir / "intro.html").is_file())
        self.assertTrue((out_dir / "index.html").is_file())
        self.assertTrue((out_dir / "typlore.css").is_file())

    def test_out_two_folders_below_the_last_one_that_exists_is_created(self):
        out_dir = self.project / "sites" / "demo" / "dist"     # neither sites/ nor sites/demo/ exists yet
        code, out = run(self.wiki(intro=self.grounded()), "--out", str(out_dir))
        self.assertEqual(code, 0, out)
        self.assertTrue((out_dir / "index.html").is_file())
        self.assertTrue((out_dir / ".typlore-build").is_file())

    def test_failing_check_writes_nothing(self):
        out_dir = self.project / "site"
        code, out = run(self.wiki(intro=self.grounded(lines="(9, 12)")), "--out", str(out_dir))
        self.assertEqual(code, 1, out)
        self.assertEqual(out.splitlines()[-1], "FAIL (1 pages, 1 citations, 1 failures, 1 warnings); nothing written")
        self.assertFalse(out_dir.exists())

    def test_cited_files_whose_site_pages_would_collide_fail_and_write_nothing(self):
        sha = commit_files(self.repo, {"x": "one\n", "x.js/y": "two\n"})    # x's preview is x.js
        wiki = self.wiki(intro=page("intro", sha, body='One.#src("x") Two.#src("x.js/y")'))
        out_dir = self.project / "site"
        code, out = run(wiki, "--out", str(out_dir))
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL intro: x and x.js/y can't both be in the site", out)
        self.assertFalse(out_dir.exists())

    def test_refuses_to_overwrite_an_unrelated_directory(self):
        out_dir = self.project / "precious"
        out_dir.mkdir()
        (out_dir / "notes.txt").write_text("keep me")
        code, out = run(self.wiki(intro=self.grounded()), "--out", str(out_dir))
        self.assertEqual(code, 1, out)
        self.assertEqual(out.splitlines()[-2], (
            f"  {out_dir.resolve()} is not empty and is not a typlore build (it has no .typlore-build); refusing to "
            "overwrite it. If it is a build from before typlore wrote .typlore-build, delete it once; builds from now "
            "on carry it"))
        self.assertEqual(out.splitlines()[-1], "FAIL; nothing written")
        self.assertTrue((out_dir / "notes.txt").is_file())

    def test_a_folder_that_merely_holds_typlore_css_is_not_overwritten(self):
        out_dir = self.project / "src-like"
        out_dir.mkdir()
        (out_dir / "typlore.css").write_text("a stylesheet")
        (out_dir / "typlore.typ").write_text("keep me")
        code, out = run(self.wiki(intro=self.grounded()), "--out", str(out_dir))
        self.assertEqual(code, 1, out)
        self.assertIn("not a typlore build", out)
        self.assertTrue((out_dir / "typlore.typ").is_file())

    def test_a_previous_build_is_replaced_whole(self):
        wiki = self.wiki(intro=self.grounded())
        out_dir = self.project / "site"
        self.assertEqual(run(wiki, "--out", str(out_dir))[0], 0)
        (out_dir / "leftover.html").write_text("from an older build")
        code, out = run(wiki, "--out", str(out_dir))
        self.assertEqual(code, 0, out)
        self.assertFalse((out_dir / "leftover.html").exists())
        self.assertTrue((out_dir / ".typlore-build").is_file())
        self.assertEqual([p.name for p in self.project.iterdir() if p.name.startswith(".site-")], [])

    def test_malformed_config_ends_with_fail(self):
        wiki = Path(self.wiki(intro=self.grounded()))
        (wiki / "typlore.toml").write_text('name = "demo\nrepo = "x"\n')
        code, out = run(str(wiki))
        self.assertEqual(code, 1)
        self.assertIn("not valid TOML", out)
        self.assertEqual(out.rstrip().splitlines()[-1], "FAIL")

    def test_a_config_value_of_the_wrong_type_names_the_key_and_ends_with_fail(self):
        wiki = Path(self.wiki(intro=self.grounded()))
        (wiki / "typlore.toml").write_text('name = "demo"\nrepo = 3\n')
        code, out = run(str(wiki))
        self.assertEqual(code, 1)
        self.assertIn('`repo` must be a quoted string, like repo = "..."', out)
        self.assertEqual(out.rstrip().splitlines()[-1], "FAIL")

    def test_out_naming_a_file_ends_with_fail(self):
        target = self.project / "a-file"
        target.write_text("x")
        code, out = run(self.wiki(intro=self.grounded()), "--out", str(target))
        self.assertEqual(code, 1)
        self.assertIn("not a directory", out)
        self.assertTrue(out.rstrip().splitlines()[-1].startswith("FAIL"))

    def test_an_unexpected_error_still_ends_with_fail(self):
        with mock.patch("typlore.hosts.write_sources", side_effect=OSError("disk full")):
            code, out = run(self.wiki(intro=self.grounded()), "--out", str(self.project / "site"))
        self.assertEqual(code, 1)
        self.assertIn("unexpected error: OSError: disk full", out)
        self.assertEqual(out.rstrip().splitlines()[-1], "FAIL; nothing written")
        self.assertFalse((self.project / "site").exists())

    @unittest.skipUnless(OLD_PYTHON, "no Python 3.9 on this machine; install one with: uv python install 3.9")
    def test_an_old_python_ends_with_fail(self):
        env = {"PYTHONPATH": str(ROOT / "src"), "PATH": os.environ["PATH"]}
        asked = subprocess.run([OLD_PYTHON, "-c", "import sys; print(sys.executable); print(*sys.version_info[:3])"],
                               capture_output=True, text=True, env=env, check=True)
        exe, numbers = asked.stdout.splitlines()
        result = subprocess.run([OLD_PYTHON, "-B", "-m", "typlore.run", str(self.project)],
                                capture_output=True, text=True, env=env)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.splitlines(), [
            f"FAIL: typlore needs Python 3.11 or newer; {exe} is {numbers.replace(' ', '.')}"])

    def test_missing_config_fails_with_a_hint(self):
        code, out = run(str(self.project))
        self.assertEqual(code, 1)
        self.assertEqual(out.splitlines()[-2:], [
            f"  no typlore.toml in {self.project.resolve()}. See skill/SKILL.md, section Init", "FAIL"])

    def test_help_says_what_the_check_does_and_ends_with_pass(self):
        result = subprocess.run(["bash", str(ROOT / "scripts" / "check.sh"), "--help"], capture_output=True, text=True,
                                stdin=subprocess.DEVNULL, env={**os.environ, "COLUMNS": "100"})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Check a typlore wiki, and with --out build it: the same run on every host.",
                      result.stdout.splitlines())
        self.assertEqual(result.stdout.splitlines()[-1], "PASS")

    def test_a_usage_mistake_ends_with_fail_and_exit_1(self):
        for args in ((), (self.wiki(intro=self.grounded()), "--nope")):
            with self.subTest(args=args):
                code, out = run(*args)
                self.assertEqual(code, 1)
                self.assertIn("usage:", out)
                self.assertTrue(out.rstrip().splitlines()[-1].startswith("FAIL: "), out)


if __name__ == "__main__":
    unittest.main()
