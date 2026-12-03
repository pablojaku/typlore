#import "../../src/typlore.typ": *

#wiki-page(
  slug: "four-layers",
  title: "Why is a typlore wiki split into four layers?",
  layer: "L1",
  commit: "5a6269c9c6e77a030a6a791e1c0596268ab5a5fc",
  summary: "Each layer serves one kind of reader, from anyone (L0) to a maintainer (L3).",
  up: <what-is-typlore>,
  down: (<site-and-pdf>,),
)[
  #answer(scope: [Every typlore wiki, at commit `5a6269c`])[
    Each layer serves one kind of reader, so each reader can stop at the depth they need.#src("skill/references/page-authoring.md", lines: (5, 13))

    - The page template accepts only the layers L0, L1, L2 and L3. Any other layer stops the build.#src("src/typlore.typ", lines: (13, 18)) #src("src/typlore.typ", lines: (42, 43))
    - The sidebar and the front page group the pages by layer.#src("src/typlore.typ", lines: (106, 111)) #src("src/typlore.typ", lines: (439, 444))
    - A page links back to a shallower page and on to deeper ones.#src("skill/references/page-authoring.md", lines: (12, 13))
  ]

  #panel[Who reads each layer, and what belongs there?][
    #table(
      columns: 3,
      table.header([Layer], [Reader], [Belongs]),
      [L0 What], [Anyone, including non-engineers], [What it does, who it is for, what goes in and comes out, a real example],
      [L1 Concepts], [An engineer new to the domain], [One idea: what it is, the problem it solves, where it shows up],
      [L2 Architecture], [A contributor], [Components, data flow, decisions and their reasons, trade-offs],
      [L3 Code], [A maintainer], [Packages, entry points, types, settings, with line-level citations],
    )
    #src("skill/references/page-authoring.md", lines: (5, 10))

    An L0 page leaves out settings, unexplained acronyms and commands, except inside an example.#src("skill/references/page-authoring.md", lines: 7)
  ]

  #panel[How does a reader move between layers?][
    A page points deeper readers to the next layer with `down:`, and points back with `up:`.#src("skill/references/page-authoring.md", lines: (12, 13))

    The template turns them into "Step back" and "Go deeper" links at the end of the page.#src("src/typlore.typ", lines: (246, 253)) #src("src/typlore.typ", lines: (299, 301))

    The check warns when a page below L0 has no `up:` link.#src("src/typlore/check.py", lines: (120, 121))
  ]

  #panel[What shape does every page have?][
    + The title is the reader's question, as they would ask it.#src("skill/references/page-authoring.md", lines: (33, 34))
    + The answer comes first: the direct conclusion, up to four reasons, and the scope in which it holds.#src("skill/references/page-authoring.md", lines: (35, 37))
    + Two to five panels follow, each answering one follow-up question.#src("skill/references/page-authoring.md", lines: (38, 39))
  ]
]
