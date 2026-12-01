#!/usr/bin/env python3
"""Write a project summary for a README from a typlore wiki, in GitHub's usual README layout.

The wiki is checked first, and the summary is written only if the check passes. It leaves
the documented repository alone. Citations appear as footnotes only with --citations.

Usage: scripts/readme.sh WIKI_DIR [--citations] [--out FILE] [--strict] [--typst BIN]

Exit code 0 means PASS, 1 means FAIL. The last line printed is PASS or FAIL.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from typing import Callable

from typlore.built_page import ANSWER, EXAMPLE, EXAMPLE_LABEL, EXAMPLE_SIDE, SCOPE, Node, parse, walk
from typlore.command import Parser, guarded
from typlore.config import Config, load_config
from typlore.findings import CheckError
from typlore.git import Git
from typlore.hosts import Built, BundleHost
from typlore.markdown import Converter, Notes, escape, join_url, link, tidy
from typlore.run import run_check

DEFAULT_NAME = "readme-summary.md"
MARKER = "<!-- typlore-readme:"      # the first line of every summary this command wrote
LAYERS = {"L0": "What", "L1": "Concepts", "L2": "Architecture", "L3": "Code"}   # as in typlore.typ
_LISTS = {"ul", "ol"}


def _has(node, tag: str, cls: str) -> bool:
    return isinstance(node, Node) and node.tag == tag and cls in node.classes


def _first(html: str, tag: str, cls: str) -> Node | None:
    return next((n for n in walk(parse(html)) if _has(n, tag, cls)), None)


def _answer(html: str) -> tuple[list, list]:
    """The answer box's content before its first list, and from it on; the scope line is left out."""
    box = _first(html, "section", ANSWER)
    kids = [c for c in (box.children if box else []) if not _has(c, "p", SCOPE)]
    cut = next((i for i, c in enumerate(kids) if isinstance(c, Node) and c.tag in _LISTS), len(kids))
    return kids[:cut], kids[cut:]


def compose(cfg: Config, pages: list[dict], html: dict[str, str], cites, *, citations: bool) -> tuple[str, int, int]:
    """The summary's Markdown, the number of its sections and of its footnotes."""
    order = sorted(pages, key=lambda p: p["layer"])      # reading order: by layer, then include order
    notes = Notes(cfg.repo_url) if citations else None
    conv = Converter({p["slug"] for p in pages}, cfg.site_url, cites, notes)
    top = [p for p in order if p["layer"] == "L0" and p["slug"] in html]

    lead, overview = [], []
    for i, page in enumerate(top):
        conv.page = page["slug"]
        head, rest = _answer(html[page["slug"]])
        if i == 0:
            lead = conv.blocks(head)
            overview += conv.blocks(rest)
        else:
            overview += conv.blocks(head + rest)
    sections = [(f"# {escape(cfg.name)}", lead)]
    sections += [("## Overview", overview)] if overview else []
    example = _example(top, html, conv)
    sections += [("## Example", example)] if example else []
    sections.append(("## Documentation", _documentation(cfg, order)))
    text = "\n\n".join("\n\n".join([head, *body]) for head, body in sections)
    marker = f"{MARKER} written from the {cfg.name} wiki by scripts/readme.sh. Edit the wiki, then run it again. -->"
    foot = "\n\n" + "\n".join(notes.lines) if notes and notes.lines else ""
    return f"{marker}\n{text}{foot}\n", len(sections) - 1, len(notes.lines) if notes else 0


def _example(top: list[dict], html: dict[str, str], conv: Converter) -> list[str]:
    """The first example on an L0 page: what goes in, what comes out, and its caption in italics."""
    for page in top:
        figure = _first(html[page["slug"]], "figure", EXAMPLE)
        if figure is None:
            continue
        conv.page = page["slug"]
        out = []
        for side in (n for n in walk(figure) if _has(n, "div", EXAMPLE_SIDE)):
            label = next((c for c in side.children if _has(c, "p", EXAMPLE_LABEL)), None)
            if label is not None:
                out.append(f"**{tidy(conv.inline(label.children))}**")
            out += conv.blocks([c for c in side.children if c is not label])
        caption = next((c for c in figure.children if isinstance(c, Node) and c.tag == "figcaption"), None)
        text = tidy(conv.inline(caption.children)) if caption is not None else ""
        return out + ([f"*{text}*"] if text else [])
    return []


