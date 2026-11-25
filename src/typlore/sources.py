"""Write the cited files into a built wiki site, so citations work without a code host.

For every (commit, path) a page cites, writes under SITE/source/<commit>/<path>:
  <path>.html  a source page: the whole file with line numbers; `#L10-L12` highlights
               and scrolls to those lines (what a citation click opens in a new tab)
  <path>.js    typloreSource({"path", "commit", "lines"}): what a citation's hover preview
               loads. A script, not JSON: a page opened from disk (file://) may load a
               script but may not fetch a file

Read-only for the documented repo: files come from `git cat-file` at the pinned commit,
never from the working tree, so the page shows exactly what was cited.
"""
from __future__ import annotations

import html
import json
import unicodedata
from pathlib import Path

BASE = "source"

_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{path} at {short}</title>
<script>
(function () {{
  // Match the wiki: shiroa's saved theme if there is one, else the OS setting.
  var t = null;
  try {{ t = localStorage.getItem("shiroa-theme"); }} catch (e) {{}}
  var dark = t ? /^(coal|navy|ayu)$/.test(t) : matchMedia("(prefers-color-scheme: dark)").matches;
  if (dark) document.documentElement.classList.add("dark");
}})();
</script>
<style>
:root {{ --bg: #fbfaf7; --fg: #1d1d1b; --muted: #6b6a65; --line: #e4e1da; --hl: #fff3c4; --hlbar: #d9a400; }}
:root.dark {{ --bg: #161615; --fg: #e6e4de; --muted: #9a988f; --line: #34332f; --hl: #3a3217; --hlbar: #d9a400; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--bg); color: var(--fg);
       font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }}
header {{ position: sticky; top: 0; padding: 12px 16px; background: var(--bg);
         border-bottom: 1px solid var(--line); }}
header h1 {{ margin: 0; font-size: 1.1rem; overflow-wrap: anywhere; }}
header p {{ margin: 4px 0 0; color: var(--muted); font-size: 0.9rem; }}
main {{ overflow-x: auto; padding: 8px 0 48px; }}
table {{ border-collapse: collapse; font: 13px/1.55 ui-monospace, SFMono-Regular, Menlo, monospace; }}
td {{ padding: 0 16px 0 0; vertical-align: top; white-space: pre; }}
td.n {{ padding: 0 12px 0 16px; text-align: right; color: var(--muted); user-select: none;
       border-left: 3px solid transparent; }}
td.n a {{ color: inherit; text-decoration: none; }}
tr {{ scroll-margin-top: 30vh; }}
tr.hl {{ background: var(--hl); }}
tr.hl td.n {{ border-left-color: var(--hlbar); color: var(--fg); }}
</style>
</head>
<body>
<header>
  <h1>{path}</h1>
  <p>At commit <code>{short}</code> (<code>{commit}</code>), the version the wiki cites. <span id="range"></span></p>
</header>
<main><table>
{rows}
</table></main>
<script>
(function () {{
  function mark() {{
    var m = /^#L(\\d+)(?:-L(\\d+))?$/.exec(location.hash);
    document.querySelectorAll("tr.hl").forEach(function (r) {{ r.classList.remove("hl"); }});
    if (!m) return;
    var a = +m[1], b = +(m[2] || m[1]);
    for (var n = a; n <= b; n++) {{
      var row = document.getElementById("L" + n);
      if (row) row.classList.add("hl");
    }}
    document.getElementById("range").textContent =
      a === b ? "Cited: line " + a + "." : "Cited: lines " + a + "–" + b + ".";
    var first = document.getElementById("L" + a);
    if (first) first.scrollIntoView({{ block: "start" }});
  }}
  window.addEventListener("hashchange", mark);
  mark();
}})();
</script>
</body>
</html>
"""


def site_path(path: str) -> str:
    """Where a cited file sits under source/<commit>/. A path part that starts with a dot
    gets a `_` in front: static hosts such as GitHub Pages drop dot-files and dot-folders
    (and always `.github`). src/typlore.typ builds citation links with the same rule."""
    return "/".join("_" + part if part.startswith(".") else part for part in path.split("/"))


def _rows(lines: list[str]) -> str:
    return "\n".join(
        f'<tr id="L{n}"><td class="n"><a href="#L{n}">{n}</a></td><td>{html.escape(text) or " "}</td></tr>'
        for n, text in enumerate(lines, 1)
    )


def render_page(path: str, commit: str, lines: list[str]) -> str:
    commit = html.escape(commit)
    return _PAGE.format(path=html.escape(path), short=commit[:7], commit=commit, rows=_rows(lines))


NAME_MAX = 255  # bytes in one file or folder name, on common file systems


def _fold(name: str) -> str:
    """A name as macOS and Windows compare it: letter case and Unicode form don't count."""
    return unicodedata.normalize("NFC", name).casefold()


def name_clashes(files: list[tuple[str, str]]) -> list[tuple[str, str, str]]:
    """(commit, path, problem) for each cited file that can't have its own source page and
    preview in the site: a name in it is too long, or, on a disk that ignores letter case
    (macOS, Windows), it lands on another cited file's page or needs a folder where another
    one's page is. Unchecked, one file's page would silently show another file's text."""
    seen: dict[str, tuple[str, bool, str]] = {}  # folded name -> (name, is a folder, cited path)
    problems = []
    for commit, path in files:
        parts = site_path(path).split("/")
        long = next((p for p in [*parts[:-1], parts[-1] + ".html"] if len(p.encode()) > NAME_MAX), None)
        if long:
            problems.append((commit, path, f"{path}: a name in it, {long[:24]}..., is longer than {NAME_MAX} bytes"))
            continue
        names = [("/".join(parts[:i]), True) for i in range(1, len(parts))]
        names += [("/".join(parts) + ext, False) for ext in (".html", ".js")]
        for name, folder in names:
            other, other_folder, other_path = seen.setdefault(_fold(f"{commit}/{name}"), (name, folder, path))
            if other_path == path or (other == name and folder and other_folder):
                continue  # its own name, or a folder two cited files share
            if folder != other_folder:
                problem = f"{other_path} and {path} can't both be in the site: it would need {name} as a file and a folder"
            elif other == name:  # site_path gave both the same name: .github and _.github
                problem = f"{other_path} and {path} would both be written to {name} in the site"
            else:
                problem = (f"{other_path} and {path} differ only in letter case or Unicode form; on macOS and "
                           "Windows their source pages would be one file, showing one file's text for both")
            problems.append((commit, path, problem))
            break
    return problems


def write_sources(site: Path, cites, git) -> int:
    """Write a source page and a preview file per cited file into SITE/source/. Returns the file count.

    `git` is a typlore.git.Git (or anything with its `lines(commit, path)`).
    """
    root = (Path(site) / BASE).resolve()
    written = 0
    for commit, path in cites.files():  # typlore.cites.Citations: checkable repo citations
        target = (root / commit / site_path(path)).resolve()
        if ".." in path.split("/") or root not in target.parents:
            raise ValueError(f"citation path escapes the site: {path!r}")
        lines = git.lines(commit, path)
        if lines is None:
            continue  # the checker reports missing files; nothing to show here
        target.parent.mkdir(parents=True, exist_ok=True)
        Path(f"{target}.html").write_text(render_page(path, commit, lines), encoding="utf-8")
        data = json.dumps({"path": path, "commit": commit, "lines": lines}, ensure_ascii=False)
        script = "typloreSource(" + data.replace("</", "<\\/") + ");\n"  # "</" can't end a script early
        Path(f"{target}.js").write_text(script, encoding="utf-8")
        written += 1
    return written
