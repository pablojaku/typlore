// typlore: page template for layered project wikis.
//
// A wiki is one Typst bundle. Each page is one HTML document, written as an
// explainer: the answer first, then one panel per question, with citations
// pinned to a commit of the documented repository.
// Authoring guide: skill/references/page-authoring.md

#import "typlore-diagram.typ" as _kit: flow, kinds, theme-css
#import "typlore-print.typ" as _print
#import "typlore-sequence.typ" as _seq: sequence
#import "typlore-timeline.typ" as _tl

#let layers = (
  L0: (name: "What", reader: "Anyone"),
  L1: (name: "Concepts", reader: "An engineer new to the domain"),
  L2: (name: "Architecture", reader: "A contributor"),
  L3: (name: "Code", reader: "A maintainer"),
)

// source-base: where the build writes the cited files (see src/typlore/sources.py);
// none means no source pages, so citations fall back to the page's source list.
#let _config = state("typlore-config", (name: "Wiki", repo-url: none, source-base: none))
#let _page = state("typlore-page", none)
#let _cites = counter("typlore-cites")
#let _panels = counter("typlore-panels")

#let _sha-re = regex("^[0-9a-f]{40}$")
#let _slug-re = regex("^[a-z0-9][a-z0-9-]*$")

// A path inside the repo, written one way only: "src/a.py", or "docs/" for a folder. No
// leading "/", and no empty, "." or ".." parts ("./a.py" would be a second name for "a.py").
#let _repo-path(p) = type(p) == str and p != "" and (
  if p.ends-with("/") { p.slice(0, -1) } else { p }).split("/").all(s => s not in ("", ".", ".."))

#let _el(tag, class, body) = html.elem(tag, attrs: (class: class), body)

#let _short(sha) = sha.slice(0, 7)

#let _check-page-args(slug, layer, commit, summary) = {
  assert(type(slug) == str and slug.match(_slug-re) != none,
    message: "typlore: slug must be lowercase letters, digits and dashes, got: " + repr(slug))
  assert(layer in layers,
    message: "typlore: layer must be one of L0, L1, L2, L3, got: " + repr(layer))
  assert(type(commit) == str and commit.match(_sha-re) != none,
    message: "typlore: commit must be a full 40-character SHA, got: " + repr(commit))
  assert(type(summary) == str and summary.len() > 0,
    message: "typlore: page " + slug + " needs a one-line summary")
}

#let _layer-badge(layer) = _el("span", "tl-layer tl-" + lower(layer))[
  #layer · #layers.at(layer).name
]

// Show rule for the wiki entry file. Links to a page (`@slug`) render as the
// page title, and the stylesheet ships with the bundle: page-wide rules
// (typlore-base.css) plus the components (typlore.css), which other hosts such
// as shiroa load on their own. typlore.js adds the citation toggle, hover
// previews and diagram walkthroughs; scripts/build.sh writes the source pages.
#let wiki(name: "Wiki", repo-url: none, body) = {
  _config.update((name: name, repo-url: repo-url, source-base: "source/"))
  show ref: it => {
    let el = it.element
    if el != none and el.func() == heading { link(it.target, el.body) } else { it }
  }
  if _print.paged { _print.setup(name, body) } else {
    asset("typlore.css", read("typlore-base.css") + "\n" + read("typlore.css") + "\n" + theme-css())
    asset("typlore.js", read("typlore.js"))
    asset("typlore-search.js", read("typlore-search.js"))
    body
  }
}

#let _head() = {
  html.elem("meta", attrs: (name: "viewport", content: "width=device-width, initial-scale=1"))
  html.elem("link", attrs: (rel: "stylesheet", href: "typlore.css"))
  html.elem("script", attrs: (src: "typlore.js"))
  html.elem("script", attrs: (src: "typlore-search.js"))
}

// Every page of the wiki in reading order: layer by layer, then as included in wiki.typ.
// Call inside context.
#let _reading-order() = query(<typlore-page>).map(m => m.value).sorted(key: p => p.layer)

// The search box; typlore-search.js fills the results from the index that
// scripts/build.sh writes (search-index.js). Hidden without JavaScript.
#let _search-box() = html.elem("form", attrs: (class: "tl-search", role: "search", action: "index.html"))[
  #html.elem("input", attrs: (
    type: "search", class: "tl-search-input", placeholder: "Search", autocomplete: "off",
    "aria-label": "Search this wiki",
  ))
  #html.elem("div", attrs: (class: "tl-search-results"))
]