def _documentation(cfg: Config, order: list[dict]) -> list[str]:
    intro = f"The {escape(cfg.name)} wiki explains the project at four depths, from what it does to its code."
    if cfg.site_url:
        intro += f" Read it at <{cfg.site_url}>, or as one PDF: {link(escape(cfg.pdf), join_url(cfg.site_url, cfg.pdf))}."
    out = [intro]
    for layer, name in LAYERS.items():
        items = []
        for page in (p for p in order if p["layer"] == layer):
            title = escape(page["title"])
            title = link(title, join_url(cfg.site_url, f"{page['slug']}.html")) if cfg.site_url else f"**{title}**"
            items.append(f"- {title}" + (f": {escape(page['summary'])}" if page.get("summary") else ""))
        if items:
            out += [f"### {layer} · {name}", "\n".join(items)]
    return out


def write_summary(path: Path, text: str) -> None:
    """Write `text` to `path` through a temp file and a rename, so a failure leaves the old file."""
    refuse_foreign(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def refuse_foreign(path: Path) -> None:
    """Only a file this command wrote (its first line is MARKER) is ever replaced."""
    if path.is_dir():
        raise CheckError(f"{path} is a directory; give --out a file name")
    if path.exists():
        with path.open(encoding="utf-8", errors="replace") as handle:
            first = handle.readline()
        if not first.startswith(MARKER):
            raise CheckError(f"{path} exists and was not written by scripts/readme.sh (its first line is not "
                             f"{MARKER} ...), so it is not overwritten. Choose another file with --out, "
                             "or move or delete it")


def write_readme(wiki: Path, target: Path, citations: bool,
                 say: Callable[[str], None] = print) -> Callable[[Built, Git], None]:
    """The finish step of the check: write the summary from the built wiki."""
    def finish(built: Built, git: Git) -> None:
        text, sections, notes = compose(load_config(wiki), built.pages, built.html, built.cites, citations=citations)
        write_summary(target, text)
        say(f"  ok: wrote {target} ({sections} sections, {notes} footnotes)")
    return finish


def summarize(wiki: Path, *, out: Path | None = None, citations: bool = False, strict: bool = False,
              typst: str = "typst", say: Callable[[str], None] = print) -> int:
    """Check the wiki and, on a pass, write its README summary. Returns the exit code."""
    target = out or wiki / DEFAULT_NAME
    say(f"typlore readme: write {target} from {wiki} after the check passes "
        f"(citations {'on' if citations else 'off'})")

    def run() -> int:
        refuse_foreign(target)      # before the long build, not after
        finish = write_readme(wiki, target, citations, say)
        return run_check(BundleHost(wiki, typst=typst), strict=strict, finish=finish, say=say)

    return guarded(run, say=say, after_fail="; nothing written")


def main(argv: list[str] | None = None) -> int:
    """The command line (scripts/readme.sh runs it)."""
    parser = Parser(description=__doc__.splitlines()[0])
    parser.add_argument("wiki", help="wiki directory (holds typlore.toml)")
    parser.add_argument("--citations", action="store_true", help="keep the wiki's citations, as footnotes")
    parser.add_argument("--out", help=f"write the summary here (default: WIKI_DIR/{DEFAULT_NAME})")
    parser.add_argument("--strict", action="store_true", help="treat warnings as failures")
    parser.add_argument("--typst", default="typst", help="typst binary")
    args = parser.parse_args(argv)
    return summarize(Path(args.wiki).resolve(), out=Path(args.out).resolve() if args.out else None,
                     citations=args.citations, strict=args.strict, typst=args.typst)


if __name__ == "__main__":
    sys.exit(main())
