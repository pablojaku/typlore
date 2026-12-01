// typlore timelines: what happened, in order.
//
//   #timeline(caption: [How the cache came to be], events: (
//     (at: [v1.0], title: [No cache], body: [Every call asks GitHub.#src("CHANGELOG.md", lines: (3, 5))]),
//     (at: [v1.4], title: [Disk cache], kind: "store", body: [...]),
//   ))
//
// A timeline is text, not a drawing: an ordered list with a line down its side, so screen
// readers, search and the claim review read it as it is, and a body cites like any sentence.
// `at` is what the reader sees on the line (a date, a version, a step), in the order given.
// `kind` colours the event's dot with a kind of the diagram kit (theme-css() colours it).

#import "typlore-diagram.typ" as _kit: kinds

#let event(e) = {
  assert(type(e) == dictionary and "at" in e and "title" in e,
    message: "typlore: a timeline event is (at: [...], title: [...], body: [...], kind: ...)")
  let e = (kind: none, body: none) + e
  assert(e.kind == none or e.kind in kinds,
    message: "typlore: timeline event kind " + repr(e.kind) + "; use one of " + kinds.keys().join(", "))
  e
}

// A timeline's scene (typlore-diagram.typ): its events, checked, in the order given.
#let timeline-scene(events) = {
  assert(events.len() >= 2, message: "typlore: timeline() needs two or more events")
  (events: events.map(event))
}

#let timeline(caption: none, events: ()) = {
  let dot(e) = html.elem("span", attrs: (class: "tl-timeline-dot" + if e.kind != none { " tl-k-" + e.kind } else { "" },
    "aria-hidden": "true"))
  // The parts are joined with no space between them: a space would be a grid cell too.
  // The claim review reads an event as: At v1.0, "No cache": Every call asks GitHub.
  html.elem("div", attrs: (class: "tl-timeline"), _kit.numbered-figure(html.elem("ol", timeline-scene(events).events.map(e => html.elem("li",
    attrs: (class: "tl-timeline-event"),
    html.elem("span", attrs: (class: "tl-timeline-at"), e.at)
    + html.elem("span", attrs: (class: "tl-timeline-mark"), dot(e))
    + html.elem("strong", e.title)
    + html.elem("div", attrs: (class: "tl-timeline-body"), if e.body == none { [] } else { e.body })
  )).join()), caption))
}
