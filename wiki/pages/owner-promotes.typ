#import "../../src/typlore.typ": *

#let gate = flow(
  nodes: (
    agent: (pos: (0, 0), label: [Agent], kind: "actor"),
    drafts: (pos: (1, 0), label: [Drafts], kind: "store"),
    check: (pos: (2, 0), label: [Check \ and preview], kind: "component"),
    owner: (pos: (3, 0), label: [Owner], kind: "actor"),
    pages: (pos: (4, 0), label: [Wiki pages], kind: "store"),
    dropped: (pos: (3, 1), label: [Dropped], kind: "stop"),
  ),
  edges: (
    ("agent", "drafts", [write]),
    ("drafts", "check"),
    ("check", "owner", [read]),
    ("owner", "pages", [promote]),
    ("owner", "dropped", [drop]),
  ),
  spacing: (20mm, 12mm),
)

#wiki-page(
  slug: "owner-promotes",
  title: "Why does the agent write drafts instead of pages?",
  layer: "L1",
  commit: "89a9f96809a7ab1f6eb190c94408315f7cc4a990",
  summary: "Nothing an agent writes reaches the wiki unread: it drafts, and only the owner promotes.",
  up: <what-is-typlore>,
  down: (<check-run>,),
)[
  #answer(scope: [Every page an agent writes or changes, in bundle mode])[
    So that nothing an agent writes reaches the wiki unread: the agent drafts pages, and only the owner, at a terminal, promotes them.#src("README.md", lines: (20, 22))

    - A draft is a whole page file in `candidates/`, a new page or the next version of an existing one.#src("src/typlore/candidates.py", lines: (4, 5))
    - Until it is promoted, nothing the wiki builds or publishes contains it.#src("src/typlore/candidates.py", lines: (6, 7))
    - The question that promotes is asked at the terminal, which an agent's shell does not have.#src("src/typlore/candidates.py", lines: (17, 18))
  ]

  #panel[What happens to a draft?][
    #walkthrough(
      gate,
      caption: [From draft to wiki page],
      steps: (
        (node: "agent", title: [Agent], body: [The agent writes pages only into `candidates/`.#src("skill/SKILL.md", lines: 147)]),
        (node: "drafts", title: [Drafts], body: [Each draft is named after its page's slug, so it moves into `pages/` unchanged.#src("src/typlore/candidates.py", lines: (4, 6))]),
        (node: "check", title: [Check and preview], body: [The check builds the wiki with every draft in it, runs every check, and writes a preview site. It must pass before the agent hands the drafts over.#src("src/typlore/candidates.py", lines: (12, 13)) #src("skill/SKILL.md", lines: 151)]),
        (route: ("owner", "pages"), title: [Wiki pages], body: [Promoting copies each draft into `pages/` and adds each new page to the wiki's entry file in layer order.#src("src/typlore/candidates.py", lines: (203, 208)) #src("skill/SKILL.md", lines: (120, 121))]),
        (route: ("owner", "dropped"), title: [Dropped], body: [Dropping deletes drafts the owner rejected.#src("src/typlore/candidates.py", lines: 15)]),
      ),
    )
  ]

  #panel[Why can't the agent promote its own drafts?][
    The question is asked on the terminal device itself, never on standard input, and an agent's shell has no terminal.#src("src/typlore/command.py", lines: (59, 61))

    Without a terminal, promoting ends with FAIL and says to ask the owner.#src("src/typlore/candidates.py", lines: (141, 143)) #src("src/typlore/candidates.py", lines: 244) #src("src/typlore/command.py", lines: (49, 55))

    The default answer is no, so a stray Enter promotes nothing.#src("src/typlore/candidates.py", lines: (137, 140))

    The skill forbids the agent to run promote or drop, to write into `pages/`, or to move a draft by hand.#src("skill/SKILL.md", lines: (156, 159))
  ]

  #panel[How does the owner read the drafts?][
    + `list` shows each new or changed draft with its title.#src("skill/SKILL.md", lines: 153)
    + `diff` shows a draft against the page it replaces.#src("skill/SKILL.md", lines: 154)
    + The preview site shows the whole wiki with the drafts in it.#src("skill/SKILL.md", lines: 155)
  ]
]
