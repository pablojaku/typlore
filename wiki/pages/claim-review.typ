#import "../../src/typlore.typ": *

#wiki-page(
  slug: "claim-review",
  title: "How does the claim review judge whether cited lines support a sentence?",
  layer: "L2",
  commit: "f34c026470dd7d07f28c03fcc73d82563a018d3e",
  summary: "Each sentence is paired with its cited lines, judged by a reviewer, and the verdict expires when either changes.",
  up: <pinned-citations>,
  down: (<python-package>,),
)[
  #answer(scope: [`scripts/review.sh` and the check's last step, at commit `f34c026`])[
    The review pairs every cited sentence with the lines it cites, a reviewer judges each pair, and the verdicts are kept in `reviews.json`.#src("src/typlore/review.py", lines: (4, 7))

    - The check proves a citation exists. Whether the lines support the sentence is a judgment, so it is reviewed, not computed.#src("README.md", lines: (107, 108))
    - A verdict belongs to one claim and its cited lines, so it expires when either changes.#src("src/typlore/review.py", lines: (6, 7))
    - The check reads the verdicts: an unsupported claim fails, and a partial or unreviewed one warns.#src("src/typlore/verdicts.py", lines: (66, 80))
  ]

  #panel[Who sends what during a review?][
    #sequence-figure(
      sequence(
        participants: (
          reviewer: (label: [Reviewer], kind: "actor"),
          tool: (label: [Review tool], kind: "component"),
          ledger: (label: [Verdict file], kind: "store"),
          check: (label: [Check], kind: "component"),
        ),
        messages: (
          (from: "reviewer", to: "tool", label: [pending],
           body: [The reviewer asks for every claim that has no verdict yet.#src("src/typlore/review.py", lines: 12) #src("src/typlore/review.py", lines: 51)]),
          (from: "tool", to: "reviewer", label: [claims and lines], reply: true,
           body: [Each claim comes with its cited lines, marked with `>`, and two lines around them.#src("skill/SKILL.md", lines: (215, 217))]),
          (from: "reviewer", to: "tool", label: [apply verdicts],
           body: [The reviewer sends a file of verdicts. A partial or unsupported verdict needs a note that says what is missing.#src("skill/SKILL.md", lines: (247, 248))]),
          (from: "tool", to: "ledger", label: [write],
           body: [Recording a verdict changes only `reviews.json`.#src("src/typlore/review.py", lines: (17, 18))]),
          (from: "check", to: "ledger", label: [read],
           body: [The check matches the recorded verdicts to the wiki's current claims. A wiki without the file is reported as not reviewed, not failed.#src("src/typlore/verdicts.py", lines: (113, 122)) #src("src/typlore/verdicts.py", lines: (28, 33)) #src("src/typlore/verdicts.py", lines: (48, 54))]),
        ),
      ),
      caption: [One review, from the pending list to the check],
    )
  ]

  #panel[What counts as one claim?][
    A claim is the text between a citation marker and the marker before it, in the same paragraph, list item, table cell or caption.#src("src/typlore/claims.py", lines: (7, 8))

    Markers that follow one another with no text between them form one claim, judged against all their cited ranges together.#src("src/typlore/claims.py", lines: (8, 10))

    A diagram box with code behind it claims that the code does what the box names.#src("src/typlore/claims.py", lines: (10, 11))
  ]

  #panel[When does a verdict expire?][
    Each claim gets an id from its text, the block around it and every cited line.#src("src/typlore/claims.py", lines: (232, 239))

    The id changes when the claim, its block or a cited line changes. It stays the same when a page only moves to a new commit or the lines only move.#src("src/typlore/claims.py", lines: (233, 235))

    When verdicts are recorded, the file keeps only the verdicts of current claims.#src("src/typlore/verdicts.py", lines: (105, 109))
  ]

  #panel[Who should judge?][
    A page's author should not be its only reviewer: the skill asks for a subagent or a fresh session that only reads.#src("skill/SKILL.md", lines: (211, 213))

    When in doubt, the reviewer chooses partial and says what is missing, and never guesses supported.#src("skill/SKILL.md", lines: (245, 246))
  ]
]
