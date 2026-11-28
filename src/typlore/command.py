"""What every typlore command shares: however it stops, it ends with one PASS or FAIL line
and exits 0 or 1 (a usage mistake and an unexpected error included), and it asks a person
only at the terminal.

The check (run.py), the build (build.py), the claim review (review.py) and the review gate
(candidates.py) build their command lines with Parser, run their work through guarded(),
and ask with ask().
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
        """--help ends here once the help is printed: like every run, it ends with PASS. Any
        other stop ends like a usage mistake, with a FAIL line that says why."""
        if status != 0:
            self.error((message or "").strip() or f"the command line stopped (argparse status {status})")
        if message:
            print(message, end="")
        print("PASS")
        sys.exit(0)


def guarded(work: Callable[[], int], expected: tuple[type[Exception], ...] = (CheckError,),
            say: Callable[[str], None] = print, after_fail: str = "") -> int:
    """Run `work` and return its exit code. If it raises, print why, then FAIL, and return 1.

    An `expected` error's message says what to fix, so it is printed as is; any other
    error is printed as "unexpected error: <type>: <message>", and Ctrl-C as "stopped by
    Ctrl-C". `after_fail` follows the word FAIL ("; nothing written").
    """
    try:
        return work()
    except expected as err:
        say(f"  {err}")
    except Exception as err:  # still end on FAIL, whatever went wrong
        say(f"  unexpected error: {type(err).__name__}: {err}")
    except KeyboardInterrupt:
        say("  stopped by Ctrl-C")
    say(f"FAIL{after_fail}")
    return 1


def ask(question: str, default: bool) -> bool | None:
    """Ask a person at the terminal (/dev/tty), never on stdin: an agent's shell has no
    terminal, so only a person can answer (rule 10, ADR 0014).

    Prints "<question> [Y/n] " (or "[y/N] " when the default is no). Enter alone takes the
    default, y or yes says yes, anything else, the end of input (Ctrl-D) and Ctrl-C say no.
    Returns None when there is no terminal to ask on.
    """
    try:
        with open("/dev/tty", "w") as out, open("/dev/tty") as answers:  # a tty can't be opened "r+"
            out.write(f"{question} [{'Y/n' if default else 'y/N'}] ")
            out.flush()
            try:
                line = answers.readline()
            except KeyboardInterrupt:
                out.write("\n")     # the terminal shows ^C after the question: what follows gets its own line
                return False
    except OSError:
        return None
    if not line:            # the end of input, with no answer
        return False
    reply = line.strip().lower()
    return default if not reply else reply in ("y", "yes")
