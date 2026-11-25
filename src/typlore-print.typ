// typlore print: the same wiki as one PDF, from the same pages as the site.
//
// The build compiles the wiki twice: once as the site (bundle export), once as a PDF with
// `--input typlore-target=pdf`. A PDF can't show HTML elements (Typst drops them with
// their content), so each part of typlore.typ and the diagram kit that writes HTML has a
// print twin here, and typlore.typ picks it when `paged` is true. The site's HTML never
// passes through this file.
//
// What changes on paper: a title page and contents replace the index page, each wiki page
// starts on a new sheet, a walkthrough is drawn once with its steps listed under it, each
// compare case is drawn with its own part lit, and a citation [n] links to the page's
// source list, or straight to the repo's web host when the wiki sets repo-url.

#import "typlore-diagram.typ" as _kit: render, kinds

#let paged = sys.inputs.at("typlore-target", default: "site") == "pdf"

// The site's light theme: colours come from typlore.css, so the two can't drift apart.
#let _css = read("typlore.css")
#let _var(name) = rgb(_css.match(regex("--tl-" + name + ":\s*(#[0-9a-fA-F]{6})")).captures.first())
#let colors = (
  fg: _var("fg"), muted: _var("muted"), line: _var("line"), accent: _var("accent"),
  answer: _var("answer"), note: _var("note"), warning: _var("warning"), planned: _var("planned"),
  L0: _var("l0"), L1: _var("l1"), L2: _var("l2"), L3: _var("l3"),
)
#let _sans = ("Helvetica Neue", "Helvetica", "Arial", "Libertinus Serif")  // as the diagram kit
#let _small(body) = text(size: 8.5pt, fill: colors.muted, body)

// A wiki page starts here: no running header on that sheet, its own title in the header after.
#let _header(name) = context {
  let starts = query(<typlore-page>).filter(m => m.location().page() == here().page())
  let before = query(selector(<typlore-page>).before(here()))
  if starts.len() == 0 and before.len() > 0 {
    _small[#name wiki #h(1fr) #before.last().value.title]
    v(-4pt)
    line(length: 100%, stroke: 0.4pt + colors.line)
  }
}

// Page, type and heading styles for the whole PDF (wiki() applies it to the entry file).
#let setup(name, body) = {
  set document(title: name + " wiki")
  set page(paper: "a4", margin: (x: 2.2cm, top: 2.5cm, bottom: 2.2cm), header: _header(name),
    footer: context if here().page() > 1 { align(center, _small(counter(page).display())) })
  set text(font: _sans, size: 10.5pt, fill: colors.fg)
  set par(leading: 0.68em, spacing: 1.15em)
  show heading.where(level: 1): set text(size: 21pt)
  show heading.where(level: 1): set block(below: 1em)
  show heading.where(level: 2): set text(size: 13pt, fill: colors.accent)
  show heading.where(level: 2): set block(above: 1.8em, below: 0.9em)
  show link: set text(fill: colors.accent)
  show raw: set text(size: 0.88em)
  show raw.where(block: true): block.with(width: 100%, fill: colors.answer.lighten(40%), inset: 8pt, radius: 4pt)
  show figure: set block(breakable: true)
  show figure.caption: it => _small(it)
  body
}

// The front of the PDF: the title, the intro, then every page by layer with its page number.
#let contents(title, intro, layers, pages) = {
  v(16%)
  text(size: 30pt, weight: "bold", title)
  if intro != none { block(width: 88%, above: 1.4em, text(size: 12.5pt, fill: colors.muted, intro)) }
  pagebreak()
  heading(level: 1, outlined: false)[Contents]
  for (key, info) in layers {
    let here = pages.filter(p => p.layer == key)
    if here.len() > 0 {
      block(above: 1.6em, below: 0.7em, text(weight: "bold", fill: colors.at(key))[#key · #info.name]
        + h(0.6em) + _small(info.reader))
      for p in here {
        block(spacing: 0.9em, breakable: false)[
          #link(label(p.slug), p.title) #box(width: 1fr, repeat(gap: 3pt)[.])
          #context counter(page).at(label(p.slug)).first() \
          #_small(p.summary)
        ]
      }
    }
  }
}

// The line above a page's title: its layer, who it is for, and the commit it was written from.
#let page-start(layer, info, commit) = {
  pagebreak(weak: true)
  block(below: 0.6em, text(size: 9pt, weight: "bold", fill: colors.at(layer))[#layer · #info.name]
    + h(0.6em) + _small[for #(lower(info.reader.first()) + info.reader.slice(1)) · from #raw(commit.slice(0, 7))])
}

#let answer(scope, body) = block(width: 100%, fill: colors.answer, inset: (x: 12pt, y: 10pt), radius: 5pt,
  stroke: (left: 3pt + colors.accent))[
  #body
  #if scope != none { block(above: 0.8em, _small[Scope: #scope]) }
]

#let panel(question, body) = [#heading(level: 2, question) #body]

#let callout(kind, title, body) = block(width: 100%, fill: colors.at(kind), inset: (x: 12pt, y: 9pt), radius: 5pt)[
  #text(weight: "bold", title) \
  #body
]

#let example(caption, input, output) = {
  let side(name, body) = block(width: 100%, stroke: 0.6pt + colors.line, inset: 9pt, radius: 5pt)[
    #text(size: 8pt, weight: "bold", fill: colors.muted, upper(name)) #body
  ]
  block(width: 100%, above: 1.3em, below: 1.3em)[
    #grid(columns: (1fr, 1fr), gutter: 10pt, side[What goes in][#input], side[What comes out][#output])
    #if caption != none { align(center, _small(caption)) }
  ]
}

