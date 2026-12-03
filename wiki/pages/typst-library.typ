#import "../../src/typlore.typ": *

#wiki-page(
  slug: "typst-library",
  title: "What does typlore's Typst library give a page?",
  layer: "L3",
  commit: "5a6269c9c6e77a030a6a791e1c0596268ab5a5fc",
  summary: "src/typlore.typ: the page call, its parts, citations, diagrams, and the metadata the checker reads.",
  up: <site-and-pdf>,
)[
  #answer(scope: [`src/typlore.typ` and the files it imports, at commit `5a6269c`])[
    `src/typlore.typ` is the page template: each page becomes one HTML explainer with citations pinned to a commit, and carries metadata the checker reads.#src("src/typlore.typ", lines: (1, 6)) #src("src/typlore.typ", lines: 271)

    - Every page is one `wiki-page` call, which writes one HTML document.#src("src/typlore.typ", lines: (271, 280))
    - It imports the diagram kit, the print twin, sequence diagrams and timelines.#src("src/typlore.typ", lines: (8, 11))
    - The wiki's stylesheet and scripts ship inside the bundle as assets.#src("src/typlore.typ", lines: (65, 69))
  ]

  #panel[Which calls does a page use?][
    #table(
      columns: 2,
      table.header([Call], [What it makes]),
      [`wiki`], [The show rule for the entry file: page links render as titles, and the assets ship with the bundle.#src("src/typlore.typ", lines: (54, 58))],
      [`wiki-page`], [One page with metadata the checker reads.#src("src/typlore.typ", lines: 271)],
      [`answer`], [The direct answer, read first, with up to four reasons.#src("src/typlore.typ", lines: 309)],
      [`panel`], [One question and the material that answers it, with an id links can point at.#src("src/typlore.typ", lines: (315, 316))],
      [`callout`], [A note, a warning, or a planned part that is not built yet.#src("src/typlore.typ", lines: 329)],
      [`src`], [A citation of repo lines at the page's commit, drawn as a numbered marker.#src("src/typlore.typ", lines: (366, 367))],
      [`src-url`], [A citation of an outside page, which the checker counts but cannot verify.#src("src/typlore.typ", lines: 395)],
      [`example`], [What goes in beside what comes out, each side cited.#src("src/typlore.typ", lines: (408, 409))],
      [`diagram-figure`, `walkthrough`, `compare`], [Diagrams from the kit, wired to the page's citations.#src("src/typlore.typ", lines: (386, 390))],
      [`sequence-figure`, `timeline`], [Messages between parts in order, and events in order.#src("src/typlore.typ", lines: (391, 393))],
      [`index-page`], [The front page: every page, grouped by layer, with its summary.#src("src/typlore.typ", lines: 429)],
    )
  ]

  #panel[What metadata does the checker read?][
    + Each page records its slug, title, layer, commit, summary, sources and links under the label `typlore-page`.#src("src/typlore.typ", lines: (285, 290)) #src("src/typlore.typ", lines: 297)
    + Each repo citation records its page, number, path, lines and commit under `typlore-cite`.#src("src/typlore.typ", lines: (360, 361))
    + Each example records its page under `typlore-example`.#src("src/typlore.typ", lines: 414)

    The host reads all three with `typst query`.#src("src/typlore/hosts.py", lines: (133, 137)) #src("src/typlore/typst.py", lines: (59, 61))
  ]

  #panel[What does the template refuse?][
    - A slug that is not lowercase letters, digits and dashes, a layer outside L0 to L3, a commit that is not a full SHA, or a missing summary.#src("src/typlore.typ", lines: (39, 48))
    - `sources:` that is not an array of repo-relative paths.#src("src/typlore.typ", lines: (282, 284))
    - A cited path with a leading `/` or `.` and `..` parts, a line range out of order, or a citation commit that is not a full SHA.#src("src/typlore.typ", lines: (345, 353))

    The checks on page arguments, `sources:` and citations are each a Typst `assert` whose message starts with `typlore:`.#src("src/typlore.typ", lines: (39, 48)) #src("src/typlore.typ", lines: (282, 284)) #src("src/typlore.typ", lines: (345, 353))
  ]
]
