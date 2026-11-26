"""What a check finds, and how a run ends: the findings, worst first, then PASS or FAIL.

The check (typlore/run.py) and the claim review (typlore/review.py) both end this way.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable


@dataclass(frozen=True)
class Finding:
    level: str  # "FAIL" or "WARN"
    page: str
    message: str


class CheckError(Exception):
    """A step failed in a way that stops the run. Its message says what to fix."""


class ReviewError(CheckError):
    """The claim review cannot continue. Its message says what to fix."""


_ORDER = {"FAIL": 0, "WARN": 1}


def report(findings: Iterable[Finding], *, strict: bool = False,
           say: Callable[[str], None] = print) -> tuple[bool, str]:
    """Print the findings, failures first, then by page.

    Returns whether the run passes (no failures, and with `strict` no warnings either)
    and the count for its PASS or FAIL line: "1 failures, 2 warnings".
    """
    ordered = sorted(findings, key=lambda f: (_ORDER[f.level], f.page))
    for f in ordered:
        say(f"  {f.level} {f.page}: {f.message}")
    fails = sum(f.level == "FAIL" for f in ordered)
    warns = len(ordered) - fails
    return not (fails or (strict and warns)), f"{fails} failures, {warns} warnings"
