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
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from typlore.cites import Citations
from typlore.claims import extract_claims
from typlore.findings import CheckError, Finding, report
from typlore.git import Git
from typlore.hosts import BundleHost
from typlore.present import render, rows
from typlore.verdicts import VERDICTS, Ledger, ReviewError, reviewed


@dataclass(frozen=True)
class Cited:
    """One cited range: citation number, file, lines and commit."""
    n: int
    path: str
    lines: tuple[int, int] | None
    commit: str

    @property
    def ref(self) -> str:
        span = "" if self.lines is None else f":{self.lines[0]}-{self.lines[1]}"
        return f"{self.path}{span}@{self.commit[:7]}"


@dataclass(frozen=True)
class Item:
    """One claim ready for review, with every range it cites. Markers that stand side
    by side after one sentence are one claim, judged against all their ranges together."""
    id: str
    page: str
    kind: str
    claim: str
    context: str
    heading: str
    cites: tuple[Cited, ...]

    @property
    def n(self) -> int:
        return self.cites[0].n

    @property
    def label(self) -> str:
        return "".join(f"[{c.n}]" for c in self.cites)

    @property
    def source(self) -> str:
        return ", ".join(c.ref for c in self.cites)


@dataclass(frozen=True)
class Loaded:
    """What a host hands the review: its pages as built, their citations, the repo."""
    html: dict[str, str]    # slug -> the page's HTML, in reading order
    cites: Citations        # every citation, with the number its marker shows
    git: Git                # reads the cited files (typlore_git)


class Sources:
    """Cited files at their pinned commits (Git reads each one once)."""

    def __init__(self, git: Git) -> None:
        self.git = git

    def lines(self, commit: str, path: str) -> list[str] | None:
        return self.git.lines(commit, path)

    def cited(self, cite: Cited) -> list[str]:
        lines = self.lines(cite.commit, cite.path) or []
        return lines if cite.lines is None else lines[cite.lines[0] - 1:cite.lines[1]]


def claim_id(claim: str, context: str, cited: list[tuple[str, list[str]]]) -> str:
    """Names one claim about its cited code. It changes when the claim, the block around
    it or any cited line changes, and stays the same when a page only moves to a new
    commit or the lines only move. `cited`: (path, lines) of each range."""
    parts = [" ".join(claim.split()), " ".join(context.split())]
    for path, lines in cited:
        parts += [path, "\n".join(lines)]
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:10]


def build_items(loaded: Loaded, sources: Sources) -> list[Item]:
    """Every cited claim, in reading order. Citations the checker fails (missing file)
    and external links are left out: there is nothing to read."""
    items = []
    for slug, html in loaded.html.items():
        claims = {c.n: c for c in extract_claims(html)}
        groups: dict[int, list[Cited]] = {}
        for cite in loaded.cites.repo(slug):  # n: the number the page itself gave the marker
            if sources.lines(cite.commit, cite.path) is None:
                continue
            if cite.n not in claims:
                raise ReviewError(f"{slug}: citation [{cite.n}] ({cite.path}) has no marker in the built page")
            groups.setdefault(claims[cite.n].group, []).append(Cited(cite.n, cite.path, cite.lines, cite.commit))
        for cites in groups.values():
            claim = claims[cites[0].n]
            ident = claim_id(claim.claim, claim.context, [(c.path, sources.cited(c)) for c in cites])
            items.append(Item(ident, slug, claim.kind, claim.claim, claim.context, claim.heading, tuple(cites)))
    return items


def check_review(wiki: Path, html: dict[str, str], cites: Citations, git: Git) -> tuple[list[Finding], str]:
    """The check's view of the claim review: findings, and a one-line summary of it.

    `html` maps each page's slug to its HTML. A wiki without reviews.json has not been
    reviewed: that is reported, not failed.
    """
    if not reviewed(wiki):
        return [], "not reviewed yet (no reviews.json; see the skill's Review step)"
    try:
        ledger = Ledger(wiki, build_items(Loaded(html, cites, git), Sources(git)))
    except ReviewError as err:
        raise CheckError(str(err)) from err
    return ledger.findings(), ledger.summary()


def _bundle_loader(wiki: Path, args: argparse.Namespace) -> Loaded:
    """Read a bundle-mode wiki (BundleHost builds it into a temp folder)."""
    try:
        host = BundleHost(wiki, args.repo, args.typst)
        built = host.read()
        return Loaded(built.html, built.cites, Git(host.repo))
    except CheckError as err:
        raise ReviewError(str(err)) from err


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # a usage mistake ends on FAIL too, exit 1 (argparse would exit 2)
        self.print_usage(sys.stdout)
        print(f"FAIL: {message}")
        sys.exit(1)


def _parser() -> argparse.ArgumentParser:
    ap = _Parser(description=__doc__.splitlines()[0])  # subcommands' parsers are _Parser too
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


def _pending(args, ledger: Ledger, sources: Sources) -> int:
    todo = ledger.pending(args.page)
    shown = todo[:args.limit] if args.limit else todo
    if args.json:
        print(json.dumps(rows(shown, sources), indent=2, ensure_ascii=False))
        return 0
    for item in shown:
        print(render(item, sources, args.around) + "\n")
    print(f"{len(shown)} of {len(todo)} pending claims shown" + (f" (page {args.page})" if args.page else ""))
    return 0


def _record(ledger: Ledger, changes: list[tuple[Item, str, str]], by: str) -> int:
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
    try:
        loaded = load(wiki, args)
        sources = Sources(loaded.git)
        items = build_items(loaded, sources)
        ledger = Ledger(wiki, items)
        by_id = {i.id: i for i in items}
        asked = args.ids if args.cmd == "show" else [args.id] if args.cmd == "set" else []
        unknown = [i for i in asked if i not in by_id]
        if unknown:
            raise ReviewError(f"no current claim has id {', '.join(unknown)}")
        if args.cmd == "pending":
            return _pending(args, ledger, sources)
        if args.cmd == "show":
            print("\n\n".join(render(by_id[i], sources, args.around, ledger.verdict(by_id[i])) for i in args.ids))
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
    except (ReviewError, CheckError) as err:  # CheckError: a cited file git can't read, with its fix
        print(f"  {err}")
        print("FAIL")
        return 1
    except Exception as err:  # still end on FAIL, whatever went wrong
        print(f"  unexpected error: {type(err).__name__}: {err}")
        print("FAIL")
        return 1

    print(f"typlore review: {wiki}")
    # unsupported claims fail; partial and unreviewed ones warn, so --strict fails them too
    passed, _ = report(ledger.findings(), strict=args.strict)
    print(f"{'PASS' if passed else 'FAIL'} ({ledger.summary()})")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