// The PDF the build writes beside the site (scripts pass --input typlore-pdf=NAME.pdf), or none.
#let _pdf = sys.inputs.at("typlore-pdf", default: none)

// The sidebar: every page, grouped by layer, with the open page marked. Plain links, so it
// works without JavaScript. On a narrow screen the Pages button in the header opens it.
#let _sidebar(current) = context {
  let pages = _reading-order()
  let item(href, here, body) = html.elem("a", attrs: (href: href) + if here {
    (class: "tl-nav-current", "aria-current": "page")
  } else { (:) }, body)
  html.elem("nav", attrs: (class: "tl-sidebar", "aria-label": "Wiki pages"))[
    #_el("p", "tl-nav-home", item("index.html", current == none)[Overview])
    #for (key, info) in layers {
      let here = pages.filter(p => p.layer == key)
      if here.len() > 0 {
        _el("p", "tl-nav-layer")[#key · #info.name]
        html.elem("ul", here.map(p => html.elem("li", item(p.slug + ".html", p.slug == current, p.title))).join())
      }
    }
    #if _pdf != none { _el("p", "tl-nav-pdf", html.elem("a", attrs: (href: _pdf, download: ""))[The whole wiki as a PDF]) }
  ]
}

// Links to the page before and the page after this one, in reading order.
#let _pager(slug) = context {
  let pages = _reading-order()
  let i = pages.position(p => p.slug == slug)
  if i == none { return }
  let step(p, class, rel, word) = html.elem("a", attrs: (href: p.slug + ".html", class: class, rel: rel))[
    #_el("span", "tl-pager-word")[#word] #p.title
  ]
  if pages.len() > 1 {
    html.elem("nav", attrs: (class: "tl-pager", "aria-label": "Previous and next page"))[
      #if i > 0 { step(pages.at(i - 1), "tl-pager-prev", "prev", "Previous") }
      #if i + 1 < pages.len() { step(pages.at(i + 1), "tl-pager-next", "next", "Next") }
    ]
  }
}

// The page frame of a bundle build: header, sidebar, then the page itself.
#let _frame(current, header, body) = {
  header
  _el("div", "tl-layout")[
    #_sidebar(current)
    #html.elem("main", attrs: (class: "tl-main"), body)
  ]
}

// A sliding switch that shows or hides every citation marker and source list;
// typlore.js handles the click and remembers the choice. On: green track, knob right.
// Off: dark track, knob left. The state is a class on <html>, so CSS draws it.
#let cite-toggle() = html.elem("button", attrs: (
  class: "tl-cite-toggle", type: "button", role: "switch", "aria-checked": "true",
  title: "Show or hide citations",
))[
  #html.elem("span", attrs: (class: "tl-switch-label"))[Citations]
  #html.elem("span", attrs: (class: "tl-switch-track", "aria-hidden": "true"),
    html.elem("span", attrs: (class: "tl-switch-knob")))
]

#let _site-header(extra) = context {
  let cfg = _config.get()
  _el("header", "tl-site")[
    #html.elem("input", attrs: (type: "checkbox", id: "tl-nav-toggle", class: "tl-nav-toggle", "aria-label": "Show the page list"))
    #html.elem("label", attrs: ("for": "tl-nav-toggle", class: "tl-nav-button"))[Pages]
    #link("index.html")[#cfg.name wiki] #_search-box() #extra
  ]
}

#let _cite-id(slug, n) = slug + "--src-" + str(n)

#let _range-text(lines) = if lines == none { "whole file" } else if lines.at(0) == lines.at(1) {
  "line " + str(lines.at(0))
} else {
  "lines " + str(lines.at(0)) + "–" + str(lines.at(1))
}

// A repo path as it goes into a URL: every character outside A-Z a-z 0-9 - . _ ~ /
// is percent-encoded (UTF-8), so "C#/a b.cs" links to "C%23/a%20b.cs" and a "#", "?" or
// "%" in a file name can't cut the link short.
#let _url-safe = regex("^[A-Za-z0-9._~/-]$")
#let _url-path(path) = path.codepoints().map(c => if c.match(_url-safe) != none { c } else {
  array(bytes(c)).map(b => "%" + upper((if b < 16 { "0" } else { "" }) + str(b, base: 16))).join()
}).join()

