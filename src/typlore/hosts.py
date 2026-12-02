"""The host seam: what builds a wiki's site and hands its contents to the check.

A host turns a wiki into a built site (BundleHost: with a PDF of it) plus what the check reads from it: each page's
metadata, its citations and examples, and each page's HTML. The host here:

  BundleHost (here)             Typst's bundle export compiles the whole wiki at once

Everything after the build (verifying citations, flagging stale pages, the layout check,
the claim review, PASS or FAIL) is the same on every host: typlore.run.run_check. After a
pass, each host finishes its own site and installs it with install_site (ADR 0011);
bundle mode's finish step is write_site.
"""
from __future__ import annotations

import dataclasses
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from typlore.cites import Citations
from typlore.config import load_config
from typlore.findings import CheckError
from typlore.git import Git
from typlore.search import write_search
from typlore.sources import write_sources
from typlore.typst import Typst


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
    """A way to build a wiki. Raise CheckError (typlore/findings.py) for a failure the reader can fix."""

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
        "Build the PDF of the whole wiki",
        "Read page and citation metadata",
    )

    def __init__(self, wiki: Path, repo: str | None = None, typst: str = "typst", entry: Path | None = None):
        """`entry`: compile this file instead of typlore.toml's entry (the candidates
        preview, typlore/candidates.py)."""
        self.wiki, self._repo, self._binary, self._entry = wiki, repo, typst, entry
        self._typst: Typst | None = None

    def _config(self):
        cfg = load_config(self.wiki, self._repo)   # CheckError when typlore.toml is missing or wrong
        if self._entry is not None:
            cfg = dataclasses.replace(cfg, entry=self._entry)
        if self._typst is None:
            self._typst = Typst(cfg.entry, cfg.root, self._binary)
        return cfg

    @property
    def repo(self) -> Path:
        return self._config().repo

    def build(self, progress: Progress, site: Path) -> Built:
        cfg = self._config()
        progress.step()
        # The two compiles don't depend on each other, so they run side by side. The PDF
        # waits outside `site`, which the site compile writes, and moves in at the end.
        with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(1) as pool:
            printing = pool.submit(self._typst.pdf, Path(tmp) / cfg.pdf)
            self._typst.build(site, pdf=cfg.pdf)
            progress.ok(f"{len(list(site.glob('*.html')))} HTML pages built")
            progress.step()
            left_out = printing.result()
            shutil.move(Path(tmp) / cfg.pdf, site / cfg.pdf)
        progress.ok(f"{cfg.pdf} ({(site / cfg.pdf).stat().st_size // 1024} KB), linked from every page's sidebar")
        for where in left_out:
            progress.note(f"left out of the PDF (HTML only, no print version): {where}")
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


def write_site(out: Path, say: Callable[[str], None] = print) -> Callable[[Built, Git], None]:
    """Bundle mode's finish step: add the cited files and the search index, then install
    the site in `out`."""
    def finish(built: Built, git: Git) -> None:
        n = write_sources(built.site, built.cites, git)  # what citation clicks and previews open
        say(f"  ok: {n} cited files written to source/")
        say(f"  ok: search index written ({write_search(built.site, built.pages)} sections)")
        install_site(built.site, out)
        say(f"  wrote the site to {out}")
    return finish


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
    old = staging / "old"
    installed = False
    try:
        site = staging / "site"
        shutil.copytree(built, site)
        (site / MARKER).write_text("Written by a typlore build. The next build replaces this whole folder.\n")
        if out.exists():
            out.rename(old)
        site.rename(out)
        installed = True
    except BaseException:
        if old.exists():
            try:
                old.rename(out)
            except BaseException as err:
                if old.exists():  # a signal can arrive just after the rename succeeded
                    raise CheckError(
                        f"could not restore the previous site to {out} after a failed or interrupted install "
                        f"({type(err).__name__}: {err}). The previous site is preserved at {old}; "
                        f"move it back to {out} once the destination is available") from err
        raise
    finally:
        # Never delete the only recoverable copy after a failed swap or rollback.
        if installed or not old.exists():
            shutil.rmtree(staging, ignore_errors=True)
