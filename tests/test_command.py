import contextlib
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

    def test_any_other_stop_ends_with_a_fail_line_that_says_why(self):
        code, out = captured(self.parser.exit, 2, "demo: something broke\n")
        self.assertEqual((code, out.splitlines()[-1]), (1, "FAIL: demo: something broke"))
        code, out = captured(self.parser.exit, 3)
        self.assertEqual((code, out.splitlines()[-1]), (1, "FAIL: the command line stopped (argparse status 3)"))


class GuardedTests(unittest.TestCase):
    def run_guarded(self, work, **kw) -> tuple[int, list[str]]:
        said: list[str] = []
        return guarded(work, say=said.append, **kw), said

    def test_the_work_s_own_exit_code_is_returned_and_nothing_is_added(self):
        ran: list[str] = []

        def work() -> int:
            ran.append("work")
            return 7

        self.assertEqual(self.run_guarded(work), (7, []))
        self.assertEqual(ran, ["work"])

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

    def test_ctrl_c_still_ends_with_fail(self):
        code, said = self.run_guarded(mock.Mock(side_effect=KeyboardInterrupt), after_fail="; nothing written")
        self.assertEqual((code, said), (1, ["  stopped by Ctrl-C", "FAIL; nothing written"]))


class _CtrlC(io.StringIO):
    def readline(self, *args):
        raise KeyboardInterrupt


class AskTests(unittest.TestCase):
    """ask() talks to /dev/tty only; open() is mocked to stand in for the terminal."""

    CTRL_C = "\x03"    # a real terminal turns it into SIGINT, which Python raises as KeyboardInterrupt

    def ask_with(self, typed: str | None, default: bool, ctrl_c_after: str = "") -> tuple[object, str]:
        """`typed`: what the person types; None for no terminal, CTRL_C for Ctrl-C while `ask`
        reads. `ctrl_c_after`: "write" or "flush" for a Ctrl-C that lands earlier, right after the
        question is written or flushed."""
        shown = io.StringIO()
        shown.close = lambda: None              # keep what was shown readable after the with block
        if ctrl_c_after:
            real = getattr(shown, ctrl_c_after)

            def interrupted(*args):
                setattr(shown, ctrl_c_after, real)      # once: what ask writes after the Ctrl-C must get through
                real(*args)
                raise KeyboardInterrupt

            setattr(shown, ctrl_c_after, interrupted)

        def fake_open(path, mode="r"):
            self.assertEqual(path, "/dev/tty")  # never stdin
            if typed is None:
                raise OSError("no terminal")
            if mode == "w":
                return shown
            return _CtrlC() if typed == self.CTRL_C else io.StringIO(typed)

        with mock.patch("builtins.open", fake_open):
            return ask("Proceed?", default=default), shown.getvalue()

    def test_enter_alone_takes_the_default_and_the_question_shows_it(self):
        self.assertEqual(self.ask_with("\n", default=True), (True, "Proceed? [Y/n] "))
        self.assertEqual(self.ask_with("\n", default=False), (False, "Proceed? [y/N] "))

    def test_y_or_yes_says_yes_and_anything_else_says_no(self):
        for default in (False, True):
            for typed, expected in (("y\n", True), ("YES\n", True), ("n\n", False), ("sure\n", False),
                                    ("yeah\n", False)):
                with self.subTest(typed=typed, default=default):
                    self.assertEqual(self.ask_with(typed, default=default)[0], expected)

    def test_the_end_of_input_says_no_even_when_the_default_is_yes(self):
        self.assertEqual(self.ask_with("", default=True)[0], False)

    def test_no_terminal_gives_none(self):
        self.assertIsNone(self.ask_with(None, default=True)[0])

    def test_ctrl_c_says_no_and_ends_the_question_s_line(self):
        self.assertEqual(self.ask_with(self.CTRL_C, default=True), (False, "Proceed? [Y/n] \n"))

    def test_ctrl_c_between_showing_the_question_and_reading_the_answer_says_no_too(self):
        for after in ("write", "flush"):
            with self.subTest(ctrl_c_after=after):
                answer: object = "Ctrl-C escaped ask()"
                with contextlib.suppress(KeyboardInterrupt):    # escaping, it would stop the whole test run
                    answer = self.ask_with("y\n", default=True, ctrl_c_after=after)
                self.assertEqual(answer, (False, "Proceed? [Y/n] \n"))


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