// A cited file's place under source/<commit>/. A path part that starts with a dot gets a
// `_` in front (`.github` becomes `_.github`): static hosts such as GitHub Pages drop
// dot-files and dot-folders. src/typlore/sources.py writes the files with the same rule.
#let _source-path(path) = path.split("/").map(s => if s.starts-with(".") { "_" + s } else { s }).join("/")

// Where a citation leads (call inside context). `href`: the source on the repo's
// web host if repo-url is set, else the build's own source page, else none.
// `preview`: the script copy of the file that hover previews load, if the build has one.
#let _cite-target(c) = {
  if c.kind == "url" { return (href: c.url, preview: none) }
  let cfg = _config.get()
  let anchor = if c.lines == none { "" } else { "#L" + str(c.lines.at(0)) + "-L" + str(c.lines.at(1)) }
  let base = cfg.at("source-base", default: none)
  let own = if base == none { none } else { base + c.commit + "/" + _url-path(_source-path(c.path)) }
  let href = if cfg.repo-url != none {
    cfg.repo-url + "/blob/" + c.commit + "/" + _url-path(c.path) + anchor
  } else if own != none { own + ".html" + anchor } else { none }
  (href: href, preview: if own == none { none } else { own + ".js" })
}

// Citation marker [n]. Hovering shows the cited lines (typlore.js); a click
// opens the source in a new tab. Without a source to open, it jumps to entry n of
// the page's source list. Plain HTML anchors, so they also work in shiroa.
#let _cite-attrs(slug, n, c) = {
  let t = _cite-target(c)
  let attrs = if t.href == none { (href: "#" + _cite-id(slug, n)) } else {
    (href: t.href, target: "_blank", rel: "noopener")
  }
  attrs.insert("aria-label", "Source " + str(n))
  attrs.insert("data-tl-label", if c.kind == "url" { c.title + " · " + c.url } else {
    c.path + " · " + _range-text(c.lines) + " · " + _short(c.commit)
  })
  if t.preview != none {
    attrs.insert("data-tl-preview", t.preview)
    if c.lines != none { attrs.insert("data-tl-lines", str(c.lines.at(0)) + "-" + str(c.lines.at(1))) }
  }
  attrs
}
#let _cite-marker(slug, n, c) = if _print.paged {
  let href = _cite-target(c).href
  _print.marker(n, if href != none and href.starts-with("http") { href } else { label(_cite-id(slug, n)) })
} else { _el("sup", "tl-cite", html.elem("a", attrs: _cite-attrs(slug, n, c))[\[#n\]]) }

// Format one citation for the page's source list (call inside context).
#let _format-source(c) = {
  let a(href, body) = if not _print.paged { html.elem("a", attrs: (href: href, target: "_blank", rel: "noopener"), body) }
    else if href.starts-with("http") { link(href, body) } else { body }
  if c.kind == "url" {
    [#a(c.url)[#c.title] (external, not checked)]
  } else {
    let label-text = [#raw(c.path) #_range-text(c.lines) at #raw(_short(c.commit))]
    let t = _cite-target(c)
    if t.href == none { label-text } else { a(t.href, label-text) }
  }
}

#let _sources-section(slug) = context {
  let cites = query(<typlore-cite>).filter(m => m.value.page == slug)
  if cites.len() > 0 and _print.paged {
    _print.sources(cites.map(m => (n: m.value.n, id: _cite-id(slug, m.value.n), body: _format-source(m.value))))
  } else if cites.len() > 0 {
    html.elem("section", attrs: (class: "tl-sources", id: slug + "--sources"))[
      #heading(level: 2)[Sources]
      #html.elem("ol", for m in cites {
        html.elem("li", attrs: (id: _cite-id(slug, m.value.n)), _format-source(m.value))
      })
    ]
  }
}

#let _layer-nav(up, down) = {
  if up == none and down.len() == 0 { return }
  let body = [
    #if up != none [Step back: #ref(up) \ ]
    #if down.len() > 0 [Go deeper: #down.map(ref).join([ · ])]
  ]
  if _print.paged { block(above: 1.6em, text(size: 9.5pt, body)) } else { _el("nav", "tl-layer-nav", body) }
}

// One wiki page in the PDF (`meta` as in wiki-page): it starts on a new sheet. Hosts
// with their own wiki-page (the shiroa adapter) call this too, with their own layer links.
#let _print-page(meta, nav, body) = {
  _print.page-start(meta.layer, layers.at(meta.layer), meta.commit)
  _page.update((slug: meta.slug, commit: meta.commit))
  _cites.update(0)
  _panels.update(0)
  counter(figure.where(kind: "typlore-diagram")).update(0)
  [#metadata(meta) <typlore-page>]
  [#heading(level: 1, meta.title) #label(meta.slug)]
  body
  nav
  _sources-section(meta.slug)
  _page.update(none)
}

// One wiki page: an HTML document with metadata the checker reads.
// - slug: file name and link label (`@slug` links here from any page)
// - layer: "L0" to "L3" (see `layers`)
// - commit: full SHA of the documented repo that the page was written from
// - sources: extra repo paths the page depends on but does not cite
// - up: the page one layer shallower; down: pages one layer deeper
#let wiki-page(
  slug: none, title: none, layer: none, commit: none, summary: none,
  sources: (), up: none, down: (), body,
) = {
  _check-page-args(slug, layer, commit, summary)
  assert(type(sources) == array and sources.all(_repo-path),
    message: "typlore: sources must be an array of repo-relative paths (no leading /, no . or .. parts); "
      + "one path needs a trailing comma, (\"a.md\",). Got: " + repr(sources))
  let meta = (
    kind: "page", slug: slug, title: title, layer: layer, commit: commit,
    summary: summary, sources: sources,
    up: if up == none { none } else { str(up) },
    down: down.map(str),
  )
  if _print.paged { _print-page(meta, _layer-nav(up, down), body) } else { document(slug + ".html", title: title)[
    #_head()
    #_page.update((slug: slug, commit: commit))
    #_cites.update(0)
    #_panels.update(0)
    #counter(figure.where(kind: "typlore-diagram")).update(0)
    #metadata(meta) <typlore-page>
    #_frame(slug, _site-header[#_layer-badge(layer) #_el("span", "tl-commit")[from #raw(_short(commit))] #cite-toggle()])[
      #heading(level: 1, title) #label(slug)
      #body
      #_layer-nav(up, down)
      #_pager(slug)
      #_sources-section(slug)
    ]
    #_page.update(none)
  ] }
}

