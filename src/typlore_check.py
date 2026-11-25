"""The check's rules and its read-only tools: git, typst, the wiki's config, installing a site.

The rules take a wiki's metadata and return findings (FAIL or WARN). They read the
documented repository only through Git, which never writes to it (ADR 0004).
typlore_run.py runs them in order on any host; typlore_hosts.py builds the wiki.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11, such as macOS's /usr/bin/python3 (3.9)
    print(f"FAIL: typlore needs Python 3.11 or newer; {sys.executable} is {sys.version.split()[0]}")
    sys.exit(1)
from dataclasses import dataclass
from pathlib import Path

from typlore_cites import Citations, pinned, repo_relative
from typlore_findings import CheckError, Finding
from typlore_git import Git
from typlore_layout import page_collisions
from typlore_sources import name_clashes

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
    """Diagram labels and boxes that collide (typlore_layout.py), by page slug."""
    return [Finding("WARN", slug, f"diagram {line}; widen the diagram's `spacing:` or shorten the label")
            for slug, page in html.items() for line in page_collisions(page)]


def _typst_errors(stderr: str) -> str:
    lines = stderr.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("error")), 0)
    return "\n".join(lines[start:]).strip() or "typst failed without a message"


def _left_out(stderr: str) -> list[str]:
    """The source location of each "... was ignored during paged export" warning."""
    lines = stderr.splitlines()
    found = []
    for i, line in enumerate(lines):
        if "ignored during paged export" in line:
            where = next((m.group(1) for m in map(re.compile(r"┌─ (\S+)").search, lines[i + 1:i + 3]) if m), "?")
            found.append(where)
    return found


class Typst:
    """Compile and query the wiki bundle with the typst CLI."""

    def __init__(self, entry: Path, root: Path, binary: str = "typst"):
        self.entry, self.root, self.binary = entry, root, binary

    def _run(self, *args: str) -> subprocess.CompletedProcess:
        cmd = [self.binary, *args, "--root", str(self.root), "--features", "bundle,html"]
        try:
            return subprocess.run(cmd, capture_output=True, text=True)
        except FileNotFoundError as err:
            raise CheckError(f"typst not found ({self.binary}). Install Typst 0.15.1") from err

    def build(self, out_dir: Path, pdf: str | None = None) -> None:
        """Write the site. `pdf`: the PDF's file name, so the sidebar links to it."""
        extra = ("--input", f"typlore-pdf={pdf}") if pdf else ()
        res = self._run("compile", str(self.entry), str(out_dir), "-f", "bundle", *extra)
        if res.returncode != 0:
            raise CheckError("build failed:\n" + _typst_errors(res.stderr))

    def pdf(self, out_file: Path) -> list[str]:
        """Write the wiki as one PDF (typlore-print.typ). Returns where Typst left out
        HTML-only content: a page's own html.elem has no print version."""
        res = self._run("compile", str(self.entry), str(out_file), "-f", "pdf", "--input", "typlore-target=pdf")
        if res.returncode != 0:
            raise CheckError("PDF build failed:\n" + _typst_errors(res.stderr))
        return _left_out(res.stderr)

    def query(self, label: str) -> list[dict]:
        res = self._run("query", str(self.entry), f"<{label}>", "--field", "value",
                        "--target", "bundle")
        if res.returncode != 0:
            raise CheckError(f"query <{label}> failed:\n" + _typst_errors(res.stderr))
        return json.loads(res.stdout)


@dataclass(frozen=True)
class Config:
    name: str
    repo: Path
    entry: Path
    root: Path

    @property
    def pdf(self) -> str:
        return pdf_name(self.name)


def pdf_name(wiki_name: str) -> str:
    """The PDF's file name in the site: the wiki's name, safe in a URL ("My App" -> my-app-wiki.pdf)."""
    stem = re.sub(r"[^a-z0-9]+", "-", wiki_name.lower()).strip("-")
    return f"{stem}-wiki.pdf" if stem else "wiki.pdf"


def load_config(wiki: Path, repo_override: str | None = None) -> Config:
    path = wiki / "typlore.toml"
    if not path.is_file():
        raise CheckError(f"no typlore.toml in {wiki}. See skill/SKILL.md, section Init")
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as err:
        raise CheckError(f"{path} is not valid TOML: {err}") from err
    for key in ("name", "repo"):
        if key not in data:
            raise CheckError(f"typlore.toml needs `{key}`")
    repo = Path(repo_override) if repo_override else wiki / data["repo"]
    return Config(
        name=data["name"],
        repo=repo.resolve(),
        entry=(wiki / data.get("entry", "wiki.typ")).resolve(),
        root=(wiki / data.get("typst_root", ".")).resolve(),
    )


MARKER = ".typlore-build"  # in every installed site: what lets the next build replace it


def install_site(built: Path, out: Path) -> None:
    """Replace `out` with the built site.

    Only an empty directory, or one a typlore build installed (it holds MARKER), is
    replaced. The new site is copied next to `out` first and swapped in by renaming,
    so a failed copy leaves the previous build as it was.
    """
    if out.exists():
        if not out.is_dir():
            raise CheckError(f"{out} is not a directory; refusing to replace it")
        if any(out.iterdir()) and not (out / MARKER).is_file():
            raise CheckError(f"{out} is not empty and is not a typlore build (it has no {MARKER}); "
                             "refusing to overwrite it. If it is a build from before typlore wrote "
                             f"{MARKER}, delete it once; builds from now on carry it")
    out.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{out.name}-", dir=out.parent))
    try:
        site = staging / "site"
        shutil.copytree(built, site)
        (site / MARKER).write_text("Written by a typlore build. The next build replaces this whole folder.\n")
        old = staging / "old"
        if out.exists():
            out.rename(old)
        try:
            site.rename(out)
        except OSError:
            if old.exists():
                old.rename(out)
            raise
    finally:
        shutil.rmtree(staging, ignore_errors=True)
