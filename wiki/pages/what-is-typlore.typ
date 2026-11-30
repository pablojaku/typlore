#import "../../src/typlore.typ": *

#wiki-page(
  slug: "what-is-typlore",
  title: "What is typlore, and what does it give a project?",
  layer: "L0",
  commit: "c596ee147ffc55e71f238fd5f1f507fef320beca",
  summary: "An agent skill and page template that turn a project's repository into a layered wiki with checked sources.",
  down: (<four-layers>, <pinned-citations>, <owner-promotes>),
)[
  #answer(scope: [typlore at commit `c596ee1`, as its README and skill describe it])[
    typlore is an agent skill and a Typst template for project wikis.#src("README.md", lines: 3) An agent skill is a set of written instructions that an AI coding agent follows. Typst is a language for writing documents, like a programming language for pages.

    - A typlore wiki presents the whole project, not only its code: what it is for, what goes in and what comes out, examples, and how the code works.#src("README.md", lines: (3, 5))
    - It explains the project at four depths, from "what is this?" to code reference.#src("README.md", lines: (5, 6))
    - Each page gives the answer first, takes one question per panel, and pins its sources to a commit.#src("README.md", lines: (6, 8))
    - The wiki builds into a website, and every build also writes the whole wiki as one PDF.#src("README.md", lines: 8) #src("README.md", lines: 24)
  ]

  #panel[Who does the work?][
    The agent writes and maintains the wiki. The person chooses the scope, reads, and asks questions.#src("skill/SKILL.md", lines: (9, 10))

    The agent never changes the project it documents: that repository is read-only.#src("skill/SKILL.md", lines: (10, 11))

    Nothing the agent writes reaches the wiki unread. It writes drafts, and only the owner, at a terminal, moves them into the wiki.#src("README.md", lines: (20, 22)) The page @owner-promotes explains why.
  ]

  #panel[What goes in, and what comes out?][
    *Goes in:*

    - The project's git repository, read at one frozen commit.#src("skill/SKILL.md", lines: (92, 93))
    - An AI coding agent that has been given the skill.#src("README.md", lines: (47, 48))
    - The owner's approval: first of the plan of pages, then of each draft.#src("README.md", lines: (55, 57))

    *Comes out:*

    - One source file per page, kept in the wiki's `pages` folder.#src("skill/SKILL.md", lines: 40)
    - A website that opens from disk, without a server.#src("README.md", lines: 62)
    - The whole wiki as one PDF, with the same citation numbers and source lists as the site.#src("README.md", lines: (24, 27))
    - A check that ends with PASS or FAIL.#src("README.md", lines: 84)
    - A summary of the project for its README, drawn from the wiki, with citations only when asked.#src("README.md", lines: (123, 125)) #src("src/typlore/readme.py", lines: 5)
  ]

  #panel[What does it look like in use?][
    #example(caption: [The owner builds the wiki. In the output, `{wiki}` stands for the wiki folder and `{out}` for its `dist` folder. The check prints its own findings between the two steps.])[
      ```sh
      wiki/typlore/scripts/build.sh wiki -y   # check every citation, then write wiki/dist and its PDF
      ```
      #src("README.md", lines: 64)
    ][
      ```
      typlore build: {wiki}
      Plan:
        1. Check the wiki: it builds, every citation exists at its pinned commit,
           no page is stale. Read-only for the documented repo.
        2. Write the site to {out} (replaces the previous build there).
      What changes:     only {out}
      If a step fails:  nothing is written; the output names the failing check.
      [1/2] Check the wiki
      [2/2] Write the site
        ok: open {out}/index.html
      PASS
      ```
      #src("src/typlore/build.py", lines: (16, 22)) #src("src/typlore/build.py", lines: (42, 51))
    ]

    The build writes the site only when every check passes. If a check fails, the old site stays as it was.#src("src/typlore/build.py", lines: (42, 45))
  ]

  #panel[What exists today?][
    The skill, the page template and the checker are done, and so are the interactive diagrams.#src("README.md", lines: (29, 30))

    The claim review is done. It records whether each cited passage supports its sentence.#src("README.md", lines: 31)

    The sidebar, search, the PDF and a guide for publishing on GitHub Pages are done too.#src("README.md", lines: (32, 34))

    #callout(kind: "note", title: [This wiki is published that way])[
      typlore's own wiki is published on GitHub Pages, at #link("https://pablojaku.github.io/typlore/")[`pablojaku.github.io/typlore`].#src("README.md", lines: 34)
    ]
  ]
]
