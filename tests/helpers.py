"""Shared test helpers: isolated git repos, throwaway wiki projects, and the drivers every
test module uses to run typlore (its scripts, at a terminal or not, and its commands)."""

import contextlib
import io
import os
import pty
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

SHA = "811ed51d84af266f07452ffbf53db4a7540c4afe"   # a well-formed commit, for pages that are only compiled

# Ignore the user's git config (signing, hooks, default branch) in tests.
GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(
        ["git", "-C", str(repo), *args],
        env=GIT_ENV, check=True, capture_output=True, text=True,
    )
    return out.stdout.strip()


def make_repo(path: Path, files: dict[str, str]) -> str:
    """Create a git repo with `files` committed; return the commit SHA."""
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    return commit_files(path, files)


def commit_files(repo: Path, files: dict[str, str], message: str = "update") -> str:
    for rel, text in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def make_wiki(project: Path, repo: Path, pages: dict[str, str]) -> Path:
    """Create project/src (typlore library) and project/wiki with `pages`.

    `pages` maps a slug to the page's Typst body (everything after the import).
    Returns the wiki directory.
    """
    shutil.copytree(ROOT / "src", project / "src",   # the Typst library, without the Python package
                    ignore=shutil.ignore_patterns("typlore", "__pycache__"))
    wiki = project / "wiki"
    (wiki / "pages").mkdir(parents=True)
    (wiki / "typlore.toml").write_text(
        f'name = "demo"\nrepo = "{repo}"\ntypst_root = ".."\n'
    )
    includes = "\n".join(f'#include "pages/{slug}.typ"' for slug in pages)
    (wiki / "wiki.typ").write_text(
        '#import "../src/typlore.typ": *\n'
        '#let cfg = toml("typlore.toml")\n'
        '#show: wiki.with(name: cfg.name)\n'
        "#index-page()\n" + includes + "\n"
    )
    for slug, body in pages.items():
        (wiki / "pages" / f"{slug}.typ").write_text(
            '#import "../../src/typlore.typ": *\n' + body
        )
    return wiki


def page(slug: str, sha: str, layer: str = "L0", up: str = "none",
         body: str = "Text.", sources: str = "()") -> str:
    return (
        f'#wiki-page(slug: "{slug}", title: "Page {slug}", layer: "{layer}", '
        f'commit: "{sha}", summary: "About {slug}.", up: {up}, sources: {sources})'
        f"[\n  {body}\n]\n"
    )


def temp_dir(test: unittest.TestCase) -> Path:
    """A fresh folder for this test, deleted when the test ends."""
    return Path(test.enterContext(tempfile.TemporaryDirectory()))


def captured(command: Callable[..., Any], *args: Any) -> tuple[Any, str]:
    """Call `command` and return its result and everything it printed. A SystemExit
    (argparse ending a run) counts as returning its exit code."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            result = command(*args)
        except SystemExit as stop:
            result = stop.code
    return result, out.getvalue()


def build(wiki: Path) -> subprocess.CompletedProcess:
    """Compile a test wiki with typst alone, as typlore's check does (bundle export)."""
    return subprocess.run(
        ["typst", "compile", "wiki.typ", "dist", "-f", "bundle",
         "--features", "bundle,html", "--root", ".."],
        cwd=wiki, capture_output=True, text=True,
    )


def mark(n: int) -> str:
    """The HTML of citation marker [n], as the page template writes it."""
    return f'<sup class="tl-cite"><a href="#s{n}" aria-label="Source {n}">[{n}]</a></sup>'


def script(name: str, *args: str) -> subprocess.CompletedProcess:
    """Run scripts/<name>. A new session has no controlling terminal, like an agent's shell."""
    return subprocess.run(["bash", str(ROOT / "scripts" / name), *args],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL, start_new_session=True)


def at_terminal(name: str, *args: str, answer: str, prompt: bytes = b"? [",
                timeout: float = 120) -> tuple[int, str]:
    """Run scripts/<name> with a terminal, as a person would, and answer its question.

    `answer` is typed exactly as given once `prompt` appears ("Proceed? [Y/n]", "... into
    pages/? [y/N]"): "y\\n" is y then Enter, "\\x03" is Ctrl-C. Returns the exit code and
    everything the terminal showed. See in_terminal for `timeout`."""
    return in_terminal(["bash", str(ROOT / "scripts" / name), *args], answer=answer, prompt=prompt, timeout=timeout)


def in_terminal(argv: list[str], *, answer: str, prompt: bytes, timeout: float) -> tuple[int, str]:
    """Run `argv` in its own session with a pty as its terminal, and type `answer` once
    `prompt` appears. If it has not finished after `timeout` seconds (it never asked, or
    waits for more), its whole process group is killed and the test fails with what the
    terminal showed, instead of hanging."""
    pid, fd = pty.fork()
    if pid == 0:
        try:
            os.execvp(argv[0], argv)
        finally:
            os._exit(127)
    out, asked = b"", False
    deadline = time.monotonic() + timeout
    try:
        while True:
            ready, _, _ = select.select([fd], [], [], max(0.0, deadline - time.monotonic()))
            if not ready:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(pid, signal.SIGKILL)  # the child leads its session: bash, uv and python go together
                raise AssertionError(f"{' '.join(argv)} did not finish within {timeout:g}s; the terminal "
                                     "showed:\n" + out.decode(errors="replace"))
            try:
                chunk = os.read(fd, 1024)
            except OSError:  # the child closed the terminal
                break
            if not chunk:
                break
            out += chunk
            if not asked and prompt in out:
                os.write(fd, answer.encode())
                asked = True
    finally:
        _, status = os.waitpid(pid, 0)
        os.close(fd)
    return os.waitstatus_to_exitcode(status), out.decode().replace("\r", "")


