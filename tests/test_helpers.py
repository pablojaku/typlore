"""Tests for the test drivers in tests/helpers.py that other tests rely on to fail, not hang."""

import time
import unittest

from helpers import in_terminal


class TerminalDriver(unittest.TestCase):
    def test_the_answer_is_typed_once_the_prompt_appears(self):
        code, shown = in_terminal(["bash", "-c", 'read -rp "Go? [" a; echo "got $a"'],
                                  answer="yes\n", prompt=b"? [", timeout=30)
        self.assertEqual(code, 0, shown)
        self.assertIn("got yes", shown)

    def test_a_command_that_never_finishes_fails_the_test_instead_of_hanging(self):
        start = time.monotonic()
        with self.assertRaises(AssertionError) as caught:
            in_terminal(["bash", "-c", "echo waiting; sleep 60"], answer="y\n", prompt=b"? [", timeout=1)
        self.assertLess(time.monotonic() - start, 20)
        self.assertIn("did not finish within 1s", str(caught.exception))
        self.assertIn("waiting", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
