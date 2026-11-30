# Page authoring

## Who each layer is for

| Layer | Reader | Belongs | Doesn't belong |
|---|---|---|---|
| **L0 What** | Anyone, including non-engineers | What it does, who it's for, what goes in and what comes out, a real example of it in use, what exists today, a simple picture | Config keys, unexplained acronyms, commands except in an example |
| **L1 Concepts** | An engineer new to the domain | One idea: what it is, the problem it solves, where it shows up in this project | Step-by-step internals, code paths |
| **L2 Architecture** | A contributor | Components, data flow, decisions and their reasons, trade-offs | Line-by-line code walkthroughs |
| **L3 Code** | A maintainer | Packages, entry points, types, settings, with line-level citations | Repeating the "why" from L2; link to it |

Write each page so its reader can stop there. Point deeper readers to the next
layer with `down:`, and point back with `up:`.

## Present the project

A wiki presents the project, not only its code. Before any page explains how the
code works, the wiki shows:

1. **What it is for:** the problem it solves and who it helps.
2. **What goes in:** commands, files, settings, requests or data a user gives it.
3. **What comes out:** files, reports, responses, screens or exit codes.
4. **A real example of it in use:** an `example`, the input beside the output it
   produces, copied from committed files (the README, `examples/`, test fixtures,
   sample configs) and cited like any claim.

The code is one part of the project, covered at L2 and L3. Put at least one `example`
on an L0 page: Check warns when no L0 page has one. If the repo commits no real input
or output, say that on the page rather than inventing one.

## Page structure

1. **Title:** the reader's question, as they'd ask it. "How does a packet
   become a van?", not "Packet processing".
2. **Answer** (`answer`): the first sentence is the direct conclusion. Then a
   flat list of up to four reasons. Then a `scope:` saying when the answer holds.
   A reason may name in one line what a panel then shows in full.
3. **Panels** (`panel`): two to five. Each answers one follow-up question and
   is titled with that question. Stop when nothing is left to support.
4. **Navigation and sources** come from `up:`, `down:` and the citations.

## Choose the form by the shape of the information

| Shape | Form |
|---|---|
| What a user gives the project and what they get back | An `example`: the input beside the output, each cited |
| Things that pass something along in order | A `walkthrough`: the flow diagram with numbered steps beside it, each step lighting its node or route |
| Two or three outcomes of the same flow (hit or miss, allowed or refused) | A `compare`: the same diagram once per case, each with its own path lit |
| Parts of a system and how they connect | A `diagram-figure`, or a table of part, role and talks-to |
| Who sends what to whom, in order (a request and its replies) | A `sequence-figure`: participants across the top, numbered messages down, each explained under it |
| What happened when: releases, decisions, a history | A `timeline`: dated events as a list, each with a title and a cited body |
| Options compared on several points | A table, one row per point |
| Ordered actions or checks | A numbered list (`+ item`) |
| A caveat, open question or unbuilt part | `callout(kind: "warning" \| "note" \| "planned")` |
| A command or config excerpt | A raw block: ` ```sh ... ``` ` |

### Should this be a diagram?

Before drawing, ask: would a reader learn more from this picture than from a
short paragraph? A diagram earns its place when something moves between parts,
when parts connect in more than a straight line, or when one flow splits into
outcomes. Otherwise use the form that fits:

| Tempting to draw | Use instead |
|---|---|
| A list of things, even with arrows between them | A table or a list |
| Before and after, or two options side by side | A table, one row per point |
| One box, or two boxes and one arrow | A sentence |
| Steps in a fixed order, with no branch and no parts | A numbered list |
| The same facts as a table on the same page | Keep one of them |

Diagram limits:

- **Nodes:** aim for six. Nine is the ceiling; past that, group nodes with
  phases or split the diagram in two.
