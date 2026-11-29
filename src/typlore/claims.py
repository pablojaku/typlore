"""Find what each citation on a built wiki page claims.

The checker proves a cited line range exists. The review asks the next question: do
those lines support the sentence? This module supplies the sentence. It reads a page's
HTML (what the reader sees) and returns, for every citation marker, the text it follows.

A marker's claim is the text between it and the marker before it in the same block
(paragraph, list item, table cell, caption). Markers that follow one another with no
text between them form one group: one claim, judged against all their cited ranges
together. A diagram node with code claims that the code implements the box, so its
claim is the node's label.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_BLOCKS = {"p", "li", "td", "th", "dd", "dt", "figcaption", "blockquote", "caption", "summary",
           "h1", "h2", "h3", "h4", "h5", "h6"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_NO_TEXT = {"style", "script", "svg", "template"}       # never part of a claim
_CONTAINERS = {"ul", "ol", "table", "figure"}           # their text belongs to inner blocks
# Class and attribute names that the page template (typlore.typ) and the diagram kit
# (typlore-diagram.typ) write, and that claims and the search index (search.py) depend on.
# tests/test_names.py checks that the Typst, JS and CSS sources still use these exact strings.
CITE_MARKER = "tl-cite"            # a citation's [n] marker
NODE_SOURCE = "tl-node-src"        # the hidden link to the code behind a diagram node
SOURCES = "tl-sources"             # a page's list of sources
NODE_SOURCES = "tl-node-sources"   # a diagram's hidden list of node links
TEXT_VERSION = "tl-sr"             # a diagram's text version, for screen readers
DIAGRAM = "tl-diagram"             # a diagram's figure
MESSAGE = "data-message"           # a sequence diagram's message, explained under the drawing
TIMELINE_EVENT = "tl-timeline-event"   # one event of a timeline
TIMELINE_AT = "tl-timeline-at"     # when it happened: a date, a version, a step
STEP = "data-step"                 # a walkthrough step: its title is a label, not part of the sentence
PANEL = "tl-panel"                 # a panel: a question and its answer, one search section
CALLOUT = "tl-callout"             # a callout: its own search section when outside a panel
CALLOUT_TITLE = "tl-callout-title" # a callout's title: the section's heading in search
ANSWER = "tl-answer"               # a page's answer box: the README summary's description and overview
SCOPE = "tl-scope"                 # the answer's scope line
EXAMPLE = "tl-example"             # an example: what goes in beside what comes out
EXAMPLE_SIDE = "tl-example-side"   # one side of it
EXAMPLE_LABEL = "tl-example-label" # a side's label, "What goes in" or "What comes out"
SITE = "tl-site"                   # the site's own parts (header, sidebar): never page text
_HIDDEN = {SOURCES, NODE_SOURCES, TEXT_VERSION}   # no claim text inside these


@dataclass(frozen=True)
class Claim:
    n: int          # the citation's number on its page
    group: int      # the number of the first citation that shares this claim (often n)
    kind: str       # "text": a sentence; "node": a diagram box
    claim: str      # what the cited lines must support
    context: str    # the whole block, when it says more than the claim
    heading: str    # the nearest heading above (the panel's question)


@dataclass(eq=False)
class Node:
    tag: str
    attrs: dict
    parent: "Node | None" = None
    children: list = field(default_factory=list)

    @property
    def classes(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = self.cur = Node("#root", {})

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs), self.cur)
        self.cur.children.append(node)
        if tag not in _VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, dict(attrs), self.cur))

    def handle_endtag(self, tag):
        node = self.cur
        while node is not None and node.tag != tag:
            node = node.parent
        if node is not None and node.parent is not None:
            self.cur = node.parent

    def handle_data(self, data):
        self.cur.children.append(data)


def _is_marker(node: Node) -> bool:
    return node.tag == "sup" and CITE_MARKER in node.classes


def _is_node_link(node: Node) -> bool:
    return node.tag == "a" and NODE_SOURCE in node.classes


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s+([.,;:!?)])", r"\1", text)


def _tokens(node: Node, top: bool = True) -> list:
    """The text of one block in reading order, with its citation markers kept in place.
    Text of nested blocks and lists is left out: it belongs to their own markers."""
    out: list = []
    for child in node.children:
        if isinstance(child, str):
            out.append(child)
        elif _is_marker(child):
            out.append(child)
        elif child.tag in _NO_TEXT or child.classes & _HIDDEN:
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
    return _clean("".join(t for t in _tokens(node) if isinstance(t, str)))


def hidden(node: Node) -> bool:
    """Whether a reader never sees `node`'s text: a style, script or drawing, or a list of sources."""
    return node.tag in _NO_TEXT or bool(node.classes & _HIDDEN)


def walk(node: Node):
    """Every element under `node`, in page order. A style, script or drawing is listed, but
    nothing inside it is."""
    for child in node.children:
        if isinstance(child, Node):
            yield child
            if child.tag not in _NO_TEXT:
                yield from walk(child)


def _ancestor(node: Node, test) -> Node | None:
    cur = node.parent
    while cur is not None and not test(cur):
        cur = cur.parent
    return cur


def _number(link: Node | None) -> int | None:
    found = re.search(r"(\d+)\s*$", (link.attrs.get("aria-label") or "") if link else "")
    return int(found.group(1)) if found else None


def _block_claims(block: Node) -> dict[int, tuple[str, int]]:
    """Marker (by id) -> (its claim, the id of the first marker of its group), for every
    marker directly in `block`. A marker with no text since the one before joins its group."""
    claims, text, last, lead = {}, "", "", None
    for tok in _tokens(block):
        if isinstance(tok, str):
            text += tok
            continue
        seg = _clean(text)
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


def parse(html_text: str) -> Node:
    """The page as a tree; its root holds everything."""
    parser = _Tree()
    parser.feed(html_text)
    parser.close()
    return parser.root


def all_text(node: Node, skip=lambda n: False) -> str:
    """Everything a reader sees under `node`, blocks separated by spaces: no citation
    markers, styles, scripts or drawings, and nothing under an element `skip` accepts."""
    parts: list[str] = []

    def visit(n: Node) -> None:
        for child in n.children:
            if isinstance(child, str):
                parts.append(child)
            elif (_is_marker(child) or child.tag in _NO_TEXT or child.classes & _HIDDEN or skip(child)):
                continue
            else:
                parts.append(" ")
                visit(child)
                parts.append(" ")
    visit(node)
    return _clean("".join(parts))


def extract_claims(html_text: str) -> list[Claim]:
    """Every citation on the page, in page order, with the text it has to support."""
    root = parse(html_text)
    claims: list[Claim] = []
    seen: set[int] = set()
    cache: dict[int, dict[int, tuple[str, int]]] = {}
    numbers: dict[int, int] = {}    # marker id -> its citation number
    heading = ""
    for node in walk(root):
        if node.tag in HEADINGS:
            heading = _text(node) or heading
        if _is_node_link(node):
            n = _number(node)
            if n is not None and n not in seen:
                seen.add(n)
                claims.append(Claim(n, n, "node", "Diagram box: " + _clean(_text(node)),
                                    _figure_caption(node), heading))
        elif _is_marker(node):
            n = _number(next((c for c in walk(node) if c.tag == "a"), None))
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
            claims.append(Claim(n, numbers.get(lead, n), "text", claim, context if context != claim else "", heading))
    return claims
