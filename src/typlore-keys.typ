// typlore colour keys, for flows and sequences. Every element of a drawing on the site paints
// its own copy of its palette colours, nudged in one channel. Typst writes each colour onto
// every shape and glyph it paints, so CSS can find "everything node 3 painted" by colour, dim the
// rest, and paint each key in its palette colour (light or dark theme), and the layout check
// (layout.py) knows what each shape is from the map in data-tl-key-map.

#let _byte(x) = int(calc.round(x / 100% * 255))
// Element t's copy of `base`: blue moved by t + 1, up if it fits, else down, else wrapped round.
// For t below 255 each element's copy differs from every other's and from the base.
#let _key(base, t) = {
  let (r, g, b) = base.components(alpha: false).map(_byte)
  let k = t + 1
  rgb(r, g, if b + k <= 255 { b + k } else if b >= k { b - k } else { b + k - 256 })
}

// Keys for a drawing's elements: ((id:, kind:, name:, roles:), ...), where roles maps each role
// to the palette colour it stands for ((light:, dark:)). Gives id -> role -> (paint, base).
#let _key-table(elements, palette) = {
  assert(elements.len() <= 255, message: "typlore: a drawing has " + str(elements.len())
    + " parts (nodes, edges and phases, or participants and messages); at most 255 fit; split it")
  let out = (:)
  for (t, el) in elements.enumerate() {
    out.insert(el.id, el.roles.pairs().map(((role, c)) => (role, (paint: _key(c.light, t), base: c))).to-dict())
  }
  // Keys must not collide with each other or with a palette colour (CSS matches by value). They
  // can't while every palette colour has its own red and green: only blue moves.
  let all = out.values().map(r => r.values().map(c => c.paint.to-hex())).flatten()
  let used = palette.map(c => c.light.to-hex())
  assert(all.dedup().len() == all.len() and all.all(h => h not in used),
    message: "typlore: diagram colour keys collide; reorder or split the diagram")
  out
}

// The layout check's map of a drawing: each element's kind and name, and for each colour, the
// element that paints it and in which role: the drawing's data-tl-key-map attribute, as JSON.
#let _key-map(elements, keys) = {
  let colours = (:)
  for (i, el) in elements.enumerate() {
    for (role, c) in keys.at(el.id) { colours.insert(c.paint.to-hex(), (i, role)) }
  }
  ("data-tl-key-map": str(json.encode((elements: elements.map(el => (el.kind, el.name)), keys: colours), pretty: false)))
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
#let _key-css(sel, keys) = {
  let rules = ()
  for (_, roles) in keys {
    for (_, c) in roles {
      let h = c.paint.to-hex()
      rules.push(sel + " svg [fill=\"" + h + "\"] { fill: " + _mix(c.base) + "; }")
      rules.push(sel + " svg [stroke=\"" + h + "\"] { stroke: " + _mix(c.base) + "; }")
    }
  }
  rules
}
