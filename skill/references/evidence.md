# Evidence: what to cite and how

## The rule

Every claim a reader can't check alone cites lines of a file **committed** in
the documented repo, at the page's commit. The checker proves each cited file
and line range exists at that commit. The review (SKILL.md, section Review)
judges whether the lines say what the sentence says, one claim at a time.
Because a commit never changes, a verified page stays verified until its
sources change, and then Check marks it stale.

## Freeze the source first

- Use the full SHA from `git -C <repo> rev-parse HEAD` as the page `commit`.
  `src(..., commit:)` also takes a full SHA only: a branch or tag name moves, so
  the build refuses it.
- Write a cited path the way `git ls-files` prints it: `src/a.py`, never `./src/a.py`
  or `src/../src/a.py`. The build refuses a leading `/`, `.` or `..` parts and
  empty parts.
- Never cite the working tree. If `git status --short` lists a path you need,
  don't cite it. Defer the topic, log it, and ask the user to commit it.
- Read with line numbers at the commit, not from the working tree:
  `git -C <repo> show <sha>:<path> | nl -ba`. Copy start and end lines from
  that output.
- With the SHA in a shell variable, write `git show "${sha}:<path>"`. Without
  the braces, zsh treats `:p...` as a modifier of `$sha`: the command fails, or
  prints the whole commit instead of the file.

## What needs a citation

| Claim | Cite |
|---|---|
| What the code or a script does | The lines that do it |
| A number, version, limit or price | The line that states it, copied exactly |
| A name: service, flag, file, setting | Where it is defined |
| A decision and its reason | The decision record or comment |
| Built or planned | The status line, roadmap or code that shows it |

These need no citation: what the reader should do next, and a plain-words
definition of a general term on an L0 or L1 page. If an L1 page needs an outside
fact the repo doesn't state, use `src-url` sparingly. Never use an outside
source for a claim about this project.

## How to cite

- Cite the smallest range that supports the claim, usually under 15 lines.
  Use one `src` per claim; a sentence may carry two.
- The reviewer sees the text between this marker and the one before it, beside
  the cited lines. Write each cited sentence so it can be judged that way:
  every number, name and step in it should be in the lines you cite.
- When a claim needs two places, such as a constant and the code that uses
  it, put the markers side by side with nothing between them:
  `...deleted after 5 s.#src("core.py", lines: (175, 192)) #src("core.py", lines: 41)`.
  The review judges them together as one claim.
- A marker on a line of its own, after a table or a list, claims all of it.
- Put the marker right after the claim it supports, before the full stop of
  that clause: `Cilium replaces kube-proxy.#src("config/kind/tycoon.yaml", lines: (10, 12))`
- Copy numbers exactly as written: if the source says `~$73/month`, write
  `~$73/month`.
- A derived number shows its parts, and each part is cited:
  "20 tries, 0.5 s apart: up to 10 s".
- When a value is unknown, say so in the sentence instead of guessing.

## Which source is the authority

- **Code and configuration** decide what the system does.
- **Decision records, READMEs and comments** decide intent and reasons.
- If they disagree, write what the code does, cite both, and flag the gap in a
  `callout(kind: "warning")`.
- Anything not built yet is planned. Put it in `callout(kind: "planned")` or
  say "planned" in the sentence, and cite the roadmap line.

## When the wiki can't be grounded yet

Write fewer pages. A page with an uncited claim is worse than a missing page,
because readers trust it. Log what's missing and why.
