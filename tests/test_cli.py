"""End-to-end tests: a temp repo, a temp wiki, and the real typst binary."""

import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT, commit_files, make_repo, make_wiki, page
from typlore.run import main

README = "".join(f"line {n}\n" for n in range(1, 11))


def _old_python() -> str | None:
    """macOS's /usr/bin/python3 (3.9), if this machine has a Python that old there."""
    exe = Path("/usr/bin/python3")
    if not exe.exists():
        return None
    res = subprocess.run([str(exe), "-c", "import sys; print(sys.version_info < (3, 11))"],
                         capture_output=True, text=True)
    return str(exe) if res.stdout.strip() == "True" else None


OLD_PYTHON = _old_python()


def run(*args: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(args))
    return code, out.getvalue()


class CheckCommand(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)
        self.repo = self.project / "repo"
        self.sha = make_repo(self.repo, {"README.md": README})

    def tearDown(self):
        self.tmp.cleanup()

    def wiki(self, **pages: str) -> str:
        return str(make_wiki(self.project, self.repo, pages))

    def grounded(self, slug="intro", lines="(2, 3)", **kw) -> str:
        return page(slug, self.sha, body=f'Claim.#src("README.md", lines: {lines})', **kw)

    def test_grounded_wiki_passes(self):
        code, out = run(self.wiki(intro=self.grounded()))
        self.assertEqual(code, 0, out)
        self.assertTrue(out.rstrip().splitlines()[-1].startswith("PASS"), out)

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
        self.assertIn("FAIL", out)
        self.assertIn("10 lines", out)

    def test_broken_page_link_fails_the_build(self):
        bad = page("intro", self.sha, body='See @nowhere.#src("README.md", lines: 1)')
        code, out = run(self.wiki(intro=bad))
        self.assertEqual(code, 1)
        self.assertIn("nowhere", out)

    def test_stale_page_warns_and_strict_mode_fails(self):
        wiki = self.wiki(intro=self.grounded())
        commit_files(self.repo, {"README.md": README + "line 11\n"})
        code, out = run(wiki)
        self.assertEqual(code, 0, out)
        self.assertIn("stale", out)
        code, _ = run(wiki, "--strict")
        self.assertEqual(code, 1)

    def test_out_dir_keeps_the_built_site(self):
        wiki = self.wiki(intro=self.grounded())
        out_dir = self.project / "site"
        code, out = run(wiki, "--out", str(out_dir))
        self.assertEqual(code, 0, out)
        self.assertTrue((out_dir / "intro.html").is_file())
        self.assertTrue((out_dir / "index.html").is_file())
        self.assertTrue((out_dir / "typlore.css").is_file())

    def test_failing_check_writes_nothing(self):
        out_dir = self.project / "site"
        code, out = run(self.wiki(intro=self.grounded(lines="(9, 12)")), "--out", str(out_dir))
        self.assertEqual(code, 1, out)
        self.assertIn("nothing written", out)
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
        self.assertIn("refusing to overwrite", out)
        self.assertIn("delete it once", out)      # the cure for a build made before the marker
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
        with mock.patch("typlore.run.write_sources", side_effect=OSError("disk full")):
            code, out = run(self.wiki(intro=self.grounded()), "--out", str(self.project / "site"))
        self.assertEqual(code, 1)
        self.assertIn("unexpected error: OSError: disk full", out)
        self.assertEqual(out.rstrip().splitlines()[-1], "FAIL; nothing written")   # --out untouched
        self.assertFalse((self.project / "site").exists())

    @unittest.skipUnless(OLD_PYTHON, "needs a Python older than 3.11 at /usr/bin/python3")
    def test_an_old_python_ends_with_fail(self):
        result = subprocess.run([OLD_PYTHON, "-B", "-m", "typlore.run", str(self.project)],
                                capture_output=True, text=True, env={"PYTHONPATH": str(ROOT / "src")})
        self.assertEqual(result.returncode, 1)
        self.assertIn("needs Python 3.11", result.stdout.rstrip().splitlines()[-1])

    def test_missing_config_fails_with_a_hint(self):
        code, out = run(str(self.project))
        self.assertEqual(code, 1)
        self.assertIn("typlore.toml", out)

    def test_a_usage_mistake_ends_with_fail_and_exit_1(self):
        for args in ((), (self.wiki(intro=self.grounded()), "--nope")):
            with self.subTest(args=args), self.assertRaises(SystemExit) as stop:
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    main(list(args))
            self.assertEqual(stop.exception.code, 1)
            self.assertIn("usage:", out.getvalue())
            self.assertTrue(out.getvalue().rstrip().splitlines()[-1].startswith("FAIL: "), out.getvalue())


if __name__ == "__main__":
    unittest.main()
