"""The claims of a built wiki: what each citation has to support, and the lines it cites.

The checker proves a cited line range exists. The review asks the next question: do
those lines support the sentence? This module supplies both: the text each citation marker
follows on the page (its HTML, what the reader sees), and the lines the citation points at.

A marker's claim is the text between it and the marker before it in the same block
(paragraph, list item, table cell, caption). Markers that follow one another with no
text between them form one group: one claim, judged against all their cited ranges
together. A diagram node with code claims that the code implements the box, so its
claim is the node's label.

claims_of builds every Claim of a wiki, each with its cited lines. claim_id names a claim together with its cited
code, so a verdict (typlore/verdicts.py) expires when either one changes. The command line
is typlore/review.py; the check reports the review through verdicts.check_review.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from typlore.built_page import (DIAGRAM, HEADINGS, MESSAGE, NODE_SOURCE, STEP, TIMELINE_AT, TIMELINE_EVENT, Node,
                                clean, hidden, is_marker, marker_number, parse, walk)
from typlore.cites import Citation, Citations
from typlore.findings import ReviewError
from typlore.git import Git

_BLOCKS = {"p", "li", "td", "th", "dd", "dt", "figcaption", "blockquote", "caption", "summary",
           "h1", "h2", "h3", "h4", "h5", "h6"}
_CONTAINERS = {"ul", "ol", "table", "figure"}           # their text belongs to inner blocks


@dataclass(frozen=True)
class MarkerText:
    """What one citation marker has to support: a step on the way to a Claim (claims_of)."""
    n: int          # the citation's number on its page
    group: int      # the number of the first citation that shares this claim (often n)
    kind: str       # "text": a sentence; "node": a diagram box
    claim: str      # what the cited lines must support
    context: str    # the whole block, when it says more than the claim
    heading: str    # the nearest heading above (the panel's question)


def _is_node_link(node: Node) -> bool:
    return node.tag == "a" and NODE_SOURCE in node.classes


def _tokens(node: Node, top: bool = True) -> list:
    """The text of one block in reading order, with its citation markers kept in place.
    Text of nested blocks and lists is left out: it belongs to their own markers."""
    out: list = []
    for child in node.children:
        if isinstance(child, str):
            out.append(child)
        elif is_marker(child):
            out.append(child)
        elif hidden(child):
            continue
        elif child.tag in _BLOCKS or child.tag in _CONTAINERS:
            continue
        elif child.tag == "br":
            out.append(" ")
        elif child.tag == "code":
            out.append("`" + _text(child) + "`")
        elif top and child.tag == "strong" and STEP in node.attrs:
            # A step's title is a label on the page, not part of the sentence: say so.
            out.append('Step "' + _text(child) + '": ')
        elif top and child.tag == "strong" and MESSAGE in node.attrs:
            out.append(f'Message {node.attrs[MESSAGE]} "{_text(child)}": ')
        elif top and child.tag == "strong" and TIMELINE_EVENT in node.classes:
            out.append(f'"{_text(child)}": ')
        elif TIMELINE_AT in child.classes:
            out.append(f"At {_text(child)}, ")
        else:
            out += _tokens(child, top=False)
    return out


def _text(node: Node) -> str:
    return clean("".join(t for t in _tokens(node) if isinstance(t, str)))


def _ancestor(node: Node, test) -> Node | None:
    cur = node.parent
    while cur is not None and not test(cur):
        cur = cur.parent
    return cur


def _block_claims(block: Node) -> dict[int, tuple[str, int]]:
    """Marker (by id) -> (its claim, the id of the first marker of its group), for every
    marker directly in `block`. A marker with no text since the one before joins its group."""
    claims, text, last, lead = {}, "", "", None
    for tok in _tokens(block):
        if isinstance(tok, str):
            text += tok
            continue
        seg = clean(text)
        if re.search(r"\w", seg) or lead is None:
            last, lead = seg, id(tok)
        claims[id(tok)] = (last, lead)
        text = ""
    return claims


def _rows(table: Node) -> list[Node]:
    return [n for n in walk(table) if n.tag == "tr"]


def _row_text(row: Node) -> str:
    return " | ".join(_text(c) for c in row.children if isinstance(c, Node) and c.tag in ("td", "th"))


def _context(block: Node) -> str:
    """The block's whole text. A table cell means little alone: a body cell comes with
    its row and the header row, a header cell (a claim about its column) with the table."""
    if block.tag in ("td", "th"):
        row = _ancestor(block, lambda n: n.tag == "tr")
        table = _ancestor(block, lambda n: n.tag == "table")
        if row is not None and table is not None:
            rows = _rows(table)
            in_head = block.tag == "th" or _ancestor(block, lambda n: n.tag == "thead") is not None
            keep = rows if in_head else [r for r in rows[:1] if r is not row] + [row]
            return "\n".join(_row_text(r) for r in keep)
    return _text(block)


def _whole(node: Node) -> str:
    """Everything a table, list or figure says: the claim of a marker placed after it."""
    if node.tag == "table":
        return "\n".join(_row_text(r) for r in _rows(node))
    own = _text(node)
    inner = [_whole(c) for c in node.children
             if isinstance(c, Node) and (c.tag in _BLOCKS or c.tag in _CONTAINERS)]
    return "\n".join(s for s in [own, *inner] if s)


def _before(block: Node) -> str:
    """The text of the element just before `block`, for a marker on a line of its own."""
    if block.parent is None:
        return ""
    earlier = [c for c in block.parent.children[:block.parent.children.index(block)] if isinstance(c, Node)]
    return _whole(earlier[-1]) if earlier else ""


def _figure_caption(link: Node) -> str:
    holder = _ancestor(link, lambda n: DIAGRAM in n.classes or n.tag == "figure")
    if holder is None:
        return ""
    caption = next((n for n in walk(holder) if n.tag == "figcaption"), None)
    return _text(caption) if caption is not None else ""


def extract_claims(html_text: str) -> list[MarkerText]:
    """Every citation on the page, in page order, with the text it has to support."""
    root = parse(html_text)
    claims: list[MarkerText] = []
    seen: set[int] = set()
    cache: dict[int, dict[int, tuple[str, int]]] = {}
    numbers: dict[int, int] = {}    # marker id -> its citation number
    heading = ""
    for node in walk(root):
        if node.tag in HEADINGS:
            heading = _text(node) or heading
        if _is_node_link(node):
            n = marker_number(node)
            if n is not None and n not in seen:
                seen.add(n)
                claims.append(MarkerText(n, n, "node", "Diagram box: " + clean(_text(node)),
                                    _figure_caption(node), heading))
        elif is_marker(node):
            n = marker_number(node)
            if n is None or n in seen:
                continue
            seen.add(n)
            numbers[id(node)] = n
            block = _ancestor(node, lambda a: a.tag in _BLOCKS) or node.parent
            if id(block) not in cache:
                cache[id(block)] = _block_claims(block)
            context = _context(block)
            claim, lead = cache[id(block)].get(id(node), ("", id(node)))
            claim = claim or context or _before(block)
            claims.append(MarkerText(n, numbers.get(lead, n), "text", claim, context if context != claim else "", heading))
    return claims


@dataclass(frozen=True)
class Cited:
    """One repo citation of a claim, with the file it points into as committed at its pinned commit."""
    cite: Citation
    file: tuple[str, ...]   # every line of the file

    @property
    def span(self) -> tuple[int, int]:
        """The first and last cited line: the citation's range, or the whole file when it names none."""
        return self.cite.lines or (1, len(self.file))

    @property
    def lines(self) -> tuple[str, ...]:
        """The cited lines."""
        first, last = self.span
        return self.file[first - 1:last]


