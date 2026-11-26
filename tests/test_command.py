"""Tests for what every command shares (src/typlore/command.py): one PASS or FAIL line, exit 0 or 1."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import captured
from typlore import candidates
from typlore.command import Parser, ask, guarded
from typlore.findings import CheckError


def parse(parser: Parser, *args: str) -> tuple[object, str]:
    return captured(parser.parse_args, list(args))


class ParserTests(unittest.TestCase):
    def setUp(self):
        self.parser = Parser(prog="demo")
        self.parser.add_argument("wiki")
        sub = self.parser.add_subparsers(dest="cmd")
        sub.add_parser("show").add_argument("ids", nargs="+")

    def test_a_missing_argument_prints_the_usage_and_ends_with_fail_and_exit_1(self):
        code, out = parse(self.parser)
        self.assertEqual(code, 1)
        self.assertIn("usage: demo", out)
        self.assertTrue(out.rstrip().splitlines()[-1].startswith("FAIL: "), out)

    def test_a_mistake_in_a_subcommand_ends_the_same_way(self):
        code, out = parse(self.parser, "wiki", "show")
        self.assertEqual(code, 1)
        self.assertIn("usage: demo wiki show", out)
        self.assertTrue(out.rstrip().splitlines()[-1].startswith("FAIL: "), out)

    def test_help_prints_the_help_and_ends_with_pass_and_exit_0(self):
        code, out = parse(self.parser, "--help")
        self.assertEqual(code, 0)
        self.assertIn("usage: demo", out)
        self.assertEqual(out.rstrip().splitlines()[-1], "PASS")

    def test_good_arguments_parse(self):
        self.assertEqual(self.parser.parse_args(["w", "show", "a", "b"]).ids, ["a", "b"])


class GuardedTests(unittest.TestCase):
    def run_guarded(self, work, **kw) -> tuple[int, list[str]]:
        said: list[str] = []
        return guarded(work, say=said.append, **kw), said

    def test_the_work_s_own_exit_code_is_returned_and_nothing_is_added(self):
        work = mock.Mock(return_value=0)
        self.assertEqual(self.run_guarded(work), (0, []))
        work.assert_called_once_with()

    def test_an_expected_error_prints_its_message_then_fail(self):
        code, said = self.run_guarded(mock.Mock(side_effect=CheckError("no typlore.toml in /w")))
        self.assertEqual((code, said), (1, ["  no typlore.toml in /w", "FAIL"]))

    def test_any_other_error_is_an_unexpected_error_and_still_ends_with_fail(self):
        code, said = self.run_guarded(mock.Mock(side_effect=RuntimeError("boom")))
        self.assertEqual((code, said), (1, ["  unexpected error: RuntimeError: boom", "FAIL"]))

    def test_expected_errors_can_be_chosen_and_fail_can_carry_a_note(self):
        code, said = self.run_guarded(mock.Mock(side_effect=KeyError("id")), expected=(KeyError,),
                                      after_fail="; nothing written")
        self.assertEqual((code, said), (1, ["  'id'", "FAIL; nothing written"]))


class AskTests(unittest.TestCase):
    """ask() talks to /dev/tty only; open() is mocked to stand in for the terminal."""

    def ask_with(self, typed: str | None, default: bool) -> tuple[object, str]:
        shown = io.StringIO()
        shown.close = lambda: None              # keep what was shown readable after the with block

        def fake_open(path, mode="r"):
            self.assertEqual(path, "/dev/tty")  # never stdin
            if typed is None:
                raise OSError("no terminal")
            return shown if mode == "w" else io.StringIO(typed)

        with mock.patch("builtins.open", fake_open):
            return ask("Proceed?", default=default), shown.getvalue()

    def test_enter_alone_takes_the_default_and_the_question_shows_it(self):
        self.assertEqual(self.ask_with("\n", default=True), (True, "Proceed? [Y/n] "))
        self.assertEqual(self.ask_with("\n", default=False), (False, "Proceed? [y/N] "))

    def test_y_or_yes_says_yes_and_anything_else_says_no(self):
        for typed, expected in (("y\n", True), ("YES\n", True), ("n\n", False), ("sure\n", False)):
            with self.subTest(typed=typed):
                self.assertEqual(self.ask_with(typed, default=False)[0], expected)

    def test_the_end_of_input_says_no_even_when_the_default_is_yes(self):
        self.assertEqual(self.ask_with("", default=True)[0], False)

    def test_no_terminal_gives_none(self):
        self.assertIsNone(self.ask_with(None, default=True)[0])


class CandidatesEndsOnFail(unittest.TestCase):
    def test_an_unexpected_error_in_a_candidates_command_ends_with_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "typlore.toml").write_text('name = "demo"\nrepo = "."\n')
            with mock.patch.object(candidates, "cmd_list", side_effect=OSError("disk full")):
                code, out = captured(candidates.main, [tmp])
        self.assertEqual(code, 1)
        self.assertEqual(out.splitlines()[-2:], ["  unexpected error: OSError: disk full", "FAIL"])


if __name__ == "__main__":
    unittest.main()
