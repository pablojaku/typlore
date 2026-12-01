# typlore

An agent skill and Typst template for project wikis. A wiki presents the whole
project, not only its code: what it is for, what goes in and what comes out,
examples of it in use, and how the code makes it work. It does so at four depths,
from "what is this?" to code reference. Each page is an explainer:
the answer first, one question per panel, diagrams, and sources pinned to a
commit. The wiki builds into a static site, either with Typst's `bundle` export
or with [shiroa](https://github.com/Myriad-Dreamin/shiroa) (sidebar, search, themes).

Diagrams are written as data (nodes with a kind, edges, steps) and drawn by a small kit
on fletcher: colour by meaning, a legend, true dark-mode colours, and walkthroughs where
each step lights its node or route (with a Play button). The same diagram can be shown
once per case to compare outcomes, phases box the nodes of one stage, and a click on a
node shows the code behind it. Sequence diagrams show who sends what to whom, in order, and
timelines list what happened when, as text a screen reader and the claim review read as is. Screen readers get each diagram as text (its boxes,
connections and highlighted steps), written from the same data. Citations can be switched off per reader. When they're on, hovering one previews
the cited lines, and clicking opens the file at its pinned commit in a new tab.

Nothing an agent writes reaches the wiki unread: it drafts pages into `candidates/`,
`scripts/candidates.sh <wiki> check` builds a preview with them, and only the owner, at a
terminal, promotes them into `pages/`.

Every build also writes the whole wiki as one PDF (`<name>-wiki.pdf`), from the same pages,
and every page's sidebar links to it: a title page and contents, then each page on its
own sheets, with its diagrams drawn, a walkthrough's steps listed under it, and the same
citation numbers and source lists as the site.

> Status: P0 done: the skill, the page template, the checker.
> P1 done: interactive diagrams (walkthroughs with Play, comparisons, phases, code behind nodes).
> Also done: the claim review, which records whether each cited range supports its sentence.
> P2 done: a sidebar, previous/next links and search in typlore's own build, a PDF of the
> whole wiki beside the site, and a guide and workflow for publishing a wiki on GitHub Pages
> beside its repository, at `/<repository>/`. typlore's own wiki is published this way: <https://pablojaku.github.io/typlore/>.

## Use it in your project

You need git, [uv](https://docs.astral.sh/uv/) and
[Typst 0.15.1](https://github.com/typst/typst/releases/tag/v0.15.1), exactly that version
(bundle export is experimental). The wiki lives in your repository, in `wiki/`, with
typlore beside its pages as a git submodule.

1. Add typlore, pinned to one commit:
   ```sh
   git submodule add https://github.com/pablojaku/typlore wiki/typlore
   ```
2. Give your agent the skill. Link it as a project skill, so the skill always matches
   the scripts in `wiki/typlore`:
   ```sh
   mkdir -p .claude/skills .agents/skills
   ln -s ../../wiki/typlore/skill .claude/skills/typlore   # Claude Code
   ln -s ../../wiki/typlore/skill .agents/skills/typlore   # Codex, Gemini CLI
   ```
   For any other agent, point it at `wiki/typlore/skill/SKILL.md`.
3. Ask the agent for a wiki of the project in `wiki/`. It shows you a plan of pages and
   waits for your approval, then writes each page as a draft in `wiki/candidates/`.
4. Read the drafts, then promote the ones you accept. Promoting asks at your terminal:
   ```sh
   wiki/typlore/scripts/candidates.sh wiki list      # new or changed drafts, with titles
   wiki/typlore/scripts/candidates.sh wiki promote   # move them all into wiki/pages/
   ```
5. Build it and open it. The site works from disk, without a server:
   ```sh
   wiki/typlore/scripts/build.sh wiki -y   # check every citation, then write wiki/dist and its PDF
   open wiki/dist/index.html               # xdg-open on Linux
   ```

Anyone who clones your repository runs `git submodule update --init` to get typlore.
To publish the wiki at `https://<owner>.github.io/<repository>/`, follow
[`skill/references/publishing.md`](skill/references/publishing.md): one workflow file
and one setting on GitHub.

## Audience layers

| Layer | Reader | Example question |
|---|---|---|
| **L0 What** | Anyone | What does this project do? |
| **L1 Concepts** | Engineer new to the domain | Why do agents on one Mac need to share GitHub's limits? |
| **L2 Architecture** | Contributor | How do agents take turns on GitHub? |
| **L3 Code** | Maintainer | What should an agent do after each exit code? |

## What gets checked

`scripts/check.sh <wiki>` is read-only and ends with `PASS` or `FAIL` (exit 0 or 1,
also for a usage mistake). It reads the repo without writing to it: no index refresh,
no fsmonitor daemon, and no download in a partial clone.

| Check | Result if it fails |
|---|---|
| The site builds: every `@page` link and up/down link resolves | FAIL (Typst compile error) |
| Every cited file and line range exists at its pinned commit | FAIL |
| Every page and citation is pinned to a full commit SHA, not a branch or tag | FAIL |
| Cited paths and a page's `sources:` are repo paths, written one way: no leading `/`, no `.` or `..` parts (read as paths, never as git patterns) | FAIL |
| Every cited file gets its own page in the site: no two differ only in letter case, and no name is too long | FAIL |
| A page's sources changed since its commit (the page is stale) | WARN |
| A page cites a file with uncommitted changes | WARN |
| A page cites nothing, or a page below L0 has no `up:` link | WARN |
| No L0 page shows the project in use with an `example` (what goes in, what comes out) | WARN |
| A label or box in a diagram collides with another, crosses a phase outline, or sticks out of the drawing | WARN |
| A path in a page's `sources:` doesn't exist at its commit | WARN |
| A reviewed claim was judged unsupported by its cited lines | FAIL |
| A claim was judged partly supported, or was not reviewed since it changed | WARN |

`--strict` turns warnings into failures. `scripts/build.sh <wiki>` runs the same
check and writes `dist/` only when it passes.

The checker proves a citation *exists*. Whether the cited lines support the
sentence is a judgment, so it is reviewed, not computed:

```sh
scripts/review.sh <wiki> pending     # every unreviewed claim beside its cited lines
scripts/review.sh <wiki> apply verdicts.json   # record supported / partial / unsupported
scripts/review.sh <wiki>             # summary; ends PASS or FAIL
```

Verdicts are kept in `<wiki>/reviews.json`. Each belongs to one claim and its
cited lines, so editing the sentence or the code sends that claim back to
review. A wiki with no `reviews.json` is reported as not reviewed, without
warnings. See `skill/SKILL.md`, section Review.

## A summary for your README

`scripts/readme.sh <wiki>` checks the wiki, and when it passes writes `<wiki>/readme-summary.md`
in GitHub's usual README order: name and description, Overview, Example, Documentation.
All of it comes from the built wiki. `--citations` turns its citations into footnotes,
`--out FILE` writes elsewhere, and `site_url` in `typlore.toml` links the page list to
the published site. It never overwrites a file it did not write.

## Layout

```
skill/      SKILL.md and its references: the workflow an agent follows;
            templates/github-pages.yml: the workflow that publishes a wiki
src/        typlore.typ (page template), typlore.css, typlore-base.css,
            typlore.js (citation toggle, previews, walkthroughs and Play, node code),
            typlore-diagram.typ (diagram kit),
            typlore-search.js (search box),
            typlore/ (the Python package: checker, builder and review tools):
              run.py (the check run, on any host, and its command line),
              build.py (the build: its plan, the question at the terminal, the check, the site),
              command.py (what every command shares: it ends with PASS or FAIL, whatever happens,
              and asks only at the terminal),
              hosts.py (the host seam, bundle mode's adapter and finish step, install_site),
              findings.py (findings, worst first, and the PASS or FAIL rule),
              cites.py (the wiki's citations: which can be checked, their numbers, the cited files),
              check.py (the check's rules), git.py (reads the repo, never writes),
              typst.py (compiles and queries the wiki), config.py (typlore.toml),
              sources.py (source pages), search.py (the search index),
              layout.py (labels and boxes that collide in a diagram),
              built_page.py (reads a built page: its tree, the shared names, its drawings),
              review.py (the claim review's command line), review_items.py (the claims it judges,
              and their ids), claims.py (the claim text on a built page),
              verdicts.py (the recorded verdicts, and what the check reports), present.py (a claim beside its lines),
              candidates.py (drafts in candidates/ and the owner's promote),
              readme.py (the README summary: its sections and its command line),
              markdown.py (a built page's HTML as GitHub Markdown, and its footnotes)
scripts/    build.sh, check.sh, review.sh, candidates.sh, readme.sh (bundle mode);
            _uv.sh, which they source to run typlore through uv
pyproject.toml, uv.lock, .python-version   the uv project: typlore's Python package and its pins
tests/      unit tests (git mocked) and integration tests (real git and typst)
```

## Why Typst

- **Pages are source files in git.** The HTML site is build output.
- **Mistakes fail the build.** A link to a page that doesn't exist is a compile error.
- **Pages carry queryable metadata.** `typst query` reads each page's layer,
  sources and commit, which is how the checker finds citations and stale pages.

Requires Typst 0.15.1 and [uv](https://docs.astral.sh/uv/). Bundle export is
experimental in Typst 0.15, so pin the version. The scripts run typlore's Python
code with `uv run`, which installs the Python in `.python-version` (3.11+ works)
and the dependencies `uv.lock` pins, into `.venv` beside `scripts/`.
`uv tool install --editable .` puts the same commands on your PATH:
`typlore-check`, `typlore-build`, `typlore-review`, `typlore-candidates` and `typlore-readme`.

## Tests

```sh
uv run pytest                          # the whole suite, in parallel (about 4x faster)
cd tests && uv run python -m unittest  # the same tests, one at a time
shellcheck scripts/*.sh
```

## License

[Apache-2.0](LICENSE). It covers typlore itself, including the `typlore.css`, `typlore.js`
and `typlore-search.js` that every build copies into a site, each with its licence line on
top. The pages you write, and the wiki built from them, are yours. A copy of typlore inside
your repository (rather than a submodule) keeps the `LICENSE` file beside it.

## Credits

- Explainer page style adapted from [archify](https://github.com/tt-a1i/archify) (Apache-2.0).
- Wiki workflow from [Karpathy's LLM Wiki idea](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)
  and [Astro-Han/karpathy-llm-wiki](https://github.com/Astro-Han/karpathy-llm-wiki) (MIT).
