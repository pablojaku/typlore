#!/usr/bin/env python3
"""The review gate: the agent drafts pages into WIKI_DIR/candidates/, the owner promotes them.

A draft is candidates/<slug>.typ, a whole page file: a new page, or the next version of
pages/<slug>.typ. candidates/ sits beside pages/, so a draft's relative imports work in
both places and it moves into pages/ unchanged. Until it is promoted, nothing the wiki
builds or publishes contains it.

Usage:
  typlore_candidates.py WIKI_DIR [list]          the drafts: new or changed, and their titles
  typlore_candidates.py WIKI_DIR diff SLUG       a draft against the page it replaces
  typlore_candidates.py WIKI_DIR check [--strict] the wiki with every draft in it: the full
                                                 check, then a preview site in candidates/preview
  typlore_candidates.py WIKI_DIR promote [SLUG ...]   move drafts into pages/ (all if none named)
  typlore_candidates.py WIKI_DIR drop SLUG [SLUG ...] delete drafts the owner rejected

promote and drop ask the owner at a terminal; an agent's shell has none, so an agent
can't promote its own drafts. Every command ends with one PASS or FAIL line.
"""
from __future__ import annotations

import argparse
import datetime
import difflib
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from typlore_check import load_config  # first: it stops with FAIL on a Python older than 3.11
from typlore_findings import CheckError
from typlore_hosts import BundleHost
from typlore_run import run_check, write_site

DRAFTS = "candidates"
PREVIEW = "preview"                 # candidates/preview: the check's site, for the owner to read
PREVIEW_ENTRY = ".typlore-candidates.typ"   # beside wiki.typ while the check runs, then removed
INCLUDE = re.compile(r'^#include "(pages|candidates)/([a-z0-9][a-z0-9-]*)\.typ"[ \t]*$', re.M)
SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]*")


def _arg(text: str, name: str) -> str | None:
    """A string argument of the page's wiki-page call: slug, title, layer."""
    m = re.search(rf'\b{name}:\s*"((?:[^"\\]|\\.)*)"', text)
    return m.group(1) if m else None


@dataclass(frozen=True)
class Draft:
    slug: str
    path: Path            # candidates/<slug>.typ
    page: Path            # pages/<slug>.typ: what it replaces, or where it goes
    text: str

    @property
    def new(self) -> bool:
        return not self.page.is_file()

    @property
    def layer(self) -> str | None:
        return _arg(self.text, "layer")

    def describe(self) -> str:
        what = "new page" if self.new else "changes pages/" + self.page.name + _counts(self.page.read_text(), self.text)
        return f"{self.slug} ({self.layer or 'no layer'}): {_arg(self.text, 'title') or 'no title'}. {what}"


def _counts(old: str, new: str) -> str:
    plus = minus = 0
    for line in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0):
        if line.startswith("+") and not line.startswith("+++"):
            plus += 1
        elif line.startswith("-") and not line.startswith("---"):
            minus += 1
    return f" (+{plus} -{minus} lines)" if plus or minus else " (no change)"


def drafts(wiki: Path) -> list[Draft]:
    """Every draft, by slug. A file whose name isn't a slug, or whose page says another
    slug, is a mistake to fix before anything else."""
    out = []
    for path in sorted((wiki / DRAFTS).glob("*.typ")):
        slug, text = path.stem, path.read_text(encoding="utf-8")
        if not SLUG_RE.fullmatch(slug):
            raise CheckError(f"{DRAFTS}/{path.name}: a draft is named after its page's slug (a-z, 0-9, -)")
        said = _arg(text, "slug")
        if said != slug:
            raise CheckError(f"{DRAFTS}/{path.name} is a page with slug {said!r}; name the file {said}.typ")
        out.append(Draft(slug, path, wiki / "pages" / path.name, text))
    return out


def _pick(found: list[Draft], slugs: list[str]) -> list[Draft]:
    by_slug = {d.slug: d for d in found}
    unknown = [s for s in slugs if s not in by_slug]
    if unknown:
        raise CheckError(f"no draft named {', '.join(unknown)} in {DRAFTS}/")
    return [by_slug[s] for s in slugs] if slugs else found


