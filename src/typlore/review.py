#!/usr/bin/env python3
"""Review whether each cited claim in a typlore wiki is supported by the lines it cites.

The checker proves a citation exists. This tool pairs every claim with its cited lines,
so a reviewer (an agent or a person) can judge it, and keeps the verdicts in
WIKI_DIR/reviews.json. A verdict belongs to one claim and the code it cites: change the
sentence, its paragraph or a cited line and it expires, so the claim is reviewed again.
Citations placed side by side after one sentence are one claim, judged together.

Usage:
  scripts/review.sh WIKI_DIR                      summary; ends PASS or FAIL
  scripts/review.sh WIKI_DIR pending [--page SLUG] [--limit N] [--around K] [--json]
  scripts/review.sh WIKI_DIR show ID [ID ...]
  scripts/review.sh WIKI_DIR set ID VERDICT --by NAME [--note TEXT]
  scripts/review.sh WIKI_DIR apply FILE           FILE: {"by": NAME, "verdicts": [{"id", "verdict", "note"}]}

Verdicts: supported, partial (true, but these lines show only part of it), unsupported.
Read-only for the documented repo. `set` and `apply` change only reviews.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from typlore.cites import Citations
from typlore.claims import Claim, claims_of
from typlore.command import Parser, guarded
from typlore.findings import ReviewError, report
from typlore.git import Git
from typlore.hosts import BundleHost
from typlore.present import render, rows
from typlore.verdicts import VERDICTS, Ledger


@dataclass(frozen=True)
class Loaded:
    """What a host hands the review: its pages as built, their citations, the repo."""
    html: dict[str, str]    # slug -> the page's HTML, in reading order
    cites: Citations        # every citation, with the number its marker shows
    git: Git                # reads the cited files (typlore/git.py)


def _bundle_loader(wiki: Path, args: argparse.Namespace) -> Loaded:
    """Read a bundle-mode wiki (BundleHost builds it into a temp folder)."""
    host = BundleHost(wiki, args.repo, args.typst)
    built = host.read()
    return Loaded(built.html, built.cites, Git(host.repo))


def _parser() -> argparse.ArgumentParser:
    ap = Parser(description=__doc__.splitlines()[0])  # subcommands' parsers are Parsers too
    ap.add_argument("wiki", help="wiki directory (holds typlore.toml)")
    ap.add_argument("--repo", help="documented repo; overrides typlore.toml")
    ap.add_argument("--typst", default="typst", help="typst binary")
    ap.add_argument("--strict", action="store_true", help="status: pending and partial claims fail too")
    sub = ap.add_subparsers(dest="cmd")
    pend = sub.add_parser("pending", help="print the claims that still need a verdict")
    pend.add_argument("--page", help="only this page")
    pend.add_argument("--limit", type=int, help="at most this many claims")
    pend.add_argument("--around", type=int, default=2, help="lines shown around the cited range (default 2)")
    pend.add_argument("--json", action="store_true", help="machine-readable output")
    show = sub.add_parser("show", help="print claims by id, reviewed or not")
    show.add_argument("ids", nargs="+")
    show.add_argument("--around", type=int, default=2)
    one = sub.add_parser("set", help="record one verdict")
    one.add_argument("id")
    one.add_argument("verdict", choices=VERDICTS)
    one.add_argument("--by", required=True, help="who judged it")
    one.add_argument("--note", default="", help="required unless the verdict is supported")
    many = sub.add_parser("apply", help="record verdicts from a JSON file (- for stdin)")
    many.add_argument("file")
    many.add_argument("--by", help="who judged them; overrides the file's `by`")
    return ap


def _pending(args, ledger: Ledger, git: Git) -> int:
    todo = ledger.pending(args.page)
    shown = todo[:args.limit] if args.limit else todo
    if args.json:
        print(json.dumps(rows(shown, git), indent=2, ensure_ascii=False))
        return 0
    for claim in shown:
        print(render(claim, git, args.around) + "\n")
    print(f"{len(shown)} of {len(todo)} pending claims shown" + (f" (page {args.page})" if args.page else ""))
    return 0


def _record(ledger: Ledger, changes: list[tuple[Claim, str, str]], by: str) -> int:
    dropped = ledger.record(changes, by)
    print(f"recorded {len(changes)} verdicts by {by} in {ledger.path}"
          + (f"; dropped {dropped} for claims or code that changed" if dropped else ""))
    print(ledger.summary())
    return 0


def _verdict_file(file: str) -> tuple[list[tuple[str, str, str]], str | None]:
    """The (id, verdict, note) rows of an `apply` file, and its `by`."""
    try:
        text = sys.stdin.read() if file == "-" else Path(file).read_text(encoding="utf-8")
        data = json.loads(text)
        return [(r["id"], r["verdict"], r.get("note") or "") for r in data["verdicts"]], data.get("by")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
        raise ReviewError(f"{file} must be {{\"by\": NAME, \"verdicts\": [{{id, verdict, note}}]}}: {err}") from err


def main(argv: list[str] | None = None, load: Callable[[Path, argparse.Namespace], Loaded] = _bundle_loader) -> int:
    args = _parser().parse_args(argv)
    wiki = Path(args.wiki).resolve()
    # A CheckError (a ReviewError, or a cited file git can't read) says what to fix.
    return guarded(lambda: _run(args, wiki, load))


def _run(args: argparse.Namespace, wiki: Path, load: Callable[[Path, argparse.Namespace], Loaded]) -> int:
    loaded = load(wiki, args)
    claims = claims_of(loaded.html, loaded.cites, loaded.git)
    ledger = Ledger(wiki, claims)
    by_id = {c.id: c for c in claims}
    asked = args.ids if args.cmd == "show" else [args.id] if args.cmd == "set" else []
    unknown = [i for i in asked if i not in by_id]
    if unknown:
        raise ReviewError(f"no current claim has id {', '.join(unknown)}")
    if args.cmd == "pending":
        return _pending(args, ledger, loaded.git)
    if args.cmd == "show":
        print("\n\n".join(render(by_id[i], loaded.git, args.around, ledger.verdict(by_id[i])) for i in args.ids))
        return 0
    if args.cmd == "set":
        return _record(ledger, [(by_id[args.id], args.verdict, args.note)], args.by)
    if args.cmd == "apply":
        rows_, by = _verdict_file(args.file)
        by = args.by or by
        if not by:
            raise ReviewError("say who judged the claims: `by` in the file, or --by NAME")
        unknown = [i for i, _, _ in rows_ if i not in by_id]
        if unknown:
            raise ReviewError(f"no current claim has id {', '.join(unknown)}; nothing recorded")
        return _record(ledger, [(by_id[i], v, n) for i, v, n in rows_], by)
    print(f"typlore review: {wiki}")
    # unsupported claims fail; partial and unreviewed ones warn, so --strict fails them too
    passed, _ = report(ledger.findings(), strict=args.strict)
    print(f"{'PASS' if passed else 'FAIL'} ({ledger.summary()})")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
