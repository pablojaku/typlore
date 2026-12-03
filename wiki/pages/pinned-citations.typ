#import "../../src/typlore.typ": *

#wiki-page(
  slug: "pinned-citations",
  title: "What does a pinned citation prove, and what does it not?",
  layer: "L1",
  commit: "5a6269c9c6e77a030a6a791e1c0596268ab5a5fc",
  summary: "A citation names lines of a file at one full commit: the check proves they exist, the review judges them.",
  up: <what-is-typlore>,
  down: (<check-run>, <claim-review>),
)[
  #answer(scope: [Citations of the documented repository, written with `src`])[
    A pinned citation names lines of a committed file at one full commit, and the check proves those lines exist there.#src("skill/references/evidence.md", lines: (5, 7)) #src("skill/references/evidence.md", lines: (14, 16))

    - A commit never changes, so a checked page stays checked until its sources change. Then the check marks it stale.#src("skill/references/evidence.md", lines: (9, 10))
    - A branch or tag name can move, so the template accepts only a full 40-character commit SHA.#src("skill/references/evidence.md", lines: (14, 16)) #src("src/typlore.typ", lines: (352, 353))
    - That the lines exist does not prove they support the sentence. A separate review judges that, one claim at a time.#src("skill/references/evidence.md", lines: (7, 8))
  ]

  #panel[What does the check prove about each citation?][
    + The cited commit exists in the repository.#src("src/typlore/check.py", lines: (54, 55))
    + The cited file exists at that commit.#src("src/typlore/check.py", lines: (57, 60))
    + The cited lines do not run past the end of the file.#src("src/typlore/check.py", lines: (61, 64))

    A missing commit, a missing file and lines past the end each fail the check.#src("src/typlore/check.py", lines: (54, 64)) A page whose files changed after its commit only warns: it is stale, and its claims need a new look.#src("src/typlore/check.py", lines: (101, 106))

    A page that cites a file with uncommitted changes warns too, because pages can only cite committed bytes.#src("src/typlore/check.py", lines: (115, 119))
  ]

  #panel[What needs a citation?][
    #table(
      columns: 2,
      table.header([Claim], [Cite]),
      [What the code or a script does], [The lines that do it],
      [A number, version, limit or price], [The line that states it, copied exactly],
      [A name: service, flag, file, setting], [Where it is defined],
      [A decision and its reason], [The decision record or comment],
      [Built or planned], [The status line, roadmap or code that shows it],
    )
    #src("skill/references/evidence.md", lines: (31, 37))

    When the code and a README disagree, the page writes what the code does, cites both, and flags the gap in a warning.#src("skill/references/evidence.md", lines: (66, 69))
  ]

  #panel[What does a reader see?][
    Each citation is a numbered marker. Hovering it previews the cited lines, and a click opens the file at its pinned commit.#src("src/typlore.typ", lines: (196, 198)) #src("README.md", lines: (17, 18))

    A reader can switch all citations off.#src("README.md", lines: 17)
  ]

  #panel[Who judges whether the lines support the sentence?][
    The claim review does, and records one of three verdicts for each claim.#src("skill/SKILL.md", lines: (206, 207)) #src("skill/SKILL.md", lines: (222, 226))

    #table(
      columns: 2,
      table.header([Verdict], [When]),
      [supported], [The cited lines show that the claim is true.],
      [partial], [The claim is true, but the cited lines show only part of it.],
      [unsupported], [The cited lines don't show it, or the claim is wrong.],
    )
    #src("skill/SKILL.md", lines: (222, 226))

    Editing the sentence or the cited code sends that claim back to review. The page @claim-review shows how.#src("skill/SKILL.md", lines: (207, 209))
  ]
]
