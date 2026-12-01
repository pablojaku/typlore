// typlore colour keys, for flows and sequences. Every element of a drawing on the site paints
// its own copy of its palette colours, nudged in one channel. Typst writes each colour onto
// every shape and glyph it paints, so CSS can find "everything node 3 painted" by colour, dim the
// rest, and paint each key in its palette colour (light or dark theme), and the layout check
// (layout.py) knows what each shape is from the map in data-tl-key-map.
//
// A figure hands over its elements and a function that draws them, and asks for the drawing and
// its CSS by element id. Only this file knows how keys are stored and how CSS finds them.
//   elements: ((id:, kind:, name:, roles:), ...). kind and name are what the layout check calls
//     the element. roles maps each role it paints in to the palette colour that role stands for
//     ((light:, dark:)); the role "plate" is the plate under a label.
//   draw: paint => content, where paint(id, role) is the colour to draw that role with.
//   lit: what a step or case lights, (ids:, wide:): the elements shown in full, and of their
//     outlines the ones drawn wider on the site, as (id, role) pairs, if any.

#let _byte(x) = int(calc.round(x / 100% * 255))
// Element t's copy of `base`: blue moved by t + 1, up if it fits, else down, else wrapped round.
// For t below 255 each element's copy differs from every other's and from the base.
#let _key(base, t) = {
  let (r, g, b) = base.components(alpha: false).map(_byte)
  let k = t + 1
  rgb(r, g, if b + k <= 255 { b + k } else if b >= k { b - k } else { b + k - 256 })
}

// A drawing's colour keys, for the functions below. palette: every colour a drawing may show,
// which no key may equal; plate: the palette colour of the plates.
#let colour-keys(elements, palette, plate) = {
  assert(elements.len() <= 255, message: "typlore: a drawing has " + str(elements.len())
    + " parts (nodes, edges and phases, or participants and messages); at most 255 fit; split it")
  let table = (:)   // id -> role -> (paint, base)
  for (t, el) in elements.enumerate() {
    table.insert(el.id, el.roles.pairs().map(((role, c)) => (role, (paint: _key(c.light, t), base: c))).to-dict())
  }
  // Keys must not collide with each other or with a palette colour (CSS matches by value). They
  // can't while every palette colour has its own red and green: only blue moves.
  let all = table.values().map(r => r.values().map(c => c.paint.to-hex())).flatten()
  let used = palette.map(c => c.light.to-hex())
  assert(all.dedup().len() == all.len() and all.all(h => h not in used),
    message: "typlore: diagram colour keys collide; reorder or split the diagram")
  (elements: elements, table: table, plate: plate)
}

// The layout check's map of a drawing: each element's kind and name, and for each colour, the
// element that paints it and in which role: the drawing's data-tl-key-map attribute, as JSON.
#let _map(keys) = {
  let colours = (:)
  for (i, el) in keys.elements.enumerate() {
    for (role, c) in keys.table.at(el.id) { colours.insert(c.paint.to-hex(), (i, role)) }
  }
  ("data-tl-key-map": str(json.encode((elements: keys.elements.map(el => (el.kind, el.name)), keys: colours), pretty: false)))
}

// The drawing on the site: `draw` paints it with the keys, and it carries their map. Screen
// readers skip it (its labels are glyph outlines); the figure adds a text version.
#let key-drawing(keys, draw) = html.elem("div",
  attrs: (class: "tl-drawing", "aria-hidden": "true") + _map(keys),
  html.frame(draw((id, role) => keys.table.at(id).at(role).paint)))

// The paint for paper, where nothing is keyed: each role's palette colour, with every element
// that `lit` leaves out faded.
#let paper-paint(elements, lit: none) = {
  let roles = elements.map(el => (el.id, el.roles)).to-dict()
  (id, role) => {
    let c = roles.at(id).at(role).light
    if lit == none or id in lit.ids { c } else { color.mix((c, 25%), (white, 75%)) }
  }
}

// The words of a label, for a warning that names its element: styled words too, and quotes.
#let _plain(c) = {
  if type(c) == str { return c }
  if type(c) != content { return "" }
  if c.has("text") { return c.text }
  if c.has("children") { return c.children.map(_plain).join(default: "") }
  if c.has("body") { return _plain(c.body) }
  if c.has("child") { return _plain(c.child) }
  if c.func() == smartquote { return if c.at("double", default: true) { "\"" } else { "'" } }
  if c.func() in ([ ].func(), linebreak) { " " } else { "" }
}

// Each key painted as its palette colour, light or dark by the theme, under the CSS selector `sel`.
#let _mix(base) = "color-mix(in srgb, " + base.light.to-hex() + ", " + base.dark.to-hex() + " var(--tl-darkness, 0%))"
#let key-css(sel, keys) = {
  let rules = ()
  for (_, roles) in keys.table {
    for (_, c) in roles {
      let h = c.paint.to-hex()
      rules.push(sel + " svg [fill=\"" + h + "\"] { fill: " + _mix(c.base) + "; }")
      rules.push(sel + " svg [stroke=\"" + h + "\"] { stroke: " + _mix(c.base) + "; }")
    }
  }
  rules
}

// An element's keys as hex, its first role's first: what a link to the element is found by.
#let keys-of(keys, id) = keys.table.at(id).values().map(c => c.paint.to-hex())
// The CSS selector for everything the elements `ids` painted.
#let key-sel(keys, ids) = {
  let paints = ids.map(id => keys-of(keys, id)).flatten()
  ":is(" + paints.map(h => "[fill=\"" + h + "\"], [stroke=\"" + h + "\"]").join(", ") + ")"
}

// Shapes to dim: drawn paths and glyph copies (use), but not the plates under labels, which
// keep hiding what they cover, nor the glyph outlines in <defs>. Those have no fill to
// re-light by, and Safari applies a rule on them to every copy, so a lit node's label would
// stay dim.
#let _shapes(keys) = {
  let plates = keys.table.values().filter(r => "plate" in r).map(r => r.plate.paint) + (keys.plate.light,)
  " svg :is(path, use):not(defs *):not(" + plates.map(c => "[fill=\"" + c.to-hex() + "\"]").join(", ") + ")"
}
// Under `scope`, dim the drawing to `opacity` (a string): everything but its plates.
#let key-dim(scope, keys, opacity) = scope + _shapes(keys) + " { opacity: " + opacity + "; }"
// Under `scope`, show what `lit` names in full again, its wide outlines wider. `scope` must
// outweigh the dimming rule's.
#let key-light(scope, keys, lit) = {
  let wide = lit.wide.map(((id, role)) => "[stroke=\"" + keys.table.at(id).at(role).paint.to-hex() + "\"]")
  let rules = (scope + _shapes(keys) + key-sel(keys, lit.ids) + " { opacity: 1; }",)
  if wide.len() > 0 { rules.push(scope + _shapes(keys) + ":is(" + wide.join(", ") + ") { stroke-width: 1.8px; }") }
  rules
}
