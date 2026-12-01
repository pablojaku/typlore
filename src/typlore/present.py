"""Show a claim beside the lines it cites, the way a reviewer reads it (text or JSON)."""
from __future__ import annotations

from typlore.claims import Claim, cited_lines
from typlore.git import Git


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


def render(claim: Claim, git: Git, around: int, verdict: dict | None = None) -> str:
    """One claim beside its cited lines. Cited lines start with `>`; lines around them don't.
    `verdict`: the recorded one, if any (typlore.verdicts.Ledger.verdict)."""
    out = [f"## {claim.id} · {claim.page} {claim.label}"]
    if claim.heading:
        out.append(f"Panel: {claim.heading}")
    out.append("Claim: " + claim.text.replace("\n", "\n  "))
    if claim.context:
        shown = claim.context.replace(claim.text, f"[[{claim.text}]]", 1)
        out.append(f"{'Figure' if claim.kind == 'node' else 'Context (the claim is in [[ ]])'}: "
                   + shown.replace("\n", "\n  "))
    if verdict:
        out.append(f"Verdict: {verdict['verdict']} ({verdict.get('by', '?')}, {verdict.get('date', '?')})"
                   + (f": {verdict['note']}" if verdict.get("note") else ""))
    for cite in claim.cites:
        lines = git.lines(cite.commit, cite.path) or []
        first, last = cite.lines or (1, len(lines))
        inside = enclosing(lines, first, last, cite.path)
        out.append(f"Source [{cite.n}]: {cite.ref}" + (f"  inside: {inside}" if inside else ""))
        for no in range(max(1, first - around), min(len(lines), last + around) + 1):
            out.append(f"{'>' if first <= no <= last else ' '} {no:>5}  {lines[no - 1]}")
    return "\n".join(out)


def rows(claims: list[Claim], git: Git) -> list[dict]:
    """The claims as JSON-ready rows: what `pending --json` prints for a reviewer agent."""
    return [{"id": c.id, "page": c.page, "kind": c.kind, "claim": c.text, "context": c.context,
             "heading": c.heading,
             "cites": [{"n": cite.n, "ref": cite.ref, "cited": cited_lines(git, cite)} for cite in c.cites]}
            for c in claims]
