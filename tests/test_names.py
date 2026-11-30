"""The class and attribute names that Typst writes and Python, JS and CSS read (the contract
between src/typlore.typ, src/typlore-diagram.typ, src/typlore-keys.typ, src/typlore.js,
src/typlore.css, src/typlore/claims.py, which search.py also reads, and src/typlore/layout.py). A rename that misses one file fails here,
not silently in a page: a node's code link would stop opening, a diagram's text version
would leak into claims, or search would lose its sections."""

import re
import unittest

from helpers import ROOT
from typlore import claims, layout

SRC = ROOT / "src"

# name -> the files that must all use it (the writer first)
CONTRACT = {
    claims.CITE_MARKER: ("typlore.typ", "typlore.js", "typlore.css"),
    claims.NODE_SOURCE: ("typlore.typ", "typlore.js"),
    claims.SOURCES: ("typlore.typ", "typlore.css"),
    claims.NODE_SOURCES: ("typlore-diagram.typ", "typlore.css"),
    claims.TEXT_VERSION: ("typlore-diagram.typ", "typlore.js", "typlore.css"),
    claims.DIAGRAM: ("typlore-diagram.typ", "typlore.js", "typlore.css"),
    "data-tl-keys": ("typlore.typ", "typlore.js"),   # a node link's colour keys (ADR 0005)
    layout.KEY_MAP: ("typlore-keys.typ",),            # a drawing's map of its colours, for the layout check
    claims.MESSAGE: ("typlore-sequence.typ", "typlore.css"),
    claims.TIMELINE_EVENT: ("typlore-timeline.typ", "typlore.css"),
    claims.TIMELINE_AT: ("typlore-timeline.typ", "typlore.css"),
    claims.STEP: ("typlore-diagram.typ", "typlore.js", "typlore.css"),
    claims.PANEL: ("typlore.typ", "typlore.css"),
    claims.CALLOUT: ("typlore.typ", "typlore.css"),
    claims.CALLOUT_TITLE: ("typlore.typ", "typlore.css"),
    claims.ANSWER: ("typlore.typ", "typlore.css"),
    claims.SCOPE: ("typlore.typ", "typlore.css"),
    claims.EXAMPLE: ("typlore.typ", "typlore.css"),
    claims.EXAMPLE_SIDE: ("typlore.typ", "typlore.css"),
    claims.EXAMPLE_LABEL: ("typlore.typ", "typlore.css"),
    claims.SITE: ("typlore.typ", "typlore.css", "typlore-base.css"),
}


class SharedNames(unittest.TestCase):
    def test_every_file_in_the_contract_uses_the_same_name(self):
        missing = []
        for name, files in CONTRACT.items():
            word = re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])")
            missing += [f"{name} in {f}" for f in files if not word.search((SRC / f).read_text(encoding="utf-8"))]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