def _layers(wiki: Path, found: list[Draft]) -> dict[str, str]:
    """Each page's layer: the drafts', then the published pages' (what the entry orders by)."""
    out = {p.stem: _arg(p.read_text(encoding="utf-8"), "layer") or "L9" for p in (wiki / "pages").glob("*.typ")}
    return out | {d.slug: d.layer or "L9" for d in found}


def add_include(entry: str, folder: str, slug: str, layers: dict[str, str]) -> str:
    """The entry with `#include "<folder>/<slug>.typ"` added in layer order: after the last
    include of a page at the same layer or shallower (SKILL.md: includes in layer order)."""
    line = f'#include "{folder}/{slug}.typ"'
    found = list(INCLUDE.finditer(entry))
    before = [m for m in found if layers.get(m.group(2), "L9") <= layers.get(slug, "L9")]
    if before:
        at = before[-1].end()
        return entry[:at] + "\n" + line + entry[at:]
    if found:
        at = found[0].start()
        return entry[:at] + line + "\n" + entry[at:]
    return entry.rstrip("\n") + "\n" + line + "\n"


def preview_entry(entry: str, found: list[Draft], layers: dict[str, str]) -> str:
    """The entry with every draft in place of its page, and every new draft added."""
    for d in found:
        if d.new:
            entry = add_include(entry, DRAFTS, d.slug, layers)
            continue
        old = f'#include "pages/{d.slug}.typ"'
        if old not in entry:
            raise CheckError(f"the wiki's entry has no `{old}` line for the draft {d.slug} to replace")
        entry = entry.replace(old, f'#include "{DRAFTS}/{d.slug}.typ"')
    return entry


def _ask_owner(question: str) -> bool:
    """Ask at the terminal, never on stdin: an agent's shell has no terminal, so only a
    person can say yes. The default is no."""
    try:
        with open("/dev/tty", "w") as out, open("/dev/tty") as answer:  # a tty can't be opened "r+"
            out.write(f"{question} [y/N] ")
            out.flush()
            return answer.readline().strip().lower() in ("y", "yes")
    except OSError as err:
        raise CheckError("this asks the wiki's owner at a terminal, and there is none (an agent's shell?). "
                         "Ask the owner to run it") from err


def _log(wiki: Path, operation: str, lines: list[str]) -> None:
    path = wiki / "log.md"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    entry = f"## [{datetime.date.today().isoformat()}] {operation}\n" + "".join(f"- {line}\n" for line in lines)
    path.write_text(text.rstrip("\n") + ("\n\n" if text.strip() else "") + entry, encoding="utf-8")


def cmd_list(wiki: Path) -> int:
    found = drafts(wiki)
    for d in found:
        print(f"  {d.describe()}")
    if found:
        print(f"  next: scripts/candidates.sh {wiki} check, then the owner reads candidates/{PREVIEW}/index.html")
    print(f"PASS ({len(found)} drafts)")
    return 0


def cmd_diff(wiki: Path, slug: str) -> int:
    d = _pick(drafts(wiki), [slug])[0]
    old = [] if d.new else d.page.read_text(encoding="utf-8").splitlines(keepends=True)
    sys.stdout.writelines(difflib.unified_diff(old, d.text.splitlines(keepends=True),
                                               f"pages/{slug}.typ", f"{DRAFTS}/{slug}.typ"))
    print(f"\nPASS ({'new page' if d.new else 'changed page'})")
    return 0


