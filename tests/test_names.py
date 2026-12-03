"""The class and attribute names that Typst writes and Python, JS and CSS read (the contract
between src/typlore.typ, the diagram kit's files, src/typlore.js, src/typlore.css and
src/typlore/built_page.py, the one module that reads a built page). A rename that misses one
file fails here, not silently in a page: a node's code link would stop opening, a diagram's
text version would leak into claims, or search would lose its sections."""

import re
import unittest

from helpers import ROOT
from typlore import built_page

SRC = ROOT / "src"

# name -> the files that must all use it (the writer first)
CONTRACT = {
    built_page.CITE_MARKER: ("typlore.typ", "typlore.js", "typlore.css"),
    built_page.NODE_SOURCE: ("typlore.typ", "typlore.js"),
    built_page.SOURCES: ("typlore.typ", "typlore.css"),
    built_page.NODE_SOURCES: ("typlore-diagram.typ", "typlore.css"),
    built_page.TEXT_VERSION: ("typlore-diagram.typ", "typlore.js", "typlore.css"),
    built_page.DIAGRAM: ("typlore-diagram.typ", "typlore.js", "typlore.css"),
    "data-tl-keys": ("typlore.typ", "typlore.js"),   # a node link's colour keys (ADR 0005)
    built_page.KEY_MAP: ("typlore-keys.typ",),            # a drawing's map of its colours, for the layout check
    built_page.DRAWING: ("typlore-keys.typ",),            # a kit drawing: the element that carries the map
    built_page.MESSAGE: ("typlore-sequence.typ", "typlore.css"),
    built_page.TIMELINE_EVENT: ("typlore-timeline.typ", "typlore.css"),
    built_page.TIMELINE_AT: ("typlore-timeline.typ", "typlore.css"),
    built_page.STEP: ("typlore-diagram.typ", "typlore.js", "typlore.css"),
    built_page.PANEL: ("typlore.typ", "typlore.css"),
    built_page.CALLOUT: ("typlore.typ", "typlore.css"),
    built_page.CALLOUT_TITLE: ("typlore.typ", "typlore.css"),
    built_page.ANSWER: ("typlore.typ", "typlore.css"),
    built_page.SCOPE: ("typlore.typ", "typlore.css"),
    built_page.EXAMPLE: ("typlore.typ", "typlore.css"),
    built_page.EXAMPLE_SIDE: ("typlore.typ", "typlore.css"),
    built_page.EXAMPLE_LABEL: ("typlore.typ", "typlore.css"),
    built_page.SITE: ("typlore.typ", "typlore.css", "typlore-base.css"),
}


def code(file: str) -> str:
    """A source file without its comments: a name left only in a comment is not a use of it."""
    text = (SRC / file).read_text(encoding="utf-8")
    return re.sub(r"/\*.*?\*/|(?<!:)//[^\n]*", "", text, flags=re.S)   # "://" is inside a URL


class SharedNames(unittest.TestCase):
    def test_every_file_in_the_contract_uses_the_same_name(self):
        missing = []
        for name, files in CONTRACT.items():
            word = re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])")
            missing += [f"{name} in {f}" for f in files if not word.search(code(f))]
        self.assertEqual(missing, [])

    def test_every_name_the_reader_reads_is_in_the_contract(self):
        names = {value for name, value in vars(built_page).items() if name.isupper() and isinstance(value, str)}
        self.assertEqual(names - set(CONTRACT), set())

    def test_only_the_colour_keys_write_a_drawing_and_its_map(self):
        # a second writer would paint keys that colour-keys never checked for collisions (ADR 0005)
        writers = {f.name for f in SRC.glob("*.typ") for name in (built_page.DRAWING, built_page.KEY_MAP)
                   if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", code(f.name))}
        self.assertEqual(writers, {"typlore-keys.typ"})


if __name__ == "__main__":
    unittest.main()
