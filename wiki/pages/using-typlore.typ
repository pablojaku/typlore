#import "../../src/typlore.typ": *

#wiki-page(
  slug: "using-typlore",
  title: "How does a project get its own typlore wiki?",
  layer: "L0",
  commit: "c596ee147ffc55e71f238fd5f1f507fef320beca",
  summary: "Add typlore to the repository, give the agent the skill, approve its drafts, then build.",
  down: (<owner-promotes>,),
)[
  #answer(scope: [A project kept in git, set up the way typlore's README describes])[
    The wiki lives in the project's own repository, in a `wiki` folder, with a copy of typlore beside its pages.#src("README.md", lines: (40, 41))

    - An AI coding agent writes the pages, following typlore's skill.#src("README.md", lines: (47, 48)) #src("README.md", lines: (55, 56))
    - The owner approves the plan of pages, then reads each draft before it joins the wiki.#src("README.md", lines: (55, 57))
    - One build checks every source and writes the website and its PDF.#src("README.md", lines: 64)
  ]

  #panel[What are the steps?][
    + Add typlore to the project's repository, pinned to one commit.#src("README.md", lines: 43)
    + Give the agent the skill. Link it from typlore's copy, so the skill always matches typlore's scripts.#src("README.md", lines: (47, 48))
    + Ask the agent for a wiki. It shows a plan of pages and waits for approval, then writes each page as a draft.#src("README.md", lines: (55, 56))
    + Read the drafts, then promote the ones you accept. Promoting asks at your terminal.#src("README.md", lines: 57)
    + Build the wiki and open it. The site works from disk, without a server.#src("README.md", lines: 62)
  ]

  #panel[What does promoting drafts look like?][
    #example(caption: [The owner lists the drafts, then promotes them all and types `y`. Words in braces stand for each draft's slug, layer and title, and for the wiki folder.])[
      ```sh
      wiki/typlore/scripts/candidates.sh wiki list      # new or changed drafts, with titles
      wiki/typlore/scripts/candidates.sh wiki promote   # move them all into wiki/pages/
      ```
      #src("README.md", lines: (59, 60))
    ][
      ```
        {slug} ({layer}): {title}. new page
      Promote these {n} drafts into pages/? [y/N] y
        promoted into pages/: {slugs}
        next: scripts/check.sh {wiki}, then review the new claims (scripts/review.sh {wiki} pending)
      PASS
      ```
      #src("src/typlore/candidates.py", lines: (65, 67)) #src("src/typlore/candidates.py", lines: 197) #src("src/typlore/command.py", lines: 69) #src("src/typlore/candidates.py", lines: (213, 215))
    ]

    The question's default is no. Pressing Enter alone leaves every draft where it was.#src("src/typlore/candidates.py", lines: (137, 140)) #src("src/typlore/command.py", lines: (78, 81)) #src("src/typlore/candidates.py", lines: (197, 199))
  ]

  #panel[What must be installed?][
    git, uv and Typst 0.15.1. Typst must be exactly that version, because its website export is still experimental.#src("README.md", lines: (38, 40))

    Anyone who clones the project's repository fetches typlore with one git command.#src("README.md", lines: 68)
  ]

  #panel[How does the wiki get online?][
    It is published as the repository's project site on GitHub Pages, at `https://<owner>.github.io/<repository>/`.#src("skill/references/publishing.md", lines: (3, 4))

    Every push to `main` rebuilds it. A pull request runs the same check and build, and publishes nothing.#src("skill/references/publishing.md", lines: (4, 6))

    Setting it up takes one workflow file and one setting on GitHub.#src("README.md", lines: (69, 71))

    #callout(kind: "warning", title: [The site is public])[
      A Pages site is public. With GitHub Free, the repository must be public too.#src("skill/references/publishing.md", lines: (77, 78))
    ]
  ]
]