// Citations: `dest` is the repo's web host (a URL) or the label of the page's source entry.
#let marker(n, dest) = super(typographic: false, size: 0.72em, link(dest)[\[#n\]])

#let sources(entries) = {
  heading(level: 2, outlined: false, bookmarked: false)[Sources]
  set text(size: 9pt)
  for e in entries [#block(spacing: 0.6em)[#box(width: 2.4em)[\[#e.n\]]#e.body] #label(e.id)]
}

// ---- diagrams ----

// Wider than the column: scaled down to fit, never cut off.
#let _fit(body) = layout(size => {
  let w = measure(body).width
  if w > size.width { scale(size.width / w * 100%, reflow: true, body) } else { body }
})

#let _legend(d) = {
  let used = kinds.keys().filter(k => d.nodes.values().any(n => n.kind == k))
  _small(used.map(k => box[#box(width: 0.9em, height: 0.9em, radius: 2pt, baseline: 15%,
    fill: kinds.at(k).fill.light, stroke: kinds.at(k).stroke.light + 0.6pt) #kinds.at(k).name]).join(h(1.2em)))
}

#let _drawing(drawn, d, legend) = [#align(center, _fit(drawn)) #if legend { align(center, _legend(d)) }]

// The code behind the boxes (node src:). On the site a click on a box opens it; on paper
// each box's citation is listed under the figure. Same order as the site, so same numbers.
#let _code(d, cite) = {
  let found = _kit._sourced(d, cite)
  if found.len() > 0 { _small[Code behind the boxes: #found.map(((id, n)) => cite(n.src, (), n.label)).join([, ])] }
}

// Colour keys with everything outside `lit` faded, for a case drawn with its part lit.
#let _faded(keys, lit) = {
  let on = lit.nodes + lit.edges + lit.phases
  keys.pairs().map(((id, roles)) => (id, roles.pairs().map(((role, c)) => (role, (base: c.base,
    paint: if id in on { c.base.light } else { color.mix((c.base.light, 25%), (white, 75%)) },
  ))).to-dict())).to-dict()
}

// A numbered line under a figure: a walkthrough's step, a sequence's message.
#let _step(n, title, body) = block(spacing: 0.75em, grid(columns: (1.8em, 1fr),
  _kit._badge-box(n, _kit._badge.light, _kit._badge-ink.light), [#if title != none [*#title* ]#body]))

#let diagram-figure(d, caption: none, legend: true, cite: none) = {
  _kit._figure(_drawing(render(d), d, legend), caption)
  _code(d, cite)
}

#let walkthrough(d, caption: none, steps: (), legend: true, layout: auto, cite: none) = {
  assert(steps.len() > 0, message: "typlore: walkthrough() needs steps")
  let focuses = steps.map(s => _kit._focus(d, s))
  _kit._figure(_drawing(render(d, badges: _kit._badges(focuses)), d, legend), caption)
  _code(d, cite)
  let current = none
  for (i, s) in steps.enumerate() {
    let phase = d.phases.position(p => focuses.at(i).nodes.first() in p.nodes)
    if phase != none and phase != current {
      block(above: 1em, below: 0.5em, text(size: 9pt, weight: "bold", fill: colors.muted, d.phases.at(phase).label))
    }
    current = phase
    _step(i + 1, s.at("title", default: none), s.at("body", default: []))
  }
}

#let compare(d, caption: none, cases: (), legend: true, layout: auto, cite: none) = {
  assert(cases.len() >= 2, message: "typlore: compare() needs two or more cases")
  for c in cases { assert("title" in c, message: "typlore: every compare() case needs a title") }
  let keys = _kit._keys(d)
  let side = layout == "side" or (layout == auto and not _kit._wide(d))
  let case(c) = block(width: 100%, breakable: false)[
    #text(weight: "bold", c.title)
    #align(center, _fit(render(d, keys: _faded(keys, _kit._lit(d, _kit._focus(d, c))))))
    #c.at("body", default: none)
  ]
  _kit._figure([
    #grid(columns: if side { (1fr, 1fr) } else { (1fr,) }, gutter: 14pt, align: left, ..cases.map(case))
    #if legend { align(center, _legend(d)) }
  ], caption)
  _code(d, cite)
}

// The sequence and timeline twins get their module from typlore.typ (`seq:`, `tl:`):
// importing it here too would make Typst evaluate the diagram kit once more per page.
#let sequence-figure(s, caption: none, legend: true, seq: none) = {
  _kit._figure(_drawing(seq.render-sequence(s), s, legend), caption)
  for (n, m) in seq.explained(s) { _step(n + 1, m.label, m.body) }
}

// A timeline on paper: the `at` column, then each event's dot, title and body.
#let timeline(caption: none, events: (), tl: none) = {
  assert(events.len() >= 2, message: "typlore: timeline() needs two or more events")
  let dot(e) = box(width: 0.7em, height: 0.7em, radius: 99pt, baseline: 5%,
    fill: if e.kind == none { colors.accent } else { kinds.at(e.kind).fill.light },
    stroke: if e.kind == none { none } else { kinds.at(e.kind).stroke.light + 0.6pt })
  _kit._figure(align(left, grid(columns: (auto, 1fr), column-gutter: 12pt, row-gutter: 10pt,
    ..events.map(tl.event).map(e => (align(right, text(size: 9pt, weight: "bold", fill: colors.muted, e.at)),
      [#dot(e) #text(weight: "bold", e.title) \ #e.body])).flatten())), caption)
}
