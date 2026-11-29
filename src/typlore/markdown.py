"""A built wiki page's HTML as GitHub Markdown: what the page template writes inside an
answer and an example (paragraphs, lists, inline code, code blocks, strong, emphasis, links).

What a reader never sees stays out (claims.hidden). A citation marker becomes a footnote
reference when there are Notes to number it, and is dropped when there are none.
"""
from __future__ import annotations

import re
from urllib.parse import quote

from typlore.cites import Citation, Citations
from typlore.claims import CITE_MARKER, Node, all_text, hidden

_ESCAPED = re.compile(r"([\\`*_\[\]<>])")
_TIDY = re.compile(r"(?P<code>`+[^`\n]*`+)|(?P<gap>\s+)(?=[.,;:!?)])|(?P<runs>\s{2,})")
_LISTS = {"ul", "ol"}
_FLOW = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "figcaption", "dt", "dd"}      # one paragraph each
_CONTAINERS = {"div", "section", "figure", "blockquote", "table", "thead", "tbody", "tr", "td", "th"}
_ITEM = re.compile(r"(?:-|\d+\.) ")
_PAGE_LINK = re.compile(r"(?:\./)?([\w-]+)\.html(?:#.*)?")


def escape(text: str) -> str:
    """Plain text as Markdown shows it as written: no emphasis, code, links or tags."""
    return _ESCAPED.sub(r"\\\1", text)


