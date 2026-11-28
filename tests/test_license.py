"""typlore is Apache-2.0. Every file the build copies into a wiki's site starts with the
licence's SPDX line, so each site carries the notice the licence asks for (section 4). A new
asset in src/typlore.typ without that line fails here, not unnoticed in someone's site."""

import re
import tomllib
import unittest

from helpers import ROOT

SRC = ROOT / "src"
SPDX = "SPDX-License-Identifier: Apache-2.0"


def shipped():
    """The CSS and JS files src/typlore.typ reads into a site's assets."""
    template = (SRC / "typlore.typ").read_text(encoding="utf-8")
    return sorted(set(re.findall(r'read\("([^"]+\.(?:css|js))"\)', template)))


class Licence(unittest.TestCase):
    def test_the_project_is_apache_2(self):
        self.assertEqual((ROOT / "LICENSE").read_text(encoding="utf-8").split()[:4],
                         ["Apache", "License", "Version", "2.0,"])
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        self.assertEqual(project["license"], "Apache-2.0")

    def test_every_file_a_site_ships_names_the_licence_on_its_first_line(self):
        names = shipped()
        self.assertEqual(names, ["typlore-base.css", "typlore-search.js", "typlore.css", "typlore.js"])
        for name in names:
            with self.subTest(name):
                first = (SRC / name).read_text(encoding="utf-8").splitlines()[0]
                self.assertIn(SPDX, first)


if __name__ == "__main__":
    unittest.main()
