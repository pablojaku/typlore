"""The host seam: what builds a wiki's site and hands its contents to the check.

A host turns a wiki into a built site plus what the check reads from it: each page's
metadata, its citations and examples, and each page's HTML. The host here:

  BundleHost (here)             Typst's bundle export compiles the whole wiki at once

Everything after the build (verifying citations, flagging stale pages, the layout check,
the claim review, PASS or FAIL) is the same on every host: typlore_run.run_check.
"""
from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from typlore_check import Typst, load_config
from typlore_cites import Citations


@dataclass
class Built:
    """What a host hands over once the wiki is built."""
    pages: list[dict]                 # <typlore-page> metadata, one per page
    cites: Citations                  # every citation (from <typlore-cite> metadata)
    examples: list[dict]              # <typlore-example> metadata, one per example
    html: dict[str, str]              # page slug -> the page as plain Typst HTML
    site: Path | None = field(default=None)  # the built site folder; none when only read


class Progress:
    """Numbers and prints the steps of one run: "[n/N] title", then what each step found."""

    def __init__(self, titles: tuple[str, ...], say: Callable[[str], None] = print):
        self.titles, self.say, self.done = titles, say, 0

    def step(self) -> None:
        self.done += 1
        self.say(f"[{self.done}/{len(self.titles)}] {self.titles[self.done - 1]}")

    def ok(self, text: str) -> None:
        self.say(f"  ok: {text}")

    def note(self, text: str) -> None:
        self.say(f"  {text}")


class Host(Protocol):
    """A way to build a wiki. Raise CheckError (typlore_findings) for a failure the reader can fix."""

    wiki: Path                   # the wiki folder (reviews.json lives here)
    steps: tuple[str, ...]       # titles of the host's own steps, in the order build() runs them

    @property
    def repo(self) -> Path:
        """The documented repository."""

    def build(self, progress: Progress, site: Path) -> Built:
        """Build the site into `site`, calling progress.step() once before each of `steps`."""

    def read(self) -> Built:
        """The pages, citations, examples and HTML only, as fast as the host allows (the claim review)."""


class BundleHost:
    """Bundle mode: one typst compile writes every page of the wiki."""

    steps = (
        "Build the site (every page link and reference must resolve)",
        "Read page and citation metadata",
    )

    def __init__(self, wiki: Path, repo: str | None = None, typst: str = "typst"):
        self.wiki, self._repo, self._binary = wiki, repo, typst
        self._typst: Typst | None = None

    def _config(self):
        cfg = load_config(self.wiki, self._repo)   # CheckError when typlore.toml is missing or wrong
        if self._typst is None:
            self._typst = Typst(cfg.entry, cfg.root, self._binary)
        return cfg

    @property
    def repo(self) -> Path:
        return self._config().repo

    def build(self, progress: Progress, site: Path) -> Built:
        self._config()
        progress.step()
        self._typst.build(site)
        progress.ok(f"{len(list(site.glob('*.html')))} HTML pages built")
        progress.step()
        built = self._read(site)
        n_repo = sum(1 for c in built.cites if c.kind == "repo")
        progress.ok(f"{len(built.pages)} wiki pages, {n_repo} repo citations, {len(built.cites) - n_repo} external")
        return built

    def read(self) -> Built:
        self._config()
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "site"
            self._typst.build(site)
            built = self._read(site)
        built.site = None
        return built

    def _read(self, site: Path) -> Built:
        pages = self._typst.query("typlore-page")
        return Built(
            pages=pages,
            cites=Citations(self._typst.query("typlore-cite")),
            examples=self._typst.query("typlore-example"),
            html={p["slug"]: (site / f"{p['slug']}.html").read_text(encoding="utf-8") for p in pages},
            site=site,
        )
