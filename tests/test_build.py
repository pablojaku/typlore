"""The check and the terminal are mocked here; tests/test_scripts.py runs the real build
through scripts/build.sh, with and without a terminal."""

import unittest
from unittest import mock

from helpers import captured, temp_dir
from typlore import build


class Build(unittest.TestCase):
    def setUp(self):
        self.wiki = temp_dir(self) / "wiki"
        self.wiki.mkdir()
        (self.wiki / "typlore.toml").write_text('name = "demo"\nrepo = ".."\n')
        self.out = self.wiki.resolve() / "dist"

    def passing_check(self, wiki, *, out, strict, say):
        say("PASS (1 pages, 1 citations, 0 failures, 0 warnings)")
        out.mkdir()
        (out / "index.html").write_text("<html></html>")
        return 0

    def run_build(self, answer=None, check=None, **kw) -> tuple[int, str, mock.Mock, mock.Mock]:
        check = check or mock.Mock(side_effect=self.passing_check)
        asked = mock.Mock(return_value=answer)
        with mock.patch.object(build, "check_wiki", check), mock.patch.object(build, "ask", asked):
            code, out = captured(lambda: build.build(self.wiki, **kw))
        return code, out, check, asked

    def test_with_yes_it_prints_the_plan_checks_without_asking_and_ends_with_pass(self):
        code, out, check, asked = self.run_build(yes=True, strict=True)
        self.assertEqual(code, 0, out)
        self.assertIn("Plan:\n  1. Check the wiki", out)
        self.assertIn(f"What changes:     only {self.out}", out)
        asked.assert_not_called()
        check.assert_called_once()
        self.assertEqual(check.call_args.kwargs["out"], self.out)
        self.assertTrue(check.call_args.kwargs["strict"])
        self.assertEqual(out.rstrip().splitlines()[-1], "PASS")

    def test_the_check_s_output_is_indented_under_its_step(self):
        _, out, _, _ = self.run_build(yes=True)
        self.assertIn("[1/2] Check the wiki\n    PASS (1 pages", out)

    def test_it_asks_with_yes_as_the_default(self):
        code, out, check, asked = self.run_build(answer=True)
        self.assertEqual(code, 0, out)
        asked.assert_called_once_with("Proceed?", default=True)

    def test_no_terminal_fails_names_y_and_does_not_check(self):
        code, out, check, _ = self.run_build(answer=None)
        self.assertEqual(code, 1)
        self.assertIn("rerun with -y", out.rstrip().splitlines()[-1])
        check.assert_not_called()

    def test_answering_no_cancels_and_does_not_check(self):
        code, out, check, _ = self.run_build(answer=False)
        self.assertEqual((code, out.rstrip().splitlines()[-1]), (1, "FAIL: cancelled; nothing changed"))
        check.assert_not_called()

    def test_a_failed_check_ends_with_fail_and_says_nothing_was_written(self):
        code, out, _, _ = self.run_build(yes=True, check=mock.Mock(return_value=1))
        self.assertEqual(code, 1)
        self.assertEqual(out.rstrip().splitlines()[-1], f"FAIL: the check failed (see above); {self.out} was not changed")

    def test_a_passed_check_that_left_no_index_html_ends_with_fail(self):
        self.out.mkdir()
        code, out, _, _ = self.run_build(yes=True, check=mock.Mock(return_value=0))
        self.assertEqual((code, out.rstrip().splitlines()[-2:]),
                         (1, ["[2/2] Write the site", f"FAIL: {self.out}/index.html is missing after the build"]))

    def test_a_wiki_without_typlore_toml_fails_before_the_plan(self):
        (self.wiki / "typlore.toml").unlink()
        code, out, check, asked = self.run_build(yes=True)
        self.assertEqual((code, out.strip()), (1, f"FAIL: no typlore.toml in {self.wiki}"))
        check.assert_not_called()


if __name__ == "__main__":
    unittest.main()
