#import "../../src/typlore.typ": *

#let run = flow(
  nodes: (
    pages: (pos: (0, 0), label: [Wiki pages], kind: "store"),
    host: (pos: (1, 0), label: [Bundle host], kind: "component", src: ("src/typlore/hosts.py", (102, 121))),
    steps: (pos: (2, 0), label: [Shared steps], kind: "component", src: ("src/typlore/check.py", (145, 157))),
    repo: (pos: (2, 1), label: [Documented repo], kind: "store"),
    passed: (pos: (3, 0), label: [Passed?], kind: "decision"),
    finish: (pos: (4, 0), label: [Finish step], kind: "component"),
    fail: (pos: (3, 1), label: [FAIL], kind: "stop"),
  ),
  edges: (
    ("pages", "host", [compile]),
    ("host", "steps", [built]),
    ("repo", "steps", [read]),
    ("steps", "passed"),
    ("passed", "finish", [yes]),
    ("passed", "fail", [no]),
  ),
  spacing: (20mm, 12mm),
)

#wiki-page(
  slug: "check-run",
  title: "What happens when typlore checks a wiki?",
  layer: "L2",
  commit: "5a6269c9c6e77a030a6a791e1c0596268ab5a5fc",
  summary: "One run builds the wiki, checks every citation and page, and ends with PASS or FAIL.",
  up: <pinned-citations>,
  down: (<python-package>,),
)[
  #answer(scope: [`scripts/check.sh`, `scripts/build.sh` and the drafts check, at commit `5a6269c`])[
    One run builds the whole wiki, checks it, prints every finding, and ends with PASS or FAIL.#src("src/typlore/run.py", lines: (28, 37))

    - The host's own steps build the site and the PDF, then read each page's metadata.#src("src/typlore/hosts.py", lines: (79, 83))
    - Five shared steps follow on every host, one per rule: citations, stale pages, an L0 page that shows the project in use, diagram collisions and the claim review.#src("src/typlore/check.py", lines: (145, 157)) #src("src/typlore/run.py", lines: (32, 33))
    - Only on a pass does the run's finish step write anything, such as the site.#src("src/typlore/run.py", lines: (56, 61))
  ]

  #panel[What does one run do?][
    #walkthrough(
      run,
      caption: [One check run, from pages to PASS or FAIL],
      steps: (
        (node: "pages", title: [Wiki pages], body: [The run prints its plan first, and says it is read-only for the documented repo.#src("src/typlore/run.py", lines: (40, 43))]),
        (node: "host", title: [Bundle host], body: [Typst compiles the site and the PDF side by side, then the host reads the pages, citations and examples from the build's metadata.#src("src/typlore/hosts.py", lines: (105, 109)) #src("src/typlore/hosts.py", lines: (132, 140))]),
        (node: "repo", title: [Documented repo], body: [The repository is read only through git, with settings that keep git from writing a lock, a daemon or a download into it.#src("src/typlore/git.py", lines: (29, 43))]),
        (node: "steps", title: [Shared steps], body: [Each rule runs as its own step: the citations are verified, stale pages and uncommitted sources flagged, an L0 example looked for, diagrams checked for collisions, and the claim review reported.#src("src/typlore/run.py", lines: (76, 84)) #src("src/typlore/check.py", lines: (146, 157))]),
        (route: ("passed", "fail"), title: [FAIL], body: [A failure ends the run with FAIL. With `--strict`, so does a warning.#src("src/typlore/findings.py", lines: (37, 39))]),
        (route: ("passed", "finish"), title: [Finish step], body: [On a pass, the finish step runs before the PASS line.#src("src/typlore/run.py", lines: (59, 61))]),
      ),
    )
  ]

  #panel[What fails and what only warns?][
    #table(
      columns: 2,
      table.header([Finding], [Result]),
      [A page link or up/down link does not resolve], [FAIL],
      [A cited file or line range does not exist at its commit], [FAIL],
      [A page or citation is not pinned to a full commit SHA], [FAIL],
      [A page's sources changed since its commit], [WARN],
      [No L0 page shows the project in use with an example], [WARN],
      [A diagram label or box collides with another], [WARN],
      [A reviewed claim was judged unsupported], [FAIL],
      [A claim is partly supported, or not reviewed], [WARN],
    )
    #src("README.md", lines: (88, 102))

    The run prints failures first, then warnings, each sorted by page.#src("src/typlore/findings.py", lines: 24) #src("src/typlore/findings.py", lines: (34, 36))
  ]

  #panel[How does a build reuse the check?][
    The build prints its plan, asks at the terminal unless given `-y`, and runs the same check with a finish step that writes the site.#src("src/typlore/build.py", lines: (33, 43)) #src("src/typlore/run.py", lines: (95, 96))

    The finish step adds the cited files and the search index, then installs the site.#src("src/typlore/hosts.py", lines: (143, 151))

    The drafts check runs the same check on a copy of the entry file that includes every draft.#src("src/typlore/candidates.py", lines: (178, 185))

    #callout(kind: "note", title: [Every way out ends the same])[
      Every typlore command ends with one PASS or FAIL line and exits 0 or 1, even after a usage mistake or Ctrl-C.#src("src/typlore/command.py", lines: (1, 3)) #src("src/typlore/command.py", lines: (49, 51))
    ]
  ]
]
