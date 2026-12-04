import os
import shutil
import unittest
from unittest import mock

from helpers import ROOT, at_terminal, make_repo, make_wiki, page, script, temp_dir

README = "".join(f"line {n}\n" for n in range(1, 6))


class Scripts(unittest.TestCase):
    def setUp(self):
        self.tmp = temp_dir(self)
        project = self.tmp
        sha = make_repo(project / "repo", {"README.md": README})
        good = page("intro", sha, body='Claim.#src("README.md", lines: (1, 2))')
        self.wiki = make_wiki(project, project / "repo", {"intro": good})

    def path_with_uv(self, body: str) -> str:
        """A PATH whose `uv` is a stand-in: a shell script with this body."""
        fake = temp_dir(self) / "uv"
        fake.write_text("#!/bin/sh\n" + body)
        fake.chmod(0o755)
        return f"{fake.parent}{os.pathsep}{os.environ['PATH']}"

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

    def test_build_strict_fails_on_a_warning_and_writes_nothing(self):
        result = script("build.sh", str(self.wiki), "-y", "--strict")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines()[-2:], [
            "    FAIL (1 pages, 1 citations, 0 failures, 1 warnings); nothing written",
            f"FAIL: the check failed (see above); {self.wiki.resolve() / 'dist'} was not changed"])
        self.assertFalse((self.wiki / "dist").exists())

    def test_build_help_says_what_the_build_does_and_ends_with_pass(self):
        result = script("build.sh", "--help")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Build a typlore wiki into WIKI_DIR/dist, but only if every check passes.",
                      " ".join(result.stdout.split()))
        self.assertEqual(result.stdout.splitlines()[-1], "PASS")

    def test_usage_mistakes_print_usage_and_end_with_fail(self):
        for name, args in (("build.sh", ()), ("build.sh", (str(self.wiki), "--nope")), ("check.sh", ()),
                           ("check.sh", (str(self.wiki), "--nope"))):
            with self.subTest(script=name, args=args):
                result = script(name, *args)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("usage:", result.stdout)
                self.assertTrue(result.stdout.rstrip().splitlines()[-1].startswith("FAIL"), result.stdout)

    def test_answering_no_cancels_with_fail_and_changes_nothing(self):
        code, text = at_terminal("build.sh", str(self.wiki), answer="n\n")
        self.assertEqual(code, 1, text)
        self.assertEqual(text.rstrip().splitlines()[-1], "FAIL: cancelled; nothing changed")
        self.assertFalse((self.wiki / "dist").exists())

    def test_enter_alone_at_the_question_builds(self):
        code, text = at_terminal("build.sh", str(self.wiki), answer="\n")
        self.assertEqual(code, 0, text)
        self.assertIn("Proceed? [Y/n] ", text)
        self.assertEqual(text.rstrip().splitlines()[-1], "PASS")
        self.assertTrue((self.wiki / "dist" / "index.html").is_file())

    def test_ctrl_c_at_the_question_cancels_with_fail_and_changes_nothing(self):
        code, text = at_terminal("build.sh", str(self.wiki), answer="\x03")
        self.assertEqual(code, 1, text)
        self.assertEqual(text.rstrip().splitlines()[-1], "FAIL: cancelled; nothing changed")
        self.assertNotIn("Traceback", text)
        self.assertFalse((self.wiki / "dist").exists())

    def test_scripts_run_in_typlore_s_own_environment_not_the_caller_s(self):
        foreign = temp_dir(self) / "someone-elses-venv"
        with mock.patch.dict(os.environ, {"UV_PROJECT_ENVIRONMENT": str(foreign)}):
            result = script("check.sh", str(self.wiki))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(foreign.exists())

    def test_the_caller_s_uv_settings_for_other_projects_never_reach_uv(self):
        fake = temp_dir(self) / "uv"            # stands in for uv: prints the UV_ settings it was given
        fake.write_text('#!/bin/sh\nenv | grep "^UV_"\nexit 0\n')
        fake.chmod(0o755)
        caller = {"UV_PROJECT_ENVIRONMENT": "/elsewhere/.venv", "UV_PYTHON": "/elsewhere/python",
                  "UV_WORKING_DIR": "/elsewhere", "UV_NO_SYNC": "1", "UV_OFFLINE": "1",
                  "PATH": f"{fake.parent}{os.pathsep}{os.environ['PATH']}"}
        with mock.patch.dict(os.environ, caller):
            result = script("check.sh", str(self.wiki))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        seen = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        for name in ("UV_PROJECT_ENVIRONMENT", "UV_PYTHON", "UV_WORKING_DIR", "UV_NO_SYNC"):
            self.assertNotIn(name, seen)
        self.assertEqual(seen.get("UV_OFFLINE"), "1")   # how uv downloads stays the caller's choice

    def test_uv_runs_the_command_in_typlore_s_project_locked_without_dev_tools_and_quietly(self):
        with mock.patch.dict(os.environ, {"PATH": self.path_with_uv('printf "%s\\n" "$@"\n')}):
            result = script("check.sh", str(self.wiki), "--strict")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["run", "--project", str(ROOT), "--locked", "--no-dev", "--quiet",
                                                      "typlore-check", str(self.wiki), "--strict"])

    def test_a_uv_that_cannot_run_the_command_ends_with_fail_and_exit_1(self):
        with mock.patch.dict(os.environ, {"PATH": self.path_with_uv('echo "error: no such command"\nexit 2\n')}):
            result = script("check.sh", str(self.wiki))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "error: no such command", "FAIL: typlore-check did not finish (uv exit 2); see the message above"])

    def test_without_uv_it_ends_with_fail_and_says_where_to_get_it(self):
        tools = temp_dir(self)                  # a PATH with what the script itself needs, and no uv
        for tool in ("bash", "dirname"):
            (tools / tool).symlink_to(shutil.which(tool))
        with mock.patch.dict(os.environ, {"PATH": str(tools)}):
            result = script("check.sh", str(self.wiki))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines(),
                         ["FAIL: typlore runs through uv, which is not installed: https://docs.astral.sh/uv/"])

    def test_review_sh_runs_the_claim_review(self):
        result = script("review.sh", str(self.wiki), "pending")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines()[1:3], ["Panel: Page intro", "Claim: Claim."])
        self.assertEqual(result.stdout.splitlines()[-1], "1 of 1 pending claims shown")

    def test_check_is_read_only_and_ends_with_pass(self):
        result = script("check.sh", str(self.wiki))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(result.stdout.rstrip().splitlines()[-1].startswith("PASS"))
        self.assertFalse((self.wiki / "dist").exists())


if __name__ == "__main__":
    unittest.main()