// The direct answer, read first. Put up to four reasons as a list inside.
#let answer(scope: none, body) = if _print.paged { _print.answer(scope, body) } else { _el("section", "tl-answer")[
  #body
  #if scope != none { _el("p", "tl-scope")[Scope: #scope] }
] }

// One question and the material that answers it. Inside a page it gets an id
// (<slug>--q<n>), so search results and links can point at the panel.
#let panel(question, body) = if _print.paged { _print.panel(question, body) } else {
  _panels.step()
  context {
    let pg = _page.get()
    let id = if pg == none { (:) } else { (id: pg.slug + "--q" + str(_panels.get().first())) }
    html.elem("section", attrs: (class: "tl-panel") + id)[
      #heading(level: 2, question)
      #body
    ]
  }
}

// Callout kinds: "note", "warning", "planned" (designed, not built yet).
#let callout(kind: "note", title: none, body) = {
  assert(kind in ("note", "warning", "planned"),
    message: "typlore: callout kind must be note, warning or planned")
  let heading-text = if title != none { title } else {
    (note: "Note", warning: "Warning", planned: "Planned, not built yet").at(kind)
  }
  if _print.paged { return _print.callout(kind, heading-text, body) }
  _el("aside", "tl-callout tl-" + kind)[
    #_el("p", "tl-callout-title")[#heading-text]
    #body
  ]
}

// Record a citation of repo lines and draw it with `draw(slug, n, meta)`.
#let _repo-cite(path, lines, commit, draw) = {
  assert(_repo-path(path),
    message: "typlore: src path must be repo-relative (like \"src/a.py\": no leading /, no . or .. parts), got: "
      + repr(path))
  if type(lines) == int { lines = (lines, lines) }
  assert(lines == none or (type(lines) == array and lines.len() == 2
    and lines.at(0) >= 1 and lines.at(1) >= lines.at(0)),
    message: "typlore: lines must be (start, end) with 1 <= start <= end")
  assert(commit == none or (type(commit) == str and commit.match(_sha-re) != none),
    message: "typlore: src commit must be a full 40-character SHA (a branch or tag moves), got: " + repr(commit))
  _cites.step()
  context {
    let pg = _page.get()
    assert(pg != none, message: "typlore: src() must be used inside wiki-page")
    let pinned = if commit == none { pg.commit } else { commit }
    let n = _cites.get().first()
    let meta = (kind: "repo", page: pg.slug, n: n, path: path, lines: lines, commit: pinned)
    [#metadata(meta) <typlore-cite>]
    draw(pg.slug, n, meta)
  }
}