- **Labels:** at most two lines of four words each. `\` in a label starts the
  second line. Use the same terms as the text.
- **Paper too.** The build prints every page into the wiki's PDF. Write captions and text
  that still read there: no "press Play", "hover" or "click". A walkthrough prints its
  diagram once with the steps listed under it; HTML written on a page with `html.elem`
  has no print version, and the build names each place it left out.
- **No second description.** A walkthrough's steps and a comparison's cases
  are the description of the diagram, so don't also retell the flow in a
  paragraph. Text after a diagram adds only a reason, a number or an exception.
- **Room.** Check warns when a label or box collides with another, crosses a
  phase outline, or sticks out of the drawing, and names the parts involved
  (`node fetch`, `edge fetch → cache`, `phase Prepare`). Widen `spacing:` (the
  gaps between columns and rows) or shorten the label. An edge label needs a gap
  wider than itself, and 12pt more on each side where the edge leaves a phase.

### Diagrams (`src/typlore-diagram.typ`)

Describe the diagram as data with `flow(nodes:, edges:)`, then show it with
`diagram-figure` (still), `walkthrough` (with steps) or `compare` (once per case).
Don't hand-style fletcher: the kit sets the font, colours, dark mode and legend,
and checks the ids.

- **Kind = meaning.** Every node has a kind, and its colour comes from the kind:
  `actor` (agent or person), `component`, `store` (stored state), `external`
  (another system), `decision` (drawn as a diamond; end its label with `?`),
  `stop` (error or exit), `note`. Never pick a kind for its colour.
- **Labels are plain text** in the kit's own colour: no emoji, no `text(fill: ...)`,
  no coloured boxes. A walkthrough lights a node by the colours the kit gave it, so
  anything drawn in another colour stays dim while that node's step is lit.
- **Edges**: `("a", "b")` or `("a", "b", [label])`, one or two words per label.
  `(from:, to:, dashed: true)` for waits, retries and other secondary paths;
  `marks: "-"` for membership rather than flow.
- **Steps** point at what they explain: `node: "id"`, `nodes: ("a", "b")`, or
  `route: ("a", "b", "c")` along existing edges. Title each step with the label
  of the node it points at; the body says what happens there, with its citation.
  An unknown id or a route without its edge fails the build. A step that
  branches takes `routes: (("a", "b"), ("a", "c"))`. A walkthrough with two or
  more steps gets a Play button that shows each step in turn.
- **Cases** (`compare`) use the same `node:`, `nodes:`, `route:` or `routes:`,
  plus a `title` and a `body`. Each case states what differs, with its citation.
  Define the flow once with `#let` and reuse it, so only the lit part changes.
- **Phases** group the nodes of one stage in a labelled box:
  `phases: ((label: [Before the call], nodes: ("guard", "queue")),)`. Use them
  when a process has five or more steps. A phase's nodes must sit next to each
  other, and a node belongs to one phase. A walkthrough groups its steps under
  the phase of the node each step starts at, so order the steps phase by phase.
  `at: "bottom"` moves a phase's label to the bottom edge when the top is crowded.
- **Code behind a node**: `src: ("path", (first, last))` on a node names the
  function or block the node stands for. A click on the node shows those lines.
  It is a citation like any other: numbered, listed under Sources, and checked.
  Give it to nodes that are one function or block at L2 and L3; leave it off
  people, outside systems and anything spread across files.
- Lay nodes out on a grid with `pos: (x, y)`, main path left to right. A diagram
  four or more columns wide gets its steps below it; a narrower one beside it.
- **Labels are read aloud.** A screen reader can't read the drawing, so the kit
  writes a hidden text version of every diagram: each box with its kind and
  phase, each connection ("Agent to ghr: call"), and what each step or case
  highlights. Labels must make sense on their own: words, not symbols or
  abbreviations that only the drawing explains.

## Writing

- Short sentences, under about 25 words. Common words. Active voice with a named actor.
- One claim per sentence. Don't restate what a table or diagram already shows;
  add its reason or exception.
- One term per thing, across the title, text, tables and diagram labels.
- Numbers keep their units and exact source form.
- Mark planned work as planned. Never describe it as built.
- Link the first mention of a concept that has its own page: `@<slug>`.

