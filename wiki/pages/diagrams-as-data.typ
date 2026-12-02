#import "../../src/typlore.typ": *

#let kit = flow(
  nodes: (
    data: (pos: (0, 1), label: [Flow as data], kind: "store"),
    kit: (pos: (1, 1), label: [Diagram kit], kind: "component"),
    drawing: (pos: (2, 0), label: [Drawing \ with legend], kind: "component"),
    text: (pos: (2, 1), label: [Text version], kind: "component"),
    paper: (pos: (2, 2), label: [Printed drawing], kind: "component"),
  ),
  edges: (("data", "kit", [read]), ("kit", "drawing"), ("kit", "text"), ("kit", "paper")),
  spacing: (22mm, 9mm),
)

#wiki-page(
  slug: "diagrams-as-data",
  title: "What does it mean to write a diagram as data?",
  layer: "L1",
  commit: "f34c026470dd7d07f28c03fcc73d82563a018d3e",
  summary: "A page lists a diagram's boxes, kinds and connections; typlore's kit draws it, colours it and reads it aloud.",
  up: <what-is-typlore>,
  down: (<typst-library>,),
)[
  #answer(scope: [Diagrams drawn with typlore's kit, `src/typlore-diagram.typ`])[
    A page describes a diagram as a list of boxes and connections, and typlore's diagram kit draws it.#src("skill/references/page-authoring.md", lines: (93, 96))

    - Every box has a kind, and its colour comes from the kind, so colour always means the same thing.#src("skill/references/page-authoring.md", lines: (98, 101))
    - The kit checks the data: a connection to a box that does not exist stops the build.#src("src/typlore-diagram.typ", lines: (111, 113))
    - The same data gives the drawing, a text version for screen readers, and the printed copy in the PDF.#src("README.md", lines: (16, 17)) #src("skill/references/page-authoring.md", lines: (78, 80))
  ]

  #panel[What does the kit make from one flow?][
    #diagram-figure(kit, caption: [One flow, three results])

    The kit adds a legend with one entry for each kind the diagram uses.#src("src/typlore-diagram.typ", lines: (254, 262)) #src("src/typlore-diagram.typ", lines: 302)
  ]

  #panel[What is in the data?][
    Each box has an id, a place on a grid, a label and a kind. Each connection names two ids, with an optional label.#src("src/typlore-diagram.typ", lines: (7, 13)) #src("skill/references/page-authoring.md", lines: 105)

    ```typst
    #let d = flow(
      nodes: (
        agent: (pos: (0, 0), label: [Agent], kind: "actor"),
        ghr: (pos: (1, 0), label: [ghr], kind: "component"),
      ),
      edges: (("agent", "ghr", [call]),),
    )
    ```
    #src("src/typlore-diagram.typ", lines: (7, 13))
  ]

  #panel[What does each kind mean?][
    #table(
      columns: 2,
      table.header([Kind], [Meaning in the legend]),
      [`actor`], [Agent or person],
      [`component`], [Component],
      [`store`], [Stored state],
      [`external`], [External system],
      [`decision`], [Decision],
      [`stop`], [Stop or error],
      [`note`], [Note],
    )
    #src("src/typlore-diagram.typ", lines: (37, 45))

    A box's kind must never be picked for its colour.#src("skill/references/page-authoring.md", lines: 101)
  ]

  #panel[What can a reader do with a diagram?][
    - A walkthrough lists numbered steps, and each step lights the box or route it explains. With two or more steps it gets a Play button.#src("skill/references/page-authoring.md", lines: (108, 113)) #src("skill/references/page-authoring.md", lines: 159)
    - A comparison draws the same diagram once per case, each with its own path lit.#src("skill/references/page-authoring.md", lines: (114, 116))
    - A box can carry the code behind it, which opens when the reader selects the box.#src("skill/references/page-authoring.md", lines: (123, 125))
    - A screen reader gets each box with its kind, and each connection, as text.#src("skill/references/page-authoring.md", lines: (130, 133))
  ]
]
