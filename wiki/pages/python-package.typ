#import "../../src/typlore.typ": *

#wiki-page(
  slug: "python-package",
  title: "Where does each command live in typlore's Python package?",
  layer: "L3",
  commit: "8111b8e2a335ce1f82b8dfa991cf5cc7a0946f0f",
  summary: "Five entry points in src/typlore, run through uv by five scripts, each ending with PASS or FAIL.",
  up: <check-run>,
)[
  #answer(scope: [The package `src/typlore` and `scripts/`, at commit `8111b8e`])[
    The package `typlore` gives five commands, and each ends with one PASS or FAIL line.#src("pyproject.toml", lines: (12, 17)) #src("src/typlore/command.py", lines: (1, 3))

    - It needs Python 3.11 or newer, and one library: svgelements.#src("pyproject.toml", lines: (7, 10)) `layout.py`, which finds labels and boxes that collide in a page's diagrams, measures them with it.#src("src/typlore/layout.py", lines: 1) #src("src/typlore/layout.py", lines: (18, 19))
    - The scripts in `scripts/` run the commands through `uv run`, in typlore's own environment.#src("scripts/_uv.sh", lines: (29, 30))
    - On an older Python, importing the package prints a FAIL line and exits, instead of a traceback.#src("src/typlore/__init__.py", lines: (9, 11))
  ]

  #panel[Which commands does the package give?][
    #table(
      columns: 3,
      table.header([Command], [Module], [What it does]),
      [`typlore-check`], [`typlore.run`#src("pyproject.toml", lines: 13)], [Checks a wiki, and with `--out` also builds it.#src("src/typlore/run.py", lines: 2)],
      [`typlore-build`], [`typlore.build`#src("pyproject.toml", lines: 14)], [Builds a wiki into `dist`, but only if every check passes.#src("src/typlore/build.py", lines: 1)],
      [`typlore-review`], [`typlore.review`#src("pyproject.toml", lines: 15)], [Reviews whether each cited claim is supported by the lines it cites.#src("src/typlore/review.py", lines: 2)],
      [`typlore-candidates`], [`typlore.candidates`#src("pyproject.toml", lines: 16)], [The review gate: the agent drafts pages, the owner promotes them.#src("src/typlore/candidates.py", lines: 2)],
      [`typlore-readme`], [`typlore.readme`#src("pyproject.toml", lines: 17)], [Writes a project summary for a README from a wiki, in GitHub's usual README layout.#src("src/typlore/readme.py", lines: 2)],
    )
  ]

  #panel[What does each other module do?][
    #table(
      columns: 2,
      table.header([Module], [Role]),
      [`hosts.py`], [The host seam: what builds a wiki's site and hands its contents to the check.#src("src/typlore/hosts.py", lines: 1)],
      [`check.py`], [The check's rules: each reads a built wiki and returns findings and a one-line note.#src("src/typlore/check.py", lines: 1)],
      [`findings.py`], [The findings, worst first, then PASS or FAIL.#src("src/typlore/findings.py", lines: 1)],
      [`git.py`], [Reads the documented repository through git, without ever writing to it.#src("src/typlore/git.py", lines: 1)],
      [`typst.py`], [Compiles the wiki bundle and queries the metadata its pages carry.#src("src/typlore/typst.py", lines: (1, 2))],
      [`config.py`], [Reads the wiki's `typlore.toml`.#src("src/typlore/config.py", lines: 1)],
      [`cites.py`], [The wiki's citations, read once from their metadata.#src("src/typlore/cites.py", lines: 1)],
      [`built_page.py`], [Reads a built wiki page: the HTML that Typst wrote for one page of the site.#src("src/typlore/built_page.py", lines: 1)],
      [`claims.py`], [The claims of a built wiki: what each citation has to support, and the lines it cites.#src("src/typlore/claims.py", lines: 1)],
      [`verdicts.py`], [The recorded verdicts for the wiki's current claims.#src("src/typlore/verdicts.py", lines: 1)],
      [`present.py`], [Shows a claim beside the lines it cites.#src("src/typlore/present.py", lines: 1)],
      [`sources.py`], [Writes the cited files into the built site.#src("src/typlore/sources.py", lines: 1)],
      [`search.py`], [Writes the site's search index.#src("src/typlore/search.py", lines: 1)],
      [`layout.py`], [Finds labels and boxes that collide in a page's diagrams.#src("src/typlore/layout.py", lines: 1)],
      [`markdown.py`], [Turns what a built page shows in an answer or an example into GitHub Markdown.#src("src/typlore/markdown.py", lines: (1, 2))],
    )
  ]

  #panel[How do the scripts run the package?][
    `run_typlore` in `scripts/_uv.sh` calls `uv run` with `--project`, `--locked`, `--no-dev` and `--quiet`.#src("scripts/_uv.sh", lines: 30)

    It first unsets `UV_PROJECT_ENVIRONMENT`, `UV_PYTHON`, `UV_WORKING_DIR` and `UV_NO_SYNC`, so the caller's settings for other projects cannot pick typlore's environment.#src("scripts/_uv.sh", lines: (22, 29))

    Without uv, or when uv cannot run the command, the script still ends with a FAIL line and exit 1.#src("scripts/_uv.sh", lines: (17, 19)) #src("scripts/_uv.sh", lines: (31, 34))
  ]

  #panel[How does every command end?][
    + A usage mistake prints the usage and a FAIL line, and exits 1 where argparse would exit 2.#src("src/typlore/command.py", lines: (15, 22))
    + `--help` prints the help and ends with PASS.#src("src/typlore/command.py", lines: (24, 32))
    + `guarded` runs the work; if it raises, it prints why, then FAIL, and returns 1.#src("src/typlore/command.py", lines: (35, 37))
  ]

  #panel[What does `typlore.toml` hold?][
    `name` and `repo` are required. `name`, `repo`, `entry`, `typst_root`, `repo_url` and `site_url` must each be a quoted string when present.#src("src/typlore/config.py", lines: (40, 45))

    Two optional keys give addresses: `repo_url`, where the repository is online, and `site_url`, where the built wiki is published.#src("src/typlore/config.py", lines: (18, 19))

    The entry file defaults to `wiki.typ`, and the Typst root to the wiki's own folder.#src("src/typlore/config.py", lines: (50, 51))
  ]
]