def cmd_check(wiki: Path, strict: bool, typst: str) -> int:
    found = drafts(wiki)
    if not found:
        print(f"PASS (no drafts in {DRAFTS}/)")
        return 0
    cfg = load_config(wiki)
    entry = cfg.entry.parent / PREVIEW_ENTRY   # beside the entry, so its relative paths still work
    entry.write_text(preview_entry(cfg.entry.read_text(encoding="utf-8"), found, _layers(wiki, found)),
                     encoding="utf-8")
    print(f"typlore candidates: the wiki with {len(found)} drafts in it ({', '.join(d.slug for d in found)})")
    try:
        out = wiki / DRAFTS / PREVIEW
        return run_check(BundleHost(wiki, typst=typst, entry=entry), strict=strict, finish=write_site(out))
    finally:
        entry.unlink(missing_ok=True)


def cmd_promote(wiki: Path, slugs: list[str]) -> int:
    chosen = _pick(drafts(wiki), slugs)
    if not chosen:
        print(f"PASS (no drafts in {DRAFTS}/)")
        return 0
    for d in chosen:
        print(f"  {d.describe()}")
    if not _ask_owner(f"Promote these {len(chosen)} drafts into pages/?"):
        print("FAIL: not promoted; nothing changed")
        return 1
    cfg = load_config(wiki)
    entry, layers = cfg.entry.read_text(encoding="utf-8"), _layers(wiki, chosen)
    was_new = {d.slug: d.new for d in chosen}
    for d in chosen:
        if was_new[d.slug]:
            entry = add_include(entry, "pages", d.slug, layers)
        d.page.parent.mkdir(exist_ok=True)
        shutil.copyfile(d.path, d.page)
    cfg.entry.write_text(entry, encoding="utf-8")
    for d in chosen:
        d.path.unlink()
    _log(wiki, f"promote | {len(chosen)} drafts",
         [f"{d.slug} ({'new' if was_new[d.slug] else 'changed'})" for d in chosen])
    print(f"  promoted into pages/: {', '.join(d.slug for d in chosen)}")
    print(f"  next: scripts/check.sh {wiki}, then review the new claims (scripts/review.sh {wiki} pending)")
    print("PASS")
    return 0


def cmd_drop(wiki: Path, slugs: list[str]) -> int:
    chosen = _pick(drafts(wiki), slugs)
    for d in chosen:
        print(f"  {d.describe()}")
    if not _ask_owner(f"Delete these {len(chosen)} drafts?"):
        print("FAIL: not dropped; nothing changed")
        return 1
    for d in chosen:
        d.path.unlink()
    _log(wiki, f"drop | {len(chosen)} drafts", [d.slug for d in chosen])
    print("PASS")
    return 0


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # a usage mistake ends on FAIL too, exit 1 (argparse would exit 2)
        self.print_usage(sys.stdout)
        print(f"FAIL: {message}")
        sys.exit(1)


def main(argv: list[str] | None = None) -> int:
    ap = _Parser(description=__doc__.splitlines()[0])
    ap.add_argument("wiki", help="wiki directory (holds typlore.toml)")
    ap.add_argument("--typst", default="typst", help="typst binary")
    sub = ap.add_subparsers(dest="cmd", parser_class=_Parser)
    sub.add_parser("list", help="the drafts")
    sub.add_parser("diff", help="a draft against its page").add_argument("slug")
    sub.add_parser("check", help="check the wiki with the drafts in it").add_argument("--strict", action="store_true")
    sub.add_parser("promote", help="move drafts into pages/").add_argument("slugs", nargs="*")
    sub.add_parser("drop", help="delete drafts").add_argument("slugs", nargs="+")
    args = ap.parse_args(argv)
    wiki = Path(args.wiki).resolve()
    try:
        if not (wiki / "typlore.toml").is_file():
            raise CheckError(f"no typlore.toml in {wiki}")
        if args.cmd == "diff":
            return cmd_diff(wiki, args.slug)
        if args.cmd == "check":
            return cmd_check(wiki, args.strict, args.typst)
        if args.cmd == "promote":
            return cmd_promote(wiki, args.slugs)
        if args.cmd == "drop":
            return cmd_drop(wiki, args.slugs)
        return cmd_list(wiki)
    except CheckError as err:
        print(f"  {err}")
        print("FAIL")
        return 1


if __name__ == "__main__":
    sys.exit(main())
