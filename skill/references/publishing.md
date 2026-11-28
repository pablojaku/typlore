# Publishing: a wiki beside its package on GitHub Pages

The wiki lives in the repository it documents and is published as that
repository's project site: `https://<owner>.github.io/<repository>/`. Every
push to `main` rebuilds it. A pull request runs the same check and build, and
deploys nothing.

This applies to wikis built in bundle mode (`scripts/build.sh`). Their pages
use only relative links, so the site works under `/<repository>/`, under a
custom domain, or opened from disk.

## Layout in the package repository

```
<repository>/
  wiki/
    typlore.toml       repo = "..", typst_root = "."
    wiki.typ           #import "typlore/src/typlore.typ": *
    pages/<slug>.typ   #import "../typlore/src/typlore.typ": *
    log.md, reviews.json
    typlore/           typlore itself: a git submodule, or a copy
    dist/              build output: add wiki/dist/ to .gitignore
    candidates/        drafts waiting for review; add wiki/candidates/preview/ to .gitignore
  .github/workflows/wiki.yml
```

`wiki/typlore.toml`:

```toml
name = "<project>"
repo = ".."                 # the documented repo is the one this wiki sits in
typst_root = "."            # wiki/ holds both the pages and typlore
repo_url = "https://github.com/<owner>/<repository>"   # citation clicks open GitHub at the pinned commit
```

## Set it up

1. Put typlore at `wiki/typlore`. As a submodule, pinned to one commit:
   `git submodule add <typlore repository URL> wiki/typlore`. Without a
   typlore repository on GitHub, copy typlore's `src/` and `scripts/` folders
   and its `pyproject.toml`, `uv.lock`, `.python-version` and `LICENSE` into
   `wiki/typlore/` and commit them. typlore is Apache-2.0, which asks that
   every copy keeps the `LICENSE` file. The scripts run typlore through
   [uv](https://docs.astral.sh/uv/), which must be installed.
2. Create the wiki in `wiki/` (SKILL.md, sections Init and Build) with the
   `typlore.toml` above. Build it locally: `wiki/typlore/scripts/build.sh wiki`.
3. Copy `skill/templates/github-pages.yml` to `.github/workflows/wiki.yml`.
   Change `branches: [main]` if the default branch has another name.
4. On GitHub: Settings > Pages > Build and deployment > Source: **GitHub
   Actions**. This is the only step done in the browser.
5. Commit and push. The Actions tab shows the run; its `deploy` job prints the
   site's address. Put that address in the repository's About box and README.

Ask the user before steps 4 and 5: they publish the wiki to the internet.

## What the workflow does

| Step | Why |
|---|---|
| Checkout with `fetch-depth: 0` | Pages cite pinned commits. The checker reads those commits, so it needs the history |
| Checkout with `submodules: true` | Fetches typlore when `wiki/typlore` is a submodule |
| Install Typst 0.15.1 | Pinned, because bundle export is experimental |
| Install uv 0.13.9 | typlore's scripts run its Python code through `uv run`, which sets up the pinned Python and the locked dependencies |
| `wiki/typlore/scripts/build.sh wiki -y` | Check, then build. A broken link, a missing citation or an unsupported claim fails the run, and nothing is deployed |
| Upload `wiki/dist`, deploy | GitHub serves the folder as the project site |

The PDF is part of the site: the build writes `wiki/dist/<name>-wiki.pdf` (from
`name` in `typlore.toml`), every page's sidebar links to it, and the deploy
publishes it at `https://<owner>.github.io/<repository>/<name>-wiki.pdf`. With
`repo_url` set, its citations open GitHub at the pinned commit too; without it,
a citation jumps to the page's source list inside the PDF.

Stale pages and unreviewed claims warn but do not block a deploy. Add
`--strict` to the build line to make them block it.

## Limits

- **Public by default.** A Pages site is public. With GitHub Free the
  repository must be public too. Check the account's plan before publishing a
  private repository's wiki.
- **Dot-files are dropped.** The Pages upload leaves out every file and folder
  whose name starts with a dot, and always `.github`. typlore writes a cited
  `.github/workflows/ci.yml` to `source/<commit>/_.github/...` for that reason.
  Don't add your own dot-files to `wiki/dist`.
- **Size.** A published site may be at most 1 GB. `dist/source/` holds one copy
  of every cited file per cited commit, which stays small.

## Any other static host

`wiki/dist` is a plain folder of HTML, CSS and JavaScript. Upload it anywhere
that serves static files. Nothing in it needs a server.
