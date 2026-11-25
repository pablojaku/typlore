"""End-to-end tests: a temp repo, a temp wiki, and the real typst binary."""

import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, commit_files, make_repo, make_wiki, page
from typlore_run import main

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

    def test_malformed_config_ends_with_fail(self):
        wiki = Path(self.wiki(intro=self.grounded()))
        (wiki / "typlore.toml").write_text('name = "demo\nrepo = "x"\n')
        code, out = run(str(wiki))
        self.assertEqual(code, 1)
        self.assertIn("not valid TOML", out)
        self.assertEqual(out.rstrip().splitlines()[-1], "FAIL")

    @unittest.skipUnless(OLD_PYTHON, "needs a Python older than 3.11 at /usr/bin/python3")
    def test_an_old_python_ends_with_fail(self):
        result = subprocess.run([OLD_PYTHON, str(ROOT / "src" / "typlore_run.py"), str(self.project)],
                                capture_output=True, text=True)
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
