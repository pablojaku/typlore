"""What every typlore command shares: however it stops, it ends with one PASS or FAIL line
and exits 0 or 1 (a usage mistake and an unexpected error included).

The check (run.py), the claim review (review.py) and the review gate (candidates.py) build
their command lines with Parser and run their work through guarded().
"""
from __future__ import annotations

import argparse
import sys
from typing import Callable

from typlore.findings import CheckError


class Parser(argparse.ArgumentParser):
    """argparse's parser, except that a usage mistake prints the usage and a FAIL line and
    exits 1 (argparse exits 2), and --help ends with PASS. Subcommand parsers made from it
    are Parsers too."""

    def error(self, message: str):
        self.print_usage(sys.stdout)
        print(f"FAIL: {message}")
        sys.exit(1)

    def exit(self, status: int = 0, message: str | None = None):
        """--help ends here once the help is printed: like every run, it ends with PASS."""
        if message:
            print(message, end="")
        print("PASS" if status == 0 else "FAIL")
        sys.exit(0 if status == 0 else 1)


def guarded(work: Callable[[], int], expected: tuple[type[Exception], ...] = (CheckError,),
            say: Callable[[str], None] = print, after_fail: str = "") -> int:
    """Run `work` and return its exit code. If it raises, print why, then FAIL, and return 1.

    An `expected` error's message says what to fix, so it is printed as is; any other
    error is printed as "unexpected error: <type>: <message>". `after_fail` follows the
    word FAIL ("; nothing written").
    """
    try:
        return work()
    except expected as err:
        say(f"  {err}")
    except Exception as err:  # still end on FAIL, whatever went wrong
        say(f"  unexpected error: {type(err).__name__}: {err}")
    say(f"FAIL{after_fail}")
    return 1
