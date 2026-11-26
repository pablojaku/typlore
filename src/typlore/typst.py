"""Typst, as the check uses it: compile the wiki bundle (the site, then the PDF) and query
the metadata its pages carry. Every failure is a CheckError that shows Typst's own error.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from typlore.findings import CheckError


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
