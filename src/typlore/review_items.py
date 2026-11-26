"""The claims the claim review judges, each with the cited lines that must support it.

A claim (an Item) is a sentence, or a diagram box, with every range it cites; markers side
by side after one sentence are one claim. claim_id names a claim together with its cited
code, so a verdict (typlore/verdicts.py) expires when either one changes. The command line
is typlore/review.py; the check reports the review through verdicts.check_review.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

from typlore.cites import Citation, Citations
from typlore.claims import extract_claims
from typlore.findings import ReviewError
from typlore.git import Git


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
    cites: tuple[Citation, ...]   # repo citations, each with its pinned commit and lines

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
    git: Git                # reads the cited files (typlore/git.py)


def cited_lines(git: Git, cite: Citation) -> list[str]:
    """The lines a repo citation points at: its range, or the whole file when it names none."""
    lines = git.lines(cite.commit, cite.path) or []
    return lines if cite.lines is None else lines[cite.lines[0] - 1:cite.lines[1]]


def claim_id(claim: str, context: str, cited: list[tuple[str, list[str]]]) -> str:
    """Names one claim about its cited code. It changes when the claim, the block around
    it or any cited line changes, and stays the same when a page only moves to a new
    commit or the lines only move. `cited`: (path, lines) of each range."""
    parts = [" ".join(claim.split()), " ".join(context.split())]
    for path, lines in cited:
        parts += [path, "\n".join(lines)]
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:10]


def build_items(loaded: Loaded) -> list[Item]:
    """Every cited claim, in reading order. Citations the checker fails (missing file)
    and external links are left out: there is nothing to read."""
    items = []
    for slug, html in loaded.html.items():
        claims = {c.n: c for c in extract_claims(html)}
        groups: dict[int, list[Citation]] = {}
        for cite in loaded.cites.repo(slug):  # n: the number the page itself gave the marker
            if loaded.git.lines(cite.commit, cite.path) is None:
                continue
            if cite.n not in claims:
                raise ReviewError(f"{slug}: citation [{cite.n}] ({cite.path}) has no marker in the built page")
            groups.setdefault(claims[cite.n].group, []).append(cite)
        for cites in groups.values():
            claim = claims[cites[0].n]
            ident = claim_id(claim.claim, claim.context, [(c.path, cited_lines(loaded.git, c)) for c in cites])
            items.append(Item(ident, slug, claim.kind, claim.claim, claim.context, claim.heading, tuple(cites)))
    return items
