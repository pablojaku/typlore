#!/usr/bin/env python3
"""Check a typlore wiki, and with --out build it: the same run on every host.

Read-only for the documented repository.

Usage: typlore_run.py WIKI_DIR [--repo PATH] [--out DIR] [--strict] [--typst BIN]

Exit code 0 means PASS, 1 means FAIL. The last line printed is PASS or FAIL.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

from typlore_check import (  # first: it stops with FAIL on a Python older than 3.11
    check_citations, check_layout, check_pages, check_presents, install_site,
)
from typlore_findings import CheckError, Finding, report
from typlore_git import Git
from typlore_hosts import BundleHost, Built, Host, Progress
from typlore_review import check_review
from typlore_search import write_search
from typlore_sources import write_sources

# The steps every host shares, run after the host's own steps.
SHARED_STEPS = (
    "Verify every citation at its pinned commit",
    "Flag stale pages and uncommitted sources",
    "Check that no label or box in a diagram collides with another",
    "Report the claim review (reviews.json: do the cited lines support each claim?)",
)

Finish = Callable[[Built, Git], None]


def run_check(host: Host, *, strict: bool = False, finish: Finish | None = None,
              say: Callable[[str], None] = print) -> int:
    """Build the wiki on `host`, check it, and print its findings and PASS or FAIL.

    On PASS, `finish(built, git)` runs (writing the site, for a build) before the PASS line.
    Returns the exit code: 0 for PASS, 1 for FAIL. Every way of failing ends with a FAIL line.
    """
    titles = (*host.steps, *SHARED_STEPS)
    unwritten = "; nothing written" if finish else ""
    say(f"typlore check: {host.wiki}")
    say("Plan (read-only for the documented repo):")
    for n, title in enumerate(titles, 1):
        say(f"  {n}. {title}")
    say("")
    progress = Progress(titles, say)
    with tempfile.TemporaryDirectory() as tmp:
        try:
            git = _repo(host)
            built = host.build(progress, Path(tmp) / "site")
            if progress.done != len(host.steps):
                raise CheckError(f"the host ran {progress.done} of its {len(host.steps)} steps")
            passed, counted = report(_shared_steps(progress, host.wiki, built, git), strict=strict, say=say)
            summary = f"{len(built.pages)} pages, {len(built.cites)} citations, {counted}"
            if not passed:
                say(f"FAIL ({summary}){unwritten}")
                return 1
            if finish:
                finish(built, git)
        except CheckError as err:
            say(f"  {err}")
            say(f"FAIL{unwritten}")
            return 1
        except Exception as err:  # still end on FAIL, whatever went wrong
            say(f"  unexpected error: {type(err).__name__}: {err}")
            say(f"FAIL{unwritten}")
            return 1
    say(f"PASS ({summary})")
    return 0


def _repo(host: Host) -> Git:
    git = Git(host.repo)
    try:
        git.head()
    except subprocess.CalledProcessError as err:
        raise CheckError(f"{host.repo} is not a git repository with commits") from err
    return git


def _shared_steps(progress: Progress, wiki: Path, built: Built, git: Git) -> list[Finding]:
    progress.step()
    cites = check_citations(built.cites, git)
    progress.note("ok: all citations verified" if not cites else f"{len(cites)} problems")
    progress.step()
    pages = check_pages(built.pages, built.cites, git) + check_presents(built.pages, built.examples)
    head = git.head()[:7]
    progress.note(f"ok: nothing stale (repo HEAD {head})" if not pages else f"{len(pages)} findings (repo HEAD {head})")
    progress.step()
    layout = check_layout(built.html)
    progress.note("ok: no collisions" if not layout else f"{len(layout)} collisions")
    progress.step()
    review, line = check_review(wiki, built.html, built.cites, git)
    progress.note(line)
    return cites + pages + layout + review


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # a usage mistake ends on FAIL too, exit 1 (argparse would exit 2)
        self.print_usage(sys.stdout)
        print(f"FAIL: {message}")
        sys.exit(1)


def main(argv: list[str] | None = None) -> int:
    """Bundle mode's command line (scripts/check.sh and scripts/build.sh run it)."""
    parser = _Parser(description=__doc__.splitlines()[0])
    parser.add_argument("wiki", help="wiki directory (holds typlore.toml)")
    parser.add_argument("--repo", help="documented repo; overrides typlore.toml")
    parser.add_argument("--out", help="keep the built site here (replaces a previous build)")
    parser.add_argument("--strict", action="store_true", help="treat warnings as failures")
    parser.add_argument("--typst", default="typst", help="typst binary")
    args = parser.parse_args(argv)
    wiki = Path(args.wiki).resolve()
    drafts = sorted((wiki / "candidates").glob("*.typ"))
    if drafts:
        print(f"note: {len(drafts)} draft pages in candidates/ are not part of this run; "
              f"see scripts/candidates.sh {args.wiki} list")
    finish = write_site(Path(args.out).resolve()) if args.out else None
    return run_check(BundleHost(wiki, args.repo, args.typst), strict=args.strict, finish=finish)


def write_site(out: Path) -> Callable[[Built, Git], None]:
    """Bundle mode's finish step: add the cited files and the search index, then install
    the site in `out`."""
    def finish(built: Built, git: Git) -> None:
        n = write_sources(built.site, built.cites, git)  # what citation clicks and previews open
        print(f"  ok: {n} cited files written to source/")
        print(f"  ok: search index written ({write_search(built.site, built.pages)} sections)")
        install_site(built.site, out)
        print(f"  wrote the site to {out}")
    return finish


if __name__ == "__main__":
    sys.exit(main())
