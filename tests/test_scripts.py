"""Tests for scripts/build.sh and scripts/check.sh."""

import os
import unittest
from unittest import mock

from helpers import at_terminal, make_repo, make_wiki, page, script, temp_dir

README = "".join(f"line {n}\n" for n in range(1, 6))


class Scripts(unittest.TestCase):
    def setUp(self):
        self.tmp = temp_dir(self)
        project = self.tmp
        sha = make_repo(project / "repo", {"README.md": README})
        good = page("intro", sha, body='Claim.#src("README.md", lines: (1, 2))')
        self.wiki = make_wiki(project, project / "repo", {"intro": good})

    def test_build_with_yes_writes_dist_and_ends_with_pass(self):
        result = script("build.sh", str(self.wiki), "-y")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.rstrip().splitlines()[-1], "PASS")
        self.assertIn("Plan:", result.stdout)
        self.assertTrue((self.wiki / "dist" / "index.html").is_file())

    def test_build_without_a_terminal_or_yes_fails_and_changes_nothing(self):
        result = script("build.sh", str(self.wiki))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertTrue(result.stdout.rstrip().splitlines()[-1].startswith("FAIL"), result.stdout)
        self.assertIn("-y", result.stdout)
        self.assertFalse((self.wiki / "dist").exists())

    def test_usage_mistakes_print_usage_and_end_with_fail(self):
        for name, args in (("build.sh", ()), ("build.sh", (str(self.wiki), "--nope")), ("check.sh", ()),
                           ("check.sh", (str(self.wiki), "--nope"))):
            with self.subTest(script=name, args=args):
                result = script(name, *args)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("usage:", result.stdout)
                self.assertTrue(result.stdout.rstrip().splitlines()[-1].startswith("FAIL"), result.stdout)

    def test_answering_no_cancels_with_fail_and_changes_nothing(self):
        code, text = at_terminal("build.sh", str(self.wiki), answer="n")
        self.assertEqual(code, 1, text)
        self.assertEqual(text.rstrip().splitlines()[-1], "FAIL: cancelled; nothing changed")
        self.assertFalse((self.wiki / "dist").exists())

    def test_scripts_run_in_typlore_s_own_environment_not_the_caller_s(self):
        foreign = temp_dir(self) / "someone-elses-venv"
        with mock.patch.dict(os.environ, {"UV_PROJECT_ENVIRONMENT": str(foreign)}):
            result = script("check.sh", str(self.wiki))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(foreign.exists())

    def test_check_is_read_only_and_ends_with_pass(self):
        result = script("check.sh", str(self.wiki))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(result.stdout.rstrip().splitlines()[-1].startswith("PASS"))
        self.assertFalse((self.wiki / "dist").exists())


if __name__ == "__main__":
    unittest.main()
