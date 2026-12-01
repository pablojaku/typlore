"""Write the search index of a built wiki: what typlore-search.js looks through.

One entry per page section: the answer box (the top of the page), each panel and each
callout outside a panel. The index is SITE/search-index.js, a script that sets
`window.typloreSearchIndex`, not a JSON file: a page opened from disk may load a script
but may not fetch a file.
"""
from __future__ import annotations

import json
from pathlib import Path

from typlore.built_page import CALLOUT, CALLOUT_TITLE, HEADINGS, PANEL, SITE, SOURCES, Node, all_text, parse, walk

INDEX = "search-index.js"
_OWN_SECTION = {PANEL, CALLOUT}


def _is_section(node: Node) -> bool:
    return bool(node.classes & _OWN_SECTION)


def _heading(node: Node) -> str:
    """A panel's question, or a callout's title."""
    for child in walk(node):
        if child.tag in HEADINGS or CALLOUT_TITLE in child.classes:
            return all_text(child)
    return ""


def page_sections(html_text: str) -> list[dict]:
    """A page's searchable sections, in reading order: {"id", "heading", "text"}.

    The first has no id and no heading: it is the top of the page (the answer and
    anything else outside a panel)."""
    root = parse(html_text)
    main = next((n for n in walk(root) if n.tag == "main"), root)
    outer = [n for n in walk(main) if _is_section(n)]
    top = [n for n in outer if not any(_is_section(a) for a in _ancestors(n, main))]
    lead = all_text(main, skip=lambda n: _is_section(n) or n.tag in ("nav", "h2")
                    or bool(n.classes & {SOURCES, SITE}))
    sections = [{"id": "", "heading": "", "text": lead}]
    for node in top:
        heading = _heading(node)
        text = all_text(node)
        if heading and text.startswith(heading):
            text = text[len(heading):].strip()
        sections.append({"id": node.attrs.get("id") or "", "heading": heading, "text": text})
    return [s for s in sections if s["text"] or s["heading"] or not s["id"]]


def _ancestors(node: Node, stop: Node):
    cur = node.parent
    while cur is not None and cur is not stop:
        yield cur
        cur = cur.parent


def build_index(pages: list[dict], html: dict[str, str]) -> dict:
    """The index for `pages` (page metadata, in reading order) and their built HTML."""
    order = sorted(pages, key=lambda p: p["layer"])
    return {"pages": [
        {"slug": p["slug"], "title": p["title"], "layer": p["layer"], "summary": p.get("summary") or "",
         "sections": page_sections(html[p["slug"]])}
        for p in order if p["slug"] in html
    ]}


def write_search(site: Path, pages: list[dict]) -> int:
    """Write SITE/search-index.js from the built pages. Returns the number of sections."""
    site = Path(site)
    html = {p["slug"]: (site / f"{p['slug']}.html").read_text(encoding="utf-8")
            for p in pages if (site / f"{p['slug']}.html").is_file()}
    index = build_index(pages, html)
    for page in index["pages"]:   # the summary is searchable as part of the page's top
        page["sections"][0]["text"] = (page["summary"] + " " + page["sections"][0]["text"]).strip()
    body = json.dumps(index, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    (site / INDEX).write_text(f"window.typloreSearchIndex = {body};\n", encoding="utf-8")
    return sum(len(p["sections"]) for p in index["pages"])
