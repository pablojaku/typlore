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
from typing import Callable

from typlore.check import check_citations, check_layout, check_pages, check_presents
from typlore.command import Parser, guarded
from typlore.findings import CheckError, Finding, report
from typlore.git import Git
from typlore.hosts import BundleHost, Built, Host, Progress, write_site
from typlore.verdicts import check_review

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

    def run() -> int:
        with tempfile.TemporaryDirectory() as tmp:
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