// Cite lines of a file in the documented repo, at the page's commit unless
// `commit` is given. Renders a numbered marker that links to the source list.
#let src(path, lines: none, commit: none) = _repo-cite(path, lines, commit, _cite-marker)

// The code behind a diagram node (a node's src:). A citation like any other: numbered,
// in the source list, verified by the checker. It draws no marker; it is a hidden link
// that typlore.js opens when the reader clicks the node, found by the node's colour keys.
// Its text is the node's label, which the claim review reads as what the code must implement.
#let _node-cite(spec, keys, label) = {
  let s = if type(spec) == str { (path: spec) } else if type(spec) == array {
    (path: spec.at(0), lines: spec.at(1, default: none))
  } else { spec }
  assert(type(s) == dictionary and "path" in s,
    message: "typlore: a node src is \"path\", (\"path\", lines) or (path:, lines:, commit:)")
  _repo-cite(s.path, s.at("lines", default: none), s.at("commit", default: none), (slug, n, meta) => {
    if _print.paged { return [#label#_cite-marker(slug, n, meta)] }
    html.elem("a", attrs: _cite-attrs(slug, n, meta) + (class: "tl-node-src", "data-tl-keys": keys.join(" ")), label)
  })
}

// Diagrams (typlore-diagram.typ), wired to this page's citations.
#let _diagrams = if _print.paged { _print } else { _kit }
#let diagram-figure = _diagrams.diagram-figure.with(cite: _node-cite)
#let walkthrough = _diagrams.walkthrough.with(cite: _node-cite)
#let compare = _diagrams.compare.with(cite: _node-cite)
// Messages between parts, in order (typlore-sequence.typ); events in order (typlore-timeline.typ).
#let sequence-figure = if _print.paged { _print.sequence-figure.with(seq: _seq) } else { _seq.sequence-figure }
#let timeline = if _print.paged { _print.timeline.with(tl: _tl) } else { _tl.timeline }

// Cite an external page. The checker counts these but cannot verify them.
#let src-url(url, title) = {
  _cites.step()
  context {
    let pg = _page.get()
    assert(pg != none, message: "typlore: src-url() must be used inside wiki-page")
    let n = _cites.get().first()
    let meta = (kind: "url", page: pg.slug, n: n, url: url, title: title)
    [#metadata(meta) <typlore-cite>]
    _cite-marker(pg.slug, n, meta)
  }
}

// The project in use: what goes in beside what comes out. Each side shows committed
// text, cited like any claim. The checker warns when no L0 page has an example: a wiki
// presents its project, and the code is only one part of it.
#let example(caption: none, input, output) = context {
  let pg = _page.get()
  assert(pg != none, message: "typlore: example() must be used inside wiki-page")
  [#metadata((kind: "example", page: pg.slug)) <typlore-example>]
  if _print.paged { _print.example(caption, input, output) } else { html.elem("figure", attrs: (class: "tl-example"))[
    #_el("div", "tl-example-sides")[
      #_el("div", "tl-example-side")[#_el("p", "tl-example-label")[What goes in] #input]
      #_el("div", "tl-example-side")[#_el("p", "tl-example-label")[What comes out] #output]
    ]
    #if caption != none { html.elem("figcaption", caption) }
  ] }
}

// A static concept diagram (for example a fletcher diagram) with a caption.
// Figures number from 1 on each page.
#let concept-figure(caption: none, body) = figure(
  html.frame(body), caption: caption, kind: "typlore-diagram", supplement: [Figure],
)

// The wiki's front page: every page, grouped by layer, with its summary.
#let index-page(title: "Wiki", intro: none) = if _print.paged {
  context _print.contents(title, intro, layers, _reading-order())
} else { document("index.html", title: title)[
  #_head()
  #_frame(none, _site-header[])[
    #heading(level: 1, title)
    #if intro != none { _el("p", "tl-intro", intro) }
    #context {
      let pages = _reading-order()
      for (key, info) in layers {
        let here = pages.filter(p => p.layer == key)
        if here.len() > 0 {
          _el("section", "tl-index-layer")[
            #heading(level: 2)[#_layer-badge(key) #info.reader]
            #list(..here.map(p => [#link(label(p.slug), p.title) — #p.summary]))
          ]
        }
      }
    }
  ]
] }