## Typst API (`src/typlore.typ`)

| Call | Use |
|---|---|
| `wiki-page(slug:, title:, layer:, commit:, summary:, sources: (), up: none, down: ())[...]` | The page. `commit` is a full SHA. `summary` is one line for the index. `up`/`down` take labels: `up: <what-is-x>` |
| `answer(scope: none)[...]` | The direct answer and up to four reasons |
| `panel[Question?][...]` | One follow-up question and its answer |
| `callout(kind: "note" \| "warning" \| "planned", title: none)[...]` | A caveat or unbuilt part |
| `src("path", lines: (start, end))` or `lines: n` | Cite repo lines at the page commit |
| `src-url("https://...", "Title")` | Cite an outside page (not checked; use sparingly) |
| `example(caption: [...])[what goes in][what comes out]` | The project in use: input beside output. Each side shows committed text and cites it |
| `flow(nodes: (id: (pos: (x, y), label: [...], kind: "component")), edges: (("a", "b", [label]),))` | A diagram as data. Optional: `phases:`, `spacing: (x, y)` (default `(17mm, 9mm)`), and `src:` on a node |
| `diagram-figure(flow(...), caption: [...])` | A still diagram with a legend |
| `walkthrough(flow(...), caption: [...], steps: ((node: "id", title: [...], body: [...]),))` | A diagram with numbered steps that light their part |
| `compare(flow(...), caption: [...], cases: ((title: [...], route: ("a", "b"), body: [...]),))` | The same diagram once per case, each with its own part lit |
| `sequence-figure(sequence(participants: (id: (label: [...], kind: "actor"),), messages: (("a", "b", [label]), (from: "b", to: "a", label: [...], reply: true, body: [...]))), caption: [...])` | Messages between participants, in order. A message to itself loops back; a reply is dashed; a body is listed under the drawing with the arrow's number |
| `timeline(caption: [...], events: ((at: [v1.0], title: [...], body: [...], kind: "store"),))` | Events in the order given, as text: `at` is shown on the line, `kind` (optional) colours the dot |
| `concept-figure(caption: [...])[content]` | Anything else drawn by hand (no theming or steps; the check reads only its text) |
| `@slug` | Link to another page; renders as its title |

## Page template

```typst
#import "../typlore/src/typlore.typ": *   // from wiki/pages/, with typlore at wiki/typlore

#wiki-page(
  slug: "packet-to-van",
  title: "How does a network packet become a van?",
  layer: "L1",
  commit: "<full sha>",
  summary: "From a Hubble flow to a van on a road.",
  up: <what-is-x>,
  down: (<how-x-aggregates>,),
)[
  #answer(scope: [Local lab, at the page commit])[
    The direct conclusion.#src("README.md", lines: (3, 4))

    - Reason one.#src("docs/decisions/0002.md", lines: (19, 21))
    - Reason two.
  ]

  #panel[What happens between the packet and the screen?][
    #walkthrough(
      flow(
        nodes: (
          pod: (pos: (0, 0), label: [Pod], kind: "component"),
          cilium: (pos: (1, 0), label: [Cilium], kind: "component"),
          relay: (pos: (2, 0), label: [Hubble Relay], kind: "external"),
        ),
        edges: (("pod", "cilium", [packet]), ("cilium", "relay", [flow])),
      ),
      caption: [From packet to van],
      steps: (
        (node: "pod", title: [Pod], body: [Step one, with its citation.]),
        (route: ("cilium", "relay"), title: [Hubble Relay], body: [Step two.]),
      ),
    )
  ]
]
```

## Typst gotchas

- `@`, `#`, `<`, `$` and `*` are markup. Escape them in prose (`\@`, `\#`) or use
  raw text: `` `user@host` ``.
- Put file paths, commands and settings in backticks.
- A list inside `answer` needs a blank line before it.
- An array of one item needs a trailing comma: `sources: ("go.mod",)`. Without it,
  Typst reads a string, and `wiki-page` refuses it.
- A page link to a slug that doesn't exist fails the build. That's intended.
