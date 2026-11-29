#import "../../src/typlore.typ": *

#let output = flow(
  nodes: (
    pages: (pos: (0, 1), label: [Wiki pages], kind: "store"),
    sitec: (pos: (1, 0), label: [Site compile], kind: "component", src: ("src/typlore/typst.py", (44, 49))),
    pdfc: (pos: (1, 2), label: [PDF compile], kind: "component", src: ("src/typlore/typst.py", (51, 57))),
    repo: (pos: (2, 2), label: [Documented repo], kind: "store"),
    finish: (pos: (2, 1), label: [Finish step], kind: "component", src: ("src/typlore/hosts.py", (144, 153))),
    dist: (pos: (3, 1), label: [Installed site], kind: "store"),
  ),
  edges: (
    ("pages", "sitec"),
    ("pages", "pdfc"),
    ("sitec", "finish", [HTML]),
    ("pdfc", "finish", [PDF]),
    ("repo", "finish", [cited files]),
    ("finish", "dist", [install]),
  ),
  spacing: (22mm, 10mm),
)

#wiki-page(
  slug: "site-and-pdf",
  title: "How does one set of pages become a website and a PDF?",
  layer: "L2",
  commit: "89a9f96809a7ab1f6eb190c94408315f7cc4a990",
  summary: "Typst compiles the pages twice, then the finish step adds cited files and search, and installs the site.",
  up: <four-layers>,
  down: (<typst-library>,),
)[
  #answer(scope: [Bundle mode, the only host in the code at commit `89a9f96`])[
    Typst compiles the same pages twice, once as the website and once as a PDF, and a finish step completes the site.#src("src/typlore-print.typ", lines: (3, 4)) #src("src/typlore/hosts.py", lines: (144, 146))

    - Every part of the template that writes HTML has a print twin, because a PDF cannot show HTML.#src("src/typlore-print.typ", lines: (4, 6))
    - The finish step adds the cited files and the search index, then installs the site.#src("src/typlore/hosts.py", lines: (144, 152))
    - The search index and the source previews are scripts, not data files, so they load when the site is opened from disk.#src("src/typlore/search.py", lines: (4, 6)) #src("src/typlore/sources.py", lines: (6, 8))
  ]

  #panel[What turns pages into a site?][
    #walkthrough(
      output,
      caption: [From pages to an installed site],
      steps: (
        (node: "pages", title: [Wiki pages], body: [The build compiles the wiki twice from the same pages.#src("src/typlore-print.typ", lines: 3)]),
        (node: "sitec", title: [Site compile], body: [Typst's bundle export writes every page, and learns the PDF's file name so each sidebar can link it.#src("src/typlore/typst.py", lines: (44, 47))]),
        (node: "pdfc", title: [PDF compile], body: [The same entry file compiles to one PDF with the input `typlore-target=pdf`. The two compiles run side by side.#src("src/typlore/typst.py", lines: (51, 54)) #src("src/typlore/hosts.py", lines: (106, 110))]),
        (route: ("repo", "finish"), title: [Finish step], body: [For every cited file, the finish step writes a source page and a preview script, read from git at the pinned commit.#src("src/typlore/sources.py", lines: (3, 11))]),
        (route: ("finish", "dist"), title: [Installed site], body: [The new site replaces only an empty folder or an earlier typlore build, and is swapped in by renaming.#src("src/typlore/hosts.py", lines: (160, 164))]),
      ),
    )
  ]

  #panel[What changes on paper?][
    A title page and contents replace the index page, and each wiki page starts on a new sheet.#src("src/typlore-print.typ", lines: (9, 10))

    A walkthrough is drawn once with its steps listed under it, and each comparison case is drawn with its own part lit.#src("src/typlore-print.typ", lines: (10, 11))

    A citation links to the page's source list, or straight to the code host when the wiki sets `repo-url`.#src("src/typlore-print.typ", lines: (11, 12))
  ]

  #panel[Why does a cited dot-folder get an underscore?][
    Static hosts such as GitHub Pages drop files and folders whose names start with a dot, and always `.github`.#src("src/typlore/sources.py", lines: (92, 94))

    So a path part that starts with a dot gets a `_` in front, both where the files are written and in the citation links.#src("src/typlore/sources.py", lines: (91, 95)) #src("src/typlore.typ", lines: (179, 182))
  ]

  #panel[Can a wiki be built with shiroa instead?][
    The README says the wiki builds with Typst's bundle export or with shiroa.#src("README.md", lines: (8, 9))

    #callout(kind: "warning", title: [The README and the code disagree])[
      The code at this commit has one host, bundle mode.#src("src/typlore/hosts.py", lines: (3, 6)) The publishing guide also covers only wikis built in bundle mode.#src("skill/references/publishing.md", lines: 8)
    ]
  ]
]
