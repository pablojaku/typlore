"""Read a built wiki page: the HTML that Typst wrote for one page of the site.

Everything that reads a built page reads it here: the claim review (claims.py), the search
index (search.py), the README summary (readme.py, markdown.py) and the layout check
(layout.py). This module knows the page's shape once: its tree, the class and attribute
names the template and the diagram kit write, what a reader never sees, the number a
citation marker shows, and where each drawing sits with its colour-key map and its caption.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
_NO_TEXT = {"style", "script", "svg", "template"}       # never text a reader sees
# Class and attribute names that the page template (typlore.typ) and the diagram kit write and
# Python reads. tests/test_names.py checks that the Typst, JS and CSS sources still use these
# exact strings, and that every name here is in its contract (ADR 0012).
CITE_MARKER = "tl-cite"            # a citation's [n] marker
NODE_SOURCE = "tl-node-src"        # the hidden link to the code behind a diagram node
SOURCES = "tl-sources"             # a page's list of sources
NODE_SOURCES = "tl-node-sources"   # a diagram's hidden list of node links
TEXT_VERSION = "tl-sr"             # a diagram's text version, for screen readers
DIAGRAM = "tl-diagram"             # a diagram's figure
DRAWING = "tl-drawing"             # a kit drawing: the element that holds its SVG
KEY_MAP = "data-tl-key-map"        # a kit drawing's map of its colours (typlore-keys.typ)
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
_HIDDEN = {SOURCES, NODE_SOURCES, TEXT_VERSION}   # no text a reader sees inside these


@dataclass(eq=False)
class Node:
    tag: str
    attrs: dict
    parent: "Node | None" = None
    children: list = field(default_factory=list)

    @property
    def classes(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())


@dataclass(frozen=True)
class Drawing:
    """One drawing on a built page: a diagram's SVG, drawn by the kit or by hand."""
    svg: str                # the SVG exactly as the page holds it, from <svg to </svg>
    key_map: object         # a kit drawing's data-tl-key-map, read from JSON; None: no map, or not JSON
    caption: str | None     # every word of its figure's caption, markers' [n] too; None: no caption


class _Tree(HTMLParser):
    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=True)
        self.root = self.cur = Node("#root", {})
        self.text, self._lines = text, None
        self.svgs: dict[int, list[int]] = {}    # id(an svg's node) -> where its source starts and ends
        self.feed(text)
        self.close()

    def _here(self) -> int:
        """Where the tag being handled starts in the text."""
        if self._lines is None:
            self._lines = [0] + [m.end() for m in re.finditer("\n", self.text)]
        line, column = self.getpos()
        return self._lines[line - 1] + column

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs), self.cur)
        self.cur.children.append(node)
        if tag == "svg":
            self.svgs[id(node)] = [self._here()]
        if tag not in _VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, dict(attrs), self.cur))

    def handle_endtag(self, tag):
        node = self.cur
        while node is not None and node.tag != tag:
            node = node.parent
        if node is not None and node.parent is not None:
            if tag == "svg":
                self.svgs[id(node)].append(self.text.index(">", self._here()) + 1)
            self.cur = node.parent

    def handle_data(self, data):
        self.cur.children.append(data)


def parse(html_text: str) -> Node:
    """The page as a tree; its root holds everything."""
    return _Tree(html_text).root


def walk(node: Node):
    """Every element under `node`, in page order. A style, script or drawing is listed, but
    nothing inside it is."""
    for child in node.children:
        if isinstance(child, Node):
            yield child
            if child.tag not in _NO_TEXT:
                yield from walk(child)


def hidden(node: Node) -> bool:
    """Whether a reader never sees `node`'s text: a style, script or drawing, or a list of sources."""
    return node.tag in _NO_TEXT or bool(node.classes & _HIDDEN)


def is_marker(node: Node) -> bool:
    """Whether `node` is a citation's [n] marker."""
    return node.tag == "sup" and CITE_MARKER in node.classes


def marker_number(node: Node) -> int | None:
    """The citation number that a marker, or a diagram node's source link, shows: the number
    its link's label ends with ("Source 3"). None when it has no link or no number."""
    link = node if node.tag == "a" else next((c for c in walk(node) if c.tag == "a"), None)
    found = re.search(r"(\d+)\s*$", (link.attrs.get("aria-label") or "") if link else "")
    return int(found.group(1)) if found else None


def clean(text: str) -> str:
    """`text` as one line: runs of whitespace are one space, and none stands before punctuation."""
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s+([.,;:!?)])", r"\1", text)


def all_text(node: Node, skip=lambda n: False) -> str:
    """Everything a reader sees under `node`, blocks separated by spaces: no citation
    markers, styles, scripts or drawings, and nothing under an element `skip` accepts."""
    parts: list[str] = []

    def visit(n: Node) -> None:
        for child in n.children:
            if isinstance(child, str):
                parts.append(child)
            elif is_marker(child) or hidden(child) or skip(child):
                continue
            else:
                parts.append(" ")
                visit(child)
                parts.append(" ")
    visit(node)
    return clean("".join(parts))


def _words(node: Node) -> str:
    """Every word written under `node`, hidden or not, on one line."""
    def strings(n: Node):
        for child in n.children:
            if isinstance(child, str):
                yield child
            else:
                yield from strings(child)
    return " ".join("".join(strings(node)).split())


def _figure(node: Node) -> Node | None:
    cur = node.parent
    while cur is not None and cur.tag != "figure":
        cur = cur.parent
    return cur


def _read_map(node: Node) -> object:
    holder = node.parent
    attr = holder.attrs.get(KEY_MAP) if holder is not None and DRAWING in holder.classes else None
    try:
        return json.loads(attr) if attr is not None else None
    except ValueError:
        return None


def drawings(page_html: str) -> list[Drawing]:
    """Every drawing on the page, in page order: each <svg> that is closed and not inside
    another. A kit drawing brings the map its holder carries; one drawn by hand has none."""
    tree = _Tree(page_html)
    out: list[Drawing] = []
    for node in walk(tree.root):
        span = tree.svgs.get(id(node), [])
        if len(span) == 2:
            figure = _figure(node)
            caption = next((c for c in figure.children if isinstance(c, Node) and c.tag == "figcaption"),
                           None) if figure else None
            out.append(Drawing(page_html[span[0]:span[1]], _read_map(node),
                               _words(caption) if caption is not None else None))
    return out
