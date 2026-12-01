"""The class and attribute names that Typst writes and Python, JS and CSS read (the contract
between src/typlore.typ, the diagram kit's files, src/typlore.js, src/typlore.css and
src/typlore/built_page.py, the one module that reads a built page). A rename that misses one
file fails here, not silently in a page: a node's code link would stop opening, a diagram's
text version would leak into claims, or search would lose its sections."""

import re
import unittest

from helpers import ROOT
from typlore import built_page, layout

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
    layout.KEY_MAP: ("typlore-keys.typ",),            # a drawing's map of its colours, for the layout check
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


class SharedNames(unittest.TestCase):
    def test_every_file_in_the_contract_uses_the_same_name(self):
        missing = []
        for name, files in CONTRACT.items():
            word = re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])")
            missing += [f"{name} in {f}" for f in files if not word.search((SRC / f).read_text(encoding="utf-8"))]
        self.assertEqual(missing, [])

    def test_every_name_the_reader_reads_is_in_the_contract(self):
        names = {value for name, value in vars(built_page).items() if name.isupper() and isinstance(value, str)}
        self.assertEqual(names - set(CONTRACT), set())


if __name__ == "__main__":
    unittest.main()
