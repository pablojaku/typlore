"""The check's rules: each takes a wiki's metadata and returns findings (FAIL or WARN).

They read the documented repository only through Git (typlore/git.py), which never
writes to it (ADR 0004). typlore/run.py runs them in order on any host; a host
(typlore/hosts.py) builds the wiki, with Typst (typlore/typst.py) and its typlore.toml
(typlore/config.py).
"""

from __future__ import annotations

from typlore.cites import Citations, pinned, repo_relative
from typlore.findings import Finding
from typlore.git import Git
from typlore.layout import page_collisions
from typlore.sources import name_clashes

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


def check_layout(html: dict[str, str]) -> list[Finding]:
    """Diagram labels and boxes that collide (typlore/layout.py), by page slug."""
    return [Finding("WARN", slug, f"diagram {line}; widen the diagram's `spacing:` or shorten the label")
            for slug, page in html.items() for line in page_collisions(page)]
