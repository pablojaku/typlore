"""Read the documented repository through git, without ever writing to it (ADR 0004).

The check, the claim review and the source pages read cited files only through Git,
at their pinned commits, never from the working tree.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from typlore_findings import CheckError


def split_lines(text: str) -> list[str]:
    """A file's lines, numbered the way git, editors and code hosts number them.

    Only "\n" ends a line. str.splitlines() would also break on a form feed, a lone "\r",
    U+2028 and others, which shifts every line after them. A "\r" before "\n" (Windows
    line ends) is dropped from the line's text.
    """
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()  # the newline at the end of the file doesn't start another line
    return [line[:-1] if line.endswith("\r") else line for line in lines]


class Git:
    """Read-only queries against the documented repository.

    - GIT_OPTIONAL_LOCKS=0: `git status` would otherwise refresh the repo's index file
      when file timestamps are out of date, taking index.lock while it does; a `git add`
      or `git commit` running at that moment would fail.
    - GIT_LITERAL_PATHSPECS=1: a path is a path, not a pattern. Otherwise a cited
      `app/[slug]/page.tsx` also matches `app/s/page.tsx`, and a declared source like
      ":!src/a.py" would exclude a cited file from the stale check.
    - core.fsmonitor=false: with fsmonitor on, `git status` would start a file-watching
      daemon that keeps running and writes its files under .git.
    - GIT_NO_LAZY_FETCH=1: in a partial clone, reading a file whose contents were never
      downloaded would fetch them from the remote and write them into .git.
    """

    ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_LITERAL_PATHSPECS": "1", "GIT_NO_LAZY_FETCH": "1"}

    def __init__(self, repo: Path):
        self.repo = Path(repo)
        self._files: dict[tuple[str, str], list[str] | None] = {}

    def _cmd(self, *args: str) -> list[str]:
        return ["git", "-c", "core.fsmonitor=false", "-C", str(self.repo), *args]

    def _run(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(self._cmd(*args), capture_output=True, text=True, check=check, env=self.ENV)

    def head(self) -> str:
        return self._run("rev-parse", "HEAD").stdout.strip()

    def commit_exists(self, sha: str) -> bool:
        return self._run("cat-file", "-e", f"{sha}^{{commit}}", check=False).returncode == 0

    def file_text(self, sha: str, path: str) -> str | None:
        """Contents of `path` as committed at `sha`, or None if it isn't a file there.

        Read as bytes, so line ends stay as committed; bytes that aren't UTF-8 (a Latin-1
        comment, a binary file) become U+FFFD instead of stopping the check."""
        res = subprocess.run(self._cmd("cat-file", "blob", f"{sha}:{path}"), capture_output=True, env=self.ENV)
        if res.returncode == 0:
            return res.stdout.decode("utf-8", errors="replace")
        if self._entry(sha, path) == "blob":  # in the commit, but its contents aren't here
            raise CheckError(
                f"{path} is in commit {sha[:7]}, but its contents aren't in this clone (a partial "
                "clone?), and the check doesn't download. Download them once, then check again: "
                f"git -C {self.repo} cat-file -e {sha}:{path}")
        return None

    def lines(self, sha: str, path: str) -> list[str] | None:
        """The lines of `path` as committed at `sha`, numbered as git numbers them, or None if
        it isn't a file there. Read once per Git: the check, the claim review and the source
        pages all ask for the same cited files."""
        key = (sha, path)
        if key not in self._files:
            text = self.file_text(sha, path)
            self._files[key] = None if text is None else split_lines(text)
        return self._files[key]

    def line_count(self, sha: str, path: str) -> int | None:
        """How many lines `path` has at `sha`, or None if it isn't a file there."""
        lines = self.lines(sha, path)
        return None if lines is None else len(lines)

    def _entry(self, sha: str, path: str) -> str | None:
        """What `path` is at `sha` ("blob", "tree", ...), or None if it isn't there. Read from
        the commit's trees alone, so it works when a partial clone lacks the file's contents."""
        name = path.rstrip("/") or path
        out = self._run("ls-tree", "-z", sha, "--", name, check=False).stdout
        for record in out.split("\0"):
            info, _, found = record.partition("\t")
            if found == name:
                return info.split()[1]
        return None

    def path_exists(self, sha: str, path: str) -> bool:
        """`path` (a file or a folder) exists as committed at `sha`."""
        return self._entry(sha, path) is not None

    # --no-renames: finding renames compares file contents, which a partial clone may lack.
    def changed_since(self, sha: str, paths: list[str]) -> list[str]:
        if not paths:
            return []
        out = self._run("diff", "--no-renames", "--name-only", sha, "HEAD", "--", *paths).stdout
        return [p for p in out.splitlines() if p]

    def uncommitted(self, paths: list[str]) -> list[str]:
        if not paths:
            return []
        out = self._run("status", "--porcelain", "--no-renames", "--untracked-files=all", "--", *paths).stdout
        return [line[3:] for line in out.splitlines() if line]
