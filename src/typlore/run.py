#!/usr/bin/env python3
"""Check a typlore wiki, and with --out build it: the same run on every host.

Read-only for the documented repository.

Usage: scripts/check.sh WIKI_DIR [--repo PATH] [--out DIR] [--strict] [--typst BIN]

Exit code 0 means PASS, 1 means FAIL. The last line printed is PASS or FAIL.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, Sequence

from typlore.check import RULES, Checked, Rule
from typlore.command import Parser, guarded
from typlore.findings import CheckError, Finding, report
from typlore.git import Git
from typlore.hosts import BundleHost, Built, Host, Progress, write_site


Finish = Callable[[Built, Git], None]


def run_check(host: Host, *, strict: bool = False, finish: Finish | None = None,
              say: Callable[[str], None] = print, rules: Sequence[Rule] = RULES) -> int:
    """Build the wiki on `host`, check it, and print its findings and PASS or FAIL.

    The plan is the host's own steps, then one step per rule in `rules`, walked in order
    (typlore/check.py lists the rules every run uses).

    On PASS, `finish(built, git)` runs (writing the site, for a build) before the PASS line.
    Returns the exit code: 0 for PASS, 1 for FAIL. Every way of failing ends with a FAIL line.
    """
    titles = (*host.steps, *(rule.title for rule in rules))
    unwritten = "; nothing written" if finish else ""
    say(f"typlore check: {host.wiki}")
    say("Plan (read-only for the documented repo):")
    for n, title in enumerate(titles, 1):
        say(f"  {n}. {title}")
    say("")
    progress = Progress(titles, say)

    def run() -> int:
        with tempfile.TemporaryDirectory() as tmp:
            git = _repo(host)
            built = host.build(progress, Path(tmp) / "site")
            if progress.done != len(host.steps):
                raise CheckError(f"the host ran {progress.done} of its {len(host.steps)} steps")
            found = _walk(rules, progress, Checked(host.wiki, built, git))
            passed, counted = report(found, strict=strict, say=say)
            summary = f"{len(built.pages)} pages, {len(built.cites)} citations, {counted}"
            if not passed:
                say(f"FAIL ({summary}){unwritten}")
                return 1
            if finish:
                finish(built, git)
        say(f"PASS ({summary})")
        return 0

    return guarded(run, say=say, after_fail=unwritten)


def _repo(host: Host) -> Git:
    git = Git(host.repo)
    try:
        git.head()
    except subprocess.CalledProcessError as err:
        raise CheckError(f"{host.repo} is not a git repository with commits") from err
    return git


def _walk(rules: Sequence[Rule], progress: Progress, checked: Checked) -> list[Finding]:
    """Run each rule as its own step, in order: its title, then its note. Returns every finding."""
    findings: list[Finding] = []
    for rule in rules:
        progress.step()
        found, note = rule.find(checked)
        progress.note(note)
        findings += found
    return findings


def check_wiki(wiki: Path, *, repo: str | None = None, out: Path | None = None, strict: bool = False,
               typst: str = "typst", say: Callable[[str], None] = print) -> int:
    """Bundle mode: check the wiki in `wiki`, and with `out`, write its site there on a pass.
    Returns the exit code. The build (typlore/build.py) runs it with an indenting `say`."""
    drafts = sorted((wiki / "candidates").glob("*.typ"))
    if drafts:
        say(f"note: {len(drafts)} draft pages in candidates/ are not part of this run; "
            f"see scripts/candidates.sh {wiki} list")
    finish = write_site(out, say) if out else None
    return run_check(BundleHost(wiki, repo, typst), strict=strict, finish=finish, say=say)


def main(argv: list[str] | None = None) -> int:
    """Bundle mode's command line (scripts/check.sh runs it)."""
    parser = Parser(description=__doc__.splitlines()[0])
    parser.add_argument("wiki", help="wiki directory (holds typlore.toml)")
    parser.add_argument("--repo", help="documented repo; overrides typlore.toml")
    parser.add_argument("--out", help="keep the built site here (replaces a previous build)")
    parser.add_argument("--strict", action="store_true", help="treat warnings as failures")
    parser.add_argument("--typst", default="typst", help="typst binary")
    args = parser.parse_args(argv)
    out = Path(args.out).resolve() if args.out else None
    return check_wiki(Path(args.wiki).resolve(), repo=args.repo, out=out, strict=args.strict, typst=args.typst)


if __name__ == "__main__":
    sys.exit(main())
