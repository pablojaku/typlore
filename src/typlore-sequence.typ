// typlore sequence diagrams: who sends what to whom, in order.
//
//   #let s = sequence(
//     participants: (
//       agent: (label: [Agent], kind: "actor"),
//       ghr: (label: [ghr], kind: "component"),
//     ),
//     messages: (
//       ("agent", "ghr", [ghr call]),                         // from, to, label
//       (from: "ghr", to: "ghr", label: [waits its turn]),    // a step inside one participant
//       (from: "ghr", to: "agent", label: [results], reply: true,
//        body: [What comes back.#src("ghr.py", lines: (40, 52))]),
//     ),
//   )
//   #sequence-figure(s, caption: [One call, from the agent to GitHub and back])
//
// Participants are drawn left to right in the order given, each with its kind's colour, and
// the kit's legend. Messages run top to bottom, numbered on their arrows; a reply is dashed.
// A message's body, which can cite, is listed under the drawing with the same number, the
// way a walkthrough lists its steps. Each participant and message paints its own colour keys
// (typlore-keys.typ), so the diagram's own CSS recolours it for dark mode and the layout check
// knows what each shape is. A hidden text version tells screen readers the same sequence.

#import "@preview/fletcher:0.5.8" as fletcher
#import "typlore-diagram.typ" as _kit: kinds
#import "typlore-keys.typ": key-css, key-drawing, paper-paint

// Normalise a message: ("a", "b") or ("a", "b", [label]), or (from:, to:, label:, reply:, body:).
#let _message(m) = {
  let base = (label: none, reply: false, body: none)
  if type(m) == array {
    assert(m.len() in (2, 3), message: "typlore: a message is (from, to) or (from, to, label)")
    base + (from: m.at(0), to: m.at(1), label: m.at(2, default: none))
  } else { base + m }
}

// A sequence: participants by id, then messages between them. Checked when it is built.
// It keeps its participants as `nodes` too, so the kit's legend reads it like a flow.
#let sequence(participants: (:), messages: (), spacing: (30mm, 9mm)) = {
  assert(participants.len() >= 2, message: "typlore: a sequence needs two or more participants")
  let nodes = (:)
  for (id, p) in participants {
    assert(id.match(regex("^m\\d+$")) == none,
      message: "typlore: participant id " + id + " is reserved (m<n> names messages)")
    assert(type(p) == dictionary and "label" in p,
      message: "typlore: participant " + id + " needs a label: (label: [...], kind: \"actor\")")
    let p = (kind: "component", src: none) + p
    assert(p.kind in kinds, message: "typlore: participant " + id + " has kind " + repr(p.kind)
      + "; use one of " + kinds.keys().join(", "))
    nodes.insert(id, p)
  }
  assert(messages.len() > 0, message: "typlore: a sequence needs messages")
  let msgs = messages.map(_message)
  for (n, m) in msgs.enumerate() {
    for end in (m.from, m.to) {
      assert(end in nodes, message: "typlore: message " + str(n + 1) + " names " + repr(end)
        + ", which is not a participant (" + nodes.keys().join(", ") + ")")
    }
  }
  (nodes: nodes, messages: msgs, spacing: spacing, phases: ())
}

// A sequence's elements: participants by id, messages as "m<n>". Like a flow's nodes, a
// participant's first role is its fill; a message's label sits on a plate, the page's colour.
#let _elements(s) = {
  let out = s.nodes.pairs().map(((id, p)) => (id: id, kind: "participant", name: id, roles: (
    fill: kinds.at(p.kind).fill, stroke: kinds.at(p.kind).stroke, ink: _kit._ink, line: _kit._phase-line)))
  for (n, m) in s.messages.enumerate() {
    out.push((id: "m" + str(n + 1), kind: "message", name: str(n + 1), roles: (line: _kit._line,
      ink: _kit._ink, plate: _kit._surface, badge: _kit._badge, badge-ink: _kit._badge-ink)))
  }
  out
}

