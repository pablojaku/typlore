"""Tests for the test drivers in tests/helpers.py that other tests rely on to fail, not hang."""

import signal
import sys
import time
import unittest

from helpers import in_terminal

# Shows its question, then waits 5 seconds for Ctrl-C and says whether it came.
WAITS_FOR_CTRL_C = """
import sys, time

try:
    sys.stdout.write("Go? [")
    sys.stdout.flush()
    time.sleep(5)
except KeyboardInterrupt:
    print("\\nstopped by Ctrl-C")
    sys.exit(4)
print("\\nCtrl-C never came")
"""


class TerminalDriver(unittest.TestCase):
    def test_the_answer_is_typed_once_the_prompt_appears(self):
        code, shown = in_terminal(["bash", "-c", 'read -rp "Go? [" a; echo "got $a"'],
                                  answer="yes\n", prompt=b"? [", timeout=30)
        self.assertEqual(code, 0, shown)
        self.assertIn("got yes", shown)

    def test_ctrl_c_stops_the_command_even_when_the_test_run_itself_ignores_ctrl_c(self):
        before = signal.signal(signal.SIGINT, signal.SIG_IGN)   # what a run started with `&` from a script inherits
        self.addCleanup(signal.signal, signal.SIGINT, before)
        code, shown = in_terminal([sys.executable, "-c", WAITS_FOR_CTRL_C], answer="\x03", prompt=b"? [", timeout=30)
        self.assertEqual((code, shown.splitlines()[-1]), (4, "stopped by Ctrl-C"))

    def test_a_command_that_never_finishes_fails_the_test_instead_of_hanging(self):
        start = time.monotonic()
        with self.assertRaises(AssertionError) as caught:
            in_terminal(["bash", "-c", "echo waiting; sleep 60"], answer="y\n", prompt=b"? [", timeout=1)
        self.assertLess(time.monotonic() - start, 45)
        self.assertIn("did not finish within 1s", str(caught.exception))
        self.assertIn("waiting", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
