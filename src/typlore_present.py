"""Show a claim beside the lines it cites, the way a reviewer reads it (text or JSON)."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typlore_review import Item, Sources


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def enclosing(lines: list[str], first: int, last: int, path: str = "") -> str | None:
    """The line that says where a cited range sits: the nearest line above it that is
    indented less (a `def`, a `class`, an `if`), or in Markdown the nearest heading."""
    body = [line for line in lines[first - 1:last] if line.strip()]
    if not body:
        return None
    level = min(_indent(line) for line in body)
    for no in range(first - 1, 0, -1):
        line = lines[no - 1]
        if path.endswith(".md"):
            if line.startswith("#"):
                return f"{line.strip()} (line {no})"
        elif line.strip() and _indent(line) < level and line.strip()[0] not in "#@)]}":
            return f"{line.strip()} (line {no})"
    return None


def render(item: Item, sources: Sources, around: int, verdict: dict | None = None) -> str:
    """One claim beside its cited lines. Cited lines start with `>`; lines around them don't.
    `verdict`: the recorded one, if any (typlore_verdicts.Ledger.verdict)."""
    out = [f"## {item.id} · {item.page} {item.label}"]
    if item.heading:
        out.append(f"Panel: {item.heading}")
    out.append("Claim: " + item.claim.replace("\n", "\n  "))
    if item.context:
        shown = item.context.replace(item.claim, f"[[{item.claim}]]", 1)
        out.append(f"{'Figure' if item.kind == 'node' else 'Context (the claim is in [[ ]])'}: "
                   + shown.replace("\n", "\n  "))
    if verdict:
        out.append(f"Verdict: {verdict['verdict']} ({verdict.get('by', '?')}, {verdict.get('date', '?')})"
                   + (f": {verdict['note']}" if verdict.get("note") else ""))
    for cite in item.cites:
        lines = sources.lines(cite.commit, cite.path) or []
        first, last = cite.lines or (1, len(lines))
        inside = enclosing(lines, first, last, cite.path)
        out.append(f"Source [{cite.n}]: {cite.ref}" + (f"  inside: {inside}" if inside else ""))
        for no in range(max(1, first - around), min(len(lines), last + around) + 1):
            out.append(f"{'>' if first <= no <= last else ' '} {no:>5}  {lines[no - 1]}")
    return "\n".join(out)


def rows(items: list[Item], sources: Sources) -> list[dict]:
    """The claims as JSON-ready rows: what `pending --json` prints for a reviewer agent."""
    return [{"id": i.id, "page": i.page, "kind": i.kind, "claim": i.claim, "context": i.context,
             "heading": i.heading,
             "cites": [{"n": c.n, "ref": c.ref, "cited": sources.cited(c)} for c in i.cites]} for i in items]
