"""Build a typlore wiki into WIKI_DIR/dist, but only if every check passes.

Prints its plan, asks "Proceed? [Y/n]" at the terminal (-y builds without asking), checks
the wiki and writes the site only on a pass. Ends with one PASS or FAIL line, exit 0 or 1.

Usage: scripts/build.sh WIKI_DIR [-y] [--strict]
"""
from __future__ import annotations

import sys
from pathlib import Path

from typlore.command import Parser, ask, guarded
from typlore.run import check_wiki

PLAN = """typlore build: {wiki}
Plan:
  1. Check the wiki: it builds, every citation exists at its pinned commit,
     no page is stale. Read-only for the documented repo.
  2. Write the site to {out} (replaces the previous build there).
What changes:     only {out}
If a step fails:  nothing is written; the output names the failing check."""


def build(wiki: Path, *, yes: bool = False, strict: bool = False) -> int:
    """Print the plan, ask (unless `yes`), check the wiki and write WIKI/dist on a pass.
    Returns the exit code."""
    if not (wiki / "typlore.toml").is_file():
        print(f"FAIL: no typlore.toml in {wiki}")
        return 1
    wiki = wiki.resolve()
    out = wiki / "dist"
    print(PLAN.format(wiki=wiki, out=out))
    if not yes:
        answer = ask("Proceed?", default=True)
        if answer is None:
            print("FAIL: no terminal to ask on (an agent's shell?); rerun with -y to build without asking")
            return 1
        if not answer:
            print("FAIL: cancelled; nothing changed")
            return 1
    print("[1/2] Check the wiki")
    if check_wiki(wiki, out=out, strict=strict, say=lambda line: print(f"    {line}")) != 0:
        print(f"FAIL: the check failed (see above); {out} was not changed")
        return 1
    print("[2/2] Write the site")
    if not (out / "index.html").is_file():
        print(f"FAIL: {out}/index.html is missing after the build")
        return 1
    print(f"  ok: open {out}/index.html")
    print("PASS")
    return 0


def main(argv: list[str] | None = None) -> int:
    """The build's command line (scripts/build.sh runs it)."""
    parser = Parser(description=__doc__.splitlines()[0])
    parser.add_argument("wiki", help="wiki directory (holds typlore.toml)")
    parser.add_argument("-y", "--yes", action="store_true", help="build without asking")
    parser.add_argument("--strict", action="store_true", help="treat warnings as failures")
    args = parser.parse_args(argv)
    return guarded(lambda: build(Path(args.wiki), yes=args.yes, strict=args.strict))


if __name__ == "__main__":
    sys.exit(main())