def text_versions(html: str) -> list[str]:
    """What a screen reader gets in place of each drawing, highlight and all, in page order."""
    from typlore.built_page import TEXT_VERSION, all_text, parse, walk
    return [all_text(n) for n in walk(parse(html)) if TEXT_VERSION in n.classes]


def drawings(html: str) -> list[tuple[dict, str]]:
    """Each kit drawing on a page, in page order: its colour-key map (data-tl-key-map) and its SVG."""
    from typlore import built_page
    return [(d.key_map, d.svg) for d in built_page.drawings(html) if d.key_map is not None]


def colour_rules(css: str, sel: str) -> dict[tuple[str, str], tuple[str, str]]:
    """The theme rules under `sel` that paint a colour attribute: (attribute, colour) -> the
    (light, dark) pair it shows, mixed by --tl-darkness."""
    import re
    rule = (re.escape(sel) + r' svg \[(fill|stroke)="(#[0-9a-f]{6})"\] \{ \1: color-mix\(in srgb, '
            r'(#[0-9a-f]{6}), (#[0-9a-f]{6}) var\(--tl-darkness, 0%\)\); \}')
    return {(attr, c): (light, dark) for attr, c, light, dark in re.findall(rule, css)}


def painted(svg: str) -> set[str]:
    """Every colour a drawing paints with: its fill and stroke attributes."""
    import re
    return set(re.findall(r'(?:fill|stroke)="(#[0-9a-f]{6})"', svg))


GLYPH = '<symbol id="g" overflow="visible"><path d="M 0 0m 0 0h 5v 7h -5Z"/></symbol>'


def svg(*body: str, w: float = 200, h: float = 100) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {w} {h}"><defs>{GLYPH}</defs><g>{"".join(body)}</g></svg>')


def text(x: float, top: float, n: int = 4, fill: str = "#000000") -> str:
    """A run of n glyphs, each 5 wide and 7 tall, set the way Typst sets text (y flipped, a fill
    on each glyph). It covers x to x + 6n - 1, and top to top + 7."""
    uses = "".join(f'<use xlink:href="#g" x="{6 * i}" y="0" fill="{fill}"/>' for i in range(n))
    return f'<g transform="matrix(1 0 0 -1 {x} {top + 7})">{uses}</g>'


def rect(x: float, y: float, w: float, h: float, fill: str = "none", stroke: str = "#9aa5b1") -> str:
    dash = ' stroke-dasharray="3 3"' if fill == "none" else ""
    return f'<path fill="{fill}" stroke="{stroke}"{dash} transform="translate({x} {y})" d="M 0 0h {w}v {h}h -{w}Z"/>'


class Drawing:
    """A drawing written by hand the way the kit draws: each element paints colours of its own,
    and the map names them (what typlore-keys.typ writes in data-tl-key-map)."""

    def __init__(self, w: float = 200, h: float = 100):
        self.w, self.h, self.body, self.elements, self.keys = w, h, [], [], {}

    def element(self, kind: str, name: str) -> int:
        self.elements.append([kind, name])
        return len(self.elements) - 1

    def paint(self, owner: int, role: str) -> str:
        colour = f"#{len(self.keys) + 1:06x}"
        self.keys[colour] = [owner, role]
        return colour

    def node(self, x: float, y: float, n: int = 4, name: str = "a", width: float | None = None) -> "Drawing":
        """A box with its label inside, padded 7 on every side like the kit's nodes."""
        el = self.element("node", name)
        self.body += [rect(x, y, width or 6 * n - 1 + 14, 21, fill=self.paint(el, "fill")),
                      text(x + 7, y + 7, n, fill=self.paint(el, "ink"))]
        return self

    def tag(self, x: float, y: float, n: int = 4, kind: str = "edge", name: str = "a → b", drop: float = 1) -> "Drawing":
        """A label on its own plate, 9 tall: an edge's, or with kind="phase" a phase's.
        drop: how far below the plate's top the text starts (1 centres it)."""
        el = self.element(kind, name) if kind == "edge" else self.elements.index([kind, name])
        self.body += [rect(x, y, 6 * n - 1 + 4, 9, fill=self.paint(el, "plate")),
                      text(x + 2, y + drop, n, fill=self.paint(el, "ink"))]
        return self

    def phase(self, x: float, y: float, w: float, h: float, name: str = "Prepare") -> "Drawing":
        """A phase's dashed outline. Its own label: tag(..., kind="phase", name=name)."""
        el = self.element("phase", name)
        self.body.append(rect(x, y, w, h, stroke=self.paint(el, "line")))
        return self

    def add(self, *body: str) -> "Drawing":
        """Anything in no element's colours: text or shapes drawn by hand."""
        self.body += body
        return self

    def key_map(self) -> dict:
        return {"elements": self.elements, "keys": self.keys}

    def svg(self) -> str:
        return svg(*self.body, w=self.w, h=self.h)

    def measured(self):
        """The drawing as the layout check reads it (typlore.layout.Measured)."""
        from typlore import built_page, layout
        return layout.measure(built_page.Drawing(self.svg(), self.key_map(), None))

    def collisions(self) -> list:
        from typlore import layout
        return layout.collisions(self.measured(), "diagram 1")

    def found(self) -> list[str]:
        return [c.what for c in self.collisions()]
