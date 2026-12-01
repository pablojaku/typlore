"""The check's rules: each reads a built wiki and returns findings (FAIL or WARN) and a one-line note.

RULES, at the end, lists them in the order the check run (typlore/run.py) walks them on any
host: one step each. A new rule is one entry there. They read the documented repository only
through Git (typlore/git.py), which never writes to it (ADR 0004); a host (typlore/hosts.py)
builds the wiki, with Typst (typlore/typst.py) and its typlore.toml (typlore/config.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, NamedTuple

from typlore.cites import Citations, pinned, repo_relative
from typlore.findings import Finding
from typlore.git import Git
from typlore.hosts import Built
from typlore.layout import page_collisions
from typlore.sources import name_clashes
from typlore.verdicts import check_review


@dataclass(frozen=True)
class Checked:
    """What every rule reads: the wiki under check."""
    wiki: Path    # the wiki folder (reviews.json lives here)
    built: Built  # what its host handed over: pages, citations, examples and page HTML
    git: Git      # the documented repo, read-only (typlore/git.py)


class Outcome(NamedTuple):
    """What one rule found, and the line the check run prints under the rule's step."""
    findings: list[Finding]
    note: str


@dataclass(frozen=True)
class Rule:
    """One step of the check run: its title in the plan, and how it finds its findings."""
    title: str
    find: Callable[[Checked], Outcome]


def counted(findings: list[Finding], ok: str, noun: str, about: str = "") -> Outcome:
    """The usual note: "ok: <ok>" with no findings, "<n> <noun>" otherwise, then " (<about>)"."""
    note = f"{len(findings)} {noun}" if findings else f"ok: {ok}"
    return Outcome(findings, f"{note} ({about})" if about else note)


def _short(sha: str) -> str:
    return sha[:7]


def check_citations(cites: Citations, git: Git) -> list[Finding]:
    """Every repo citation must point at existing lines of a committed file."""
    findings = [Finding("FAIL", c.page, c.problem) for c in cites.problems()]
    for c in cites.repo():
        if not git.commit_exists(c.commit):
            findings.append(Finding("FAIL", c.page, f"commit {_short(c.commit)} not found in the repo (cited for {c.path})"))
            continue
        count = git.line_count(c.commit, c.path)
        where = f"{c.path} at {_short(c.commit)}"
        if count is None:
            findings.append(Finding("FAIL", c.page, f"{where}: file not found at that commit"))
        elif c.lines and c.lines[1] > count:
            findings.append(Finding(
                "FAIL", c.page,
                f"{where}: lines {c.lines[0]}-{c.lines[1]} run past the end of the file ({count} lines)"))
    # Every cited file gets its own source page and preview in the site (see typlore_sources).
    first_page: dict[tuple[str, str], str] = {}
    for c in cites.repo():
        first_page.setdefault((c.commit, c.path), c.page)
    for commit, path, problem in name_clashes(cites.files()):
        findings.append(Finding("FAIL", first_page[(commit, path)], problem))
    return findings


def declared_sources(page: dict) -> list[str] | None:
    """The page's `sources:`, or None if it isn't a list of repo-relative paths.

    In Typst, ("a.md") without a trailing comma is a string, not an array; taken as a
    list it would become one pathspec per character ("." matches the whole repo)."""
    sources = page.get("sources") or []
    ok = isinstance(sources, list) and all(repo_relative(s) for s in sources)
    return sources if ok else None


def page_paths(page: dict, cites: Citations) -> list[str]:
    """Repo paths a page depends on: its declared sources plus everything it cites."""
    cited = {c.path for c in cites.repo(page["slug"])}
    return sorted(set(declared_sources(page) or []) | cited)


def check_pages(pages: list[dict], cites: Citations, git: Git) -> list[Finding]:
    """Pages must be pinned to a real commit, grounded, linked upward and current."""
    findings = []
    for p in pages:
        slug, sha = p["slug"], p["commit"]
        paths = page_paths(p, cites)
        if not pinned(sha):
            findings.append(Finding("FAIL", slug, f"page commit {sha!r} is not a full 40-character SHA"))
        elif not git.commit_exists(sha):
            findings.append(Finding("FAIL", slug, f"page commit {_short(sha)} not found in the repo"))
        else:
            changed = git.changed_since(sha, paths)
            if changed:
                findings.append(Finding(
                    "WARN", slug,
                    f"stale: {', '.join(changed)} changed since {_short(sha)}. "
                    "Re-check the claims, then move the page to the new commit"))
            missing = [s for s in declared_sources(p) or [] if not git.path_exists(sha, s)]
            if missing:
                findings.append(Finding(
                    "WARN", slug, f"declared sources not in the repo at {_short(sha)}: {', '.join(missing)}"))
        if declared_sources(p) is None:
            findings.append(Finding(
                "FAIL", slug, f"sources must be a list of repo-relative paths (no leading /, no . or .. parts), "
                f"got {p.get('sources')!r}. In Typst one path needs a trailing comma: (\"a.md\",)"))
        dirty = git.uncommitted(paths)
        if dirty:
            findings.append(Finding(
                "WARN", slug,
                f"uncommitted changes in {', '.join(dirty)}; pages can only cite committed bytes"))
        if p["layer"] != "L0" and not p.get("up"):
            findings.append(Finding("WARN", slug, "no `up:` link to a shallower page"))
        if not any(c.kind == "repo" for c in cites.on(slug)):
            findings.append(Finding("WARN", slug, "cites no repository sources"))
    return findings


def check_presents(pages: list[dict], examples: list[dict]) -> list[Finding]:
    """A wiki presents its project, not only its code: an L0 page shows it in use.

    `examples` is the <typlore-example> metadata, one per `example` on a page.
    """
    front = [p["slug"] for p in pages if p["layer"] == "L0"]
    shown = {e["page"] for e in examples}
    if not front or shown & set(front):
        return []
    return [Finding("WARN", front[0], "no L0 page shows the project in use: add an `example` with what goes "
                    "in and what comes out (page-authoring.md, Present the project)")]


def _layout(w: Checked) -> Outcome:
    """The layout rule: one WARN for each collision typlore/layout.py finds in a page's diagrams."""
    found = [Finding("WARN", slug, f"diagram {line}; widen the diagram's `spacing:` or shorten the label")
             for slug, page in w.built.html.items() for line in page_collisions(page)]
    return counted(found, "no collisions", "collisions")


# The rules every host shares, in the order the check run walks them: one step each.
RULES: tuple[Rule, ...] = (
    Rule("Verify every citation at its pinned commit",
         lambda w: counted(check_citations(w.built.cites, w.git), "all citations verified", "problems")),
    Rule("Flag stale pages and uncommitted sources",
         lambda w: counted(check_pages(w.built.pages, w.built.cites, w.git),
                           "nothing stale", "findings", about=f"repo HEAD {_short(w.git.head())}")),
    Rule("Check that an L0 page shows the project in use",
         lambda w: counted(check_presents(w.built.pages, w.built.examples), "no example missing", "findings")),
    Rule("Check that no label or box in a diagram collides with another", _layout),
    Rule("Report the claim review (reviews.json: do the cited lines support each claim?)",
         lambda w: Outcome(*check_review(w.wiki, w.built.html, w.built.cites, w.git))),
)