// Draw the sequence: participant boxes on top, a dashed lifeline under each, one row per
// message (a message to itself loops back and takes a row and a half). paint: from the colour
// keys on the site; none on paper, for plain palette colours.
#let render-sequence(s, paint: none) = {
  set text(font: ("Helvetica Neue", "Helvetica", "Arial", "Libertinus Serif"), size: 11pt, fill: _kit._ink.light)
  let paint = if paint == none { paper-paint(_elements(s)) } else { paint }
  let ids = s.nodes.keys()
  let rows = ()
  let y = 1
  for m in s.messages {
    rows.push(y)
    y += if m.from == m.to { 1.6 } else { 1 }
  }
  let items = ()
  for (i, id) in ids.enumerate() {
    let (p, k) = (s.nodes.at(id), kinds.at(s.nodes.at(id).kind))
    items.push(fletcher.node((i, 0), text(fill: paint(id, "ink"), p.label), name: label("tl-seq-" + id),
      fill: paint(id, "fill"), stroke: paint(id, "stroke") + 0.8pt, corner-radius: 5pt, inset: 7pt))
    items.push(fletcher.edge(label("tl-seq-" + id), (i, y), "-",
      stroke: (paint: paint(id, "line"), thickness: 0.8pt, dash: "dashed")))
  }
  for (n, m) in s.messages.enumerate() {
    let (a, b, r, id) = (ids.position(x => x == m.from), ids.position(x => x == m.to), rows.at(n), "m" + str(n + 1))
    let stroke = (paint: paint(id, "line"), thickness: 0.9pt, dash: if m.reply { "dashed" } else { none })
    let badge = _kit._badge-box(n + 1, paint(id, "badge"), paint(id, "badge-ink"))
    let tag = text(size: 0.85em, fill: paint(id, "ink"))[#badge#if m.label != none [ #m.label]]
    let plate = paint(id, "plate")
    if a == b {
      items.push(fletcher.edge((a, r), (a + 0.4, r), (a + 0.4, r + 0.55), (a, r + 0.55), "-}>", stroke: stroke,
        label: tag, label-side: left, label-anchor: "west", label-sep: 4pt, label-fill: plate))
    } else {
      items.push(fletcher.edge((a, r), (b, r), "-}>", stroke: stroke, label: tag,
        label-side: if b > a { left } else { right }, label-fill: plate))
    }
  }
  fletcher.diagram(spacing: s.spacing, ..items)
}

// One line per message, for the text version and the print version: "Agent to ghr: ghr call".
#let message-text(s, m) = {
  let (a, b) = (s.nodes.at(m.from).label, s.nodes.at(m.to).label)
  [#if m.from == m.to [#a, to itself] else [#a to #b]#if m.label != none [: #m.label]#if m.reply [ (reply)]]
}

#let _text-version(s) = _kit._sr("div")[
  #html.elem("p")[The sequence as text. Participants: #s.nodes.values().map(p => [#p.label (#kinds.at(p.kind).name)]).join([, ]). Messages, in order:]
  #html.elem("ol", s.messages.map(m => html.elem("li", message-text(s, m))).join())
]

// A sequence's scene (typlore-diagram.typ): its legend, and steps, the messages that have a
// body, each (n:, title:, body:), numbered like their arrows.
#let sequence-scene(s) = _kit.diagram-scene(s) + (steps: s.messages.enumerate()
  .filter(((n, m)) => m.body != none).map(((n, m)) => (n: n + 1, title: m.label, body: m.body)))

#let sequence-figure(s, caption: none, legend: true) = {
  let scene = sequence-scene(s)
  let keys = _kit._keys(_elements(s))
  _kit._ids.step()
  context {
    let id = "tl-dia-" + str(_kit._ids.get().first())
    html.elem("div", attrs: (class: "tl-diagram tl-sequence", id: id))[
      #html.elem("style", key-css("#" + id, keys).join("\n"))
      #_kit.numbered-figure([
        #key-drawing(keys, paint => render-sequence(s, paint: paint))
        #_text-version(s)
      ], caption)
      #if legend { _kit._legend(scene) }
      #if scene.steps.len() > 0 {
        html.elem("ol", attrs: (class: "tl-seq-steps"), scene.steps.map(m => html.elem("li", attrs: ("data-message": str(m.n)))[
          #if m.title != none { html.elem("strong", m.title) }
          #m.body
        ]).join())
      }
    ]
  }
}