def code_span(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    fence = "`" * (max((len(r) for r in re.findall(r"`+", text)), default=0) + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def link(text: str, href: str) -> str:
    return f"[{text}](" + quote(href, safe="/:?#&=+%@~!*,;$-._").replace("(", "%28").replace(")", "%29") + ")"


def join_url(base: str, path: str) -> str:
    return base.rstrip("/") + "/" + path.lstrip("/")


def tidy(text: str) -> str:
    """Collapse whitespace outside code spans, and close the gap a dropped marker leaves before punctuation."""
    return _TIDY.sub(lambda m: m["code"] or ("" if m["gap"] else " "), text).strip()


class Notes:
    """The footnotes of one summary: numbered from 1 in order of first use, one per target."""

    def __init__(self, repo_url: str | None):
        self.repo_url, self._numbers, self.lines = repo_url, {}, []

    def ref(self, c: Citation) -> int:
        key = (c.url,) if c.kind == "url" else (c.commit, c.path, c.lines)
        if key not in self._numbers:
            self._numbers[key] = len(self._numbers) + 1
            self.lines.append(f"[^{len(self._numbers)}]: {self._text(c)}")
        return self._numbers[key]

    def _text(self, c: Citation) -> str:
        if c.kind == "url":
            return link(escape(c.title or c.url or ""), c.url or "")
        span = "whole file" if c.lines is None else (
            f"line {c.lines[0]}" if c.lines[0] == c.lines[1] else f"lines {c.lines[0]}–{c.lines[1]}")
        text = f"{code_span(c.path)} {span} at {code_span(c.commit[:7])}"
        if not self.repo_url:
            return text
        anchor = "" if c.lines is None else f"#L{c.lines[0]}-L{c.lines[1]}"
        return link(text, f"{join_url(self.repo_url, 'blob/' + c.commit)}/{quote(c.path, safe='/')}{anchor}")


class Converter:
    """Turns the nodes of page `page` into Markdown. `notes` None: no footnotes at all."""

    def __init__(self, slugs: set[str], site_url: str | None, cites: Citations, notes: Notes | None):
        self.slugs, self.site_url, self.cites, self.notes = slugs, site_url, cites, notes
        self.page = ""

    def blocks(self, nodes: list) -> list[str]:
        """Markdown blocks (paragraphs, lists, code blocks) for `nodes`; loose text becomes paragraphs."""
        out, run = [], []

        def flush() -> None:
            text = tidy(self.inline(run))
            if text:
                out.append(text)
            run.clear()

        for node in nodes:
            if not isinstance(node, Node):
                run.append(node)
            elif hidden(node):
                continue
            elif node.tag in _FLOW:
                flush()
                run.extend(node.children)
                flush()
            elif node.tag in _LISTS:
                flush()
                out.append(self._list(node))
            elif node.tag == "pre":
                flush()
                out.append(self._fenced(node))
            elif node.tag in _CONTAINERS:
                flush()
                out += self.blocks(node.children)
            else:
                run.append(node)
        flush()
        return [b for b in out if b]

    def _list(self, node: Node) -> str:
        items, number = [], int(next((c.attrs.get("value") for c in node.children
                                      if isinstance(c, Node) and c.tag == "li"), None) or 1)
        for li in (c for c in node.children if isinstance(c, Node) and c.tag == "li"):
            marker = f"{number}. " if node.tag == "ol" else "- "
            number += 1
            parts = self.blocks(li.children)
            body = ""
            for part in parts:
                body += ("" if not body else "\n" if _ITEM.match(part) else "\n\n") + part
            pad = " " * len(marker)
            items.append(marker + "\n".join((pad + line if line else line) for line in body.split("\n")).lstrip())
        return "\n".join(items)

    def _fenced(self, node: Node) -> str:
        text = "".join(self._raw(node)).strip("\n")
        code = next((c for c in node.children if isinstance(c, Node) and c.tag == "code"), None)
        lang = (code.attrs.get("data-lang") or "") if code is not None else ""
        fence = "`" * max(3, max((len(r) for r in re.findall(r"`+", text)), default=0) + 1)
        return f"{fence}{lang}\n{text}\n{fence}"

    def _raw(self, node: Node):
        for child in node.children:
            if isinstance(child, str):
                yield child
            elif not hidden(child) and not self._marker(child):
                yield from self._raw(child)

    @staticmethod
    def _marker(node: Node) -> bool:
        return node.tag == "sup" and CITE_MARKER in node.classes

    def inline(self, nodes: list) -> str:
        out: list[str] = []
        for node in nodes:
            if isinstance(node, str):
                out.append(escape(re.sub(r"\s+", " ", node)))
            elif hidden(node):
                continue
            elif self._marker(node):
                ref = self._footnote(node)
                if ref:
                    if out:
                        out[-1] = out[-1].rstrip()
                    out.append(ref)
            elif node.tag == "code":
                out.append(code_span(all_text(node)))
            elif node.tag in ("strong", "b"):
                out.append(self._wrap(node, "**"))
            elif node.tag in ("em", "i"):
                out.append(self._wrap(node, "*"))
            elif node.tag == "a":
                out.append(self._anchor(node))
            elif node.tag == "br":
                out.append(" ")
            else:
                out.append(self.inline(node.children))
        return "".join(out)

    def _wrap(self, node: Node, mark: str) -> str:
        inner = self.inline(node.children)
        text = inner.strip()
        if not text:
            return inner
        return inner[:len(inner) - len(inner.lstrip())] + mark + text + mark + inner[len(inner.rstrip()):]

    def _anchor(self, node: Node) -> str:
        text, href = self.inline(node.children).strip(), node.attrs.get("href") or ""
        if not text:
            return ""
        if re.match(r"https?://", href):
            return link(text, href)
        found = _PAGE_LINK.fullmatch(href)
        if found and found[1] in self.slugs and self.site_url:
            return link(text, join_url(self.site_url, f"{found[1]}.html"))
        return text

    def _footnote(self, marker: Node) -> str:
        if self.notes is None:
            return ""
        label = next((c.attrs.get("aria-label") or "" for c in _anchors(marker)), "")
        n = re.search(r"(\d+)\s*$", label)
        cite = next((c for c in self.cites.on(self.page) if n and c.n == int(n[1])), None)
        return f"[^{self.notes.ref(cite)}]" if cite else ""


def _anchors(node: Node):
    return (c for c in node.children if isinstance(c, Node) and c.tag == "a")
