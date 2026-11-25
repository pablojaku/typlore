#!/usr/bin/env python3
"""Review whether each cited claim in a typlore wiki is supported by the lines it cites.

The checker proves a citation exists. This tool pairs every claim with its cited lines,
so a reviewer (an agent or a person) can judge it, and keeps the verdicts in
WIKI_DIR/reviews.json. A verdict belongs to one claim and the code it cites: change the
sentence, its paragraph or a cited line and it expires, so the claim is reviewed again.
Citations placed side by side after one sentence are one claim, judged together.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from typlore_cites import Citations
from typlore_claims import extract_claims
from typlore_findings import CheckError, Finding
from typlore_git import Git
from typlore_verdicts import Ledger, ReviewError, reviewed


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