@dataclass(frozen=True)
class Claim:
    """A sentence, or a diagram box, with every range it cites, as the claim review judges
    it. Markers that stand side by side after one sentence are one claim, judged against
    all their ranges together."""
    id: str
    page: str
    kind: str       # "text": a sentence; "node": a diagram box
    text: str       # what the cited lines must support
    context: str    # the whole block, when it says more than the text
    heading: str    # the nearest heading above (the panel's question)
    cited: tuple[Cited, ...]   # its repo citations, each with the file it points into

    @property
    def n(self) -> int:
        return self.cited[0].cite.n

    @property
    def label(self) -> str:
        return "".join(f"[{c.cite.n}]" for c in self.cited)

    @property
    def source(self) -> str:
        return ", ".join(c.cite.ref for c in self.cited)


def claim_id(claim: str, context: str, cited: list[tuple[str, tuple[str, ...]]]) -> str:
    """Names one claim about its cited code. It changes when the claim, the block around
    it or any cited line changes, and stays the same when a page only moves to a new
    commit or the lines only move. `cited`: (path, lines) of each range."""
    parts = [" ".join(claim.split()), " ".join(context.split())]
    for path, lines in cited:
        parts += [path, "\n".join(lines)]
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:10]


def claims_of(html: dict[str, str], cites: Citations, git: Git) -> list[Claim]:
    """Every claim of a built wiki, in reading order, each with the lines it cites, read here
    once. `html` maps each page's slug to its HTML. Citations the checker fails (missing
    file) and external links are left out: there is nothing to read."""
    claims = []
    for slug, page in html.items():
        marked = {m.n: m for m in extract_claims(page)}
        groups: dict[int, list[Cited]] = {}
        for cite in cites.repo(slug):  # n: the number the page itself gave the marker
            file = git.lines(cite.commit, cite.path)
            if file is None:
                continue
            if cite.n not in marked:
                raise ReviewError(f"{slug}: citation [{cite.n}] ({cite.path}) has no marker in the built page")
            groups.setdefault(marked[cite.n].group, []).append(Cited(cite, tuple(file)))
        for group in groups.values():
            first = marked[group[0].cite.n]
            ident = claim_id(first.claim, first.context, [(c.cite.path, c.lines) for c in group])
            claims.append(Claim(ident, slug, first.kind, first.claim, first.context, first.heading, tuple(group)))
    return claims
