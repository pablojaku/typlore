"""A wiki's citations, read once from their <typlore-cite> metadata.

Every citation carries its own number, `n`: the [n] its marker shows on the page. The
page template (typlore.typ) writes it, so nothing downstream counts citations again
and the claim review can't pair a verdict with the wrong claim.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterator

SHA_RE = re.compile(r"[0-9a-f]{40}")


def pinned(sha) -> bool:
    """A full commit SHA. A branch, a tag or a short SHA can point somewhere else later."""
    return isinstance(sha, str) and SHA_RE.fullmatch(sha) is not None


def repo_relative(path) -> bool:
    """A path inside the repo, written one way only: "src/a.py", or "docs/" for a folder.

    No leading "/", and no empty, "." or ".." parts: "./a.py" would be a second name for
    "a.py", and "../x" is outside the repo."""
    if not isinstance(path, str) or not path:
        return False
    parts = (path[:-1] if path.endswith("/") else path).split("/")
    return all(p not in ("", ".", "..") for p in parts)


@dataclass(frozen=True)
class Citation:
    page: str
    n: int                                 # the [n] its marker shows on the page
    kind: str                              # "repo" (lines of a file) or "url" (an outside page)
    path: str | None = None
    lines: tuple[int, int] | None = None   # none: the whole file
    commit: str | None = None
    url: str | None = None                 # an outside page's address and title (kind "url")
    title: str | None = None

    @property
    def ref(self) -> str:
        """How the review names a repo citation: path:first-last@commit."""
        span = "" if self.lines is None else f":{self.lines[0]}-{self.lines[1]}"
        return f"{self.path}{span}@{self.commit[:7]}"

    @property
    def problem(self) -> str | None:
        """Why this repo citation can't be checked at all, or None."""
        if self.kind != "repo":
            return None
        if not repo_relative(self.path):
            return f"{self.path!r} is not a repo-relative path (like \"src/a.py\")"
        if not pinned(self.commit):
            return f"{self.path} is cited at {self.commit!r}, not a full 40-character commit SHA"
        return None


class Citations:
    """Every citation of a wiki, in page order."""

    def __init__(self, metadata: list[dict]):
        counted: dict[str, int] = {}
        self._all: list[Citation] = []
        for m in metadata:
            counted[m["page"]] = counted.get(m["page"], 0) + 1
            lines = m.get("lines")
            self._all.append(Citation(
                page=m["page"],
                n=m.get("n", counted[m["page"]]),  # hand-written metadata (tests) may leave n out
                kind=m.get("kind", "repo"),
                path=m.get("path"),
                lines=(lines, lines) if isinstance(lines, int) else tuple(lines) if lines else None,
                commit=m.get("commit"),
                url=m.get("url"),
                title=m.get("title"),
            ))

    def __len__(self) -> int:
        return len(self._all)

    def __iter__(self) -> Iterator[Citation]:
        return iter(self._all)

    def on(self, page: str) -> list[Citation]:
        """All of a page's citations, by number."""
        return sorted((c for c in self._all if c.page == page), key=lambda c: c.n)

    def repo(self, page: str | None = None) -> list[Citation]:
        """Repo citations that can be checked: a repo path at a pinned commit. For one page,
        in the order of its numbers (reading order)."""
        cites = self._all if page is None else self.on(page)
        return [c for c in cites if c.kind == "repo" and c.problem is None]

    def problems(self) -> list[Citation]:
        """Repo citations that can't be checked: `problem` says why."""
        return [c for c in self._all if c.problem is not None]

    def files(self) -> list[tuple[str, str]]:
        """The distinct (commit, path) of the repo citations that can be checked, sorted."""
        return sorted({(c.commit, c.path) for c in self.repo()})
