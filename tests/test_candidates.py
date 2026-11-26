"""Tests for the review gate (src/typlore/candidates.py, scripts/candidates.sh)."""

import os
import pty
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, make_repo, make_wiki, page
from test_scripts import script
from typlore.candidates import add_include

README = "one\ntwo\nthree\n"


def at_terminal(*args: str, answer: str) -> tuple[int, str]:
    """Run scripts/candidates.sh with a terminal, as the owner would, and answer its question."""
    pid, fd = pty.fork()
    if pid == 0:
        try:
            os.execvp("bash", ["bash", str(ROOT / "scripts" / "candidates.sh"), *args])
        finally:
            os._exit(127)
    out = b""
    asked = False
    while True:
        try:
            chunk = os.read(fd, 1024)
        except OSError:  # the child closed the terminal
            break
        if not chunk:
            break
        out += chunk
        if not asked and b"[y/N]" in out:
            os.write(fd, answer.encode() + b"\n")
            asked = True
    _, status = os.waitpid(pid, 0)
    os.close(fd)
    return os.waitstatus_to_exitcode(status), out.decode().replace("\r", "")


class Gate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        project = Path(self.tmp.name)
        self.sha = make_repo(project / "repo", {"README.md": README})
        intro = page("intro", self.sha, body='The first claim.#src("README.md", lines: 1)')
        self.wiki = make_wiki(project, project / "repo", {"intro": intro})
        (self.wiki / "log.md").write_text("# demo wiki log\n")
        drafts = self.wiki / "candidates"
        drafts.mkdir()
        (drafts / "intro.typ").write_text((self.wiki / "pages" / "intro.typ").read_text()
                                          .replace("The first claim.", "The first claim, rewritten."))
        (drafts / "deep.typ").write_text('#import "../../src/typlore.typ": *\n' + page(
            "deep", self.sha, layer="L1", up="<intro>", body='A deeper claim.#src("README.md", lines: 2)'))
        self.entry = (self.wiki / "wiki.typ").read_text()

    def tearDown(self):
        self.tmp.cleanup()

    def test_list_says_which_drafts_are_new_and_which_change_a_page(self):
        result = script("candidates.sh", str(self.wiki))
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("deep (L1): Page deep. new page", result.stdout)
        self.assertIn("intro (L0): Page intro. changes pages/intro.typ (+1 -1 lines)", result.stdout)
        self.assertEqual(result.stdout.splitlines()[-1], "PASS (2 drafts)")

    def test_diff_shows_a_draft_against_its_page(self):
        result = script("candidates.sh", str(self.wiki), "diff", "intro")
        self.assertIn("+  The first claim, rewritten.", result.stdout)
        self.assertIn("-  The first claim.", result.stdout)

    def test_check_builds_the_wiki_with_the_drafts_and_writes_a_preview_only(self):
        result = script("candidates.sh", str(self.wiki), "check")
        self.assertEqual(result.returncode, 0, result.stdout)
        preview = self.wiki / "candidates" / "preview"
        self.assertIn("The first claim, rewritten.", (preview / "intro.html").read_text())
        self.assertIn("A deeper claim.", (preview / "deep.html").read_text())
        self.assertIn("PASS (2 pages, 2 citations", result.stdout)
        self.assertFalse((self.wiki / "dist").exists())                  # the wiki's own site: untouched
        self.assertEqual((self.wiki / "wiki.typ").read_text(), self.entry)
        self.assertEqual(sorted(p.name for p in self.wiki.iterdir() if p.name.startswith(".")), [])

    def test_check_fails_a_draft_whose_citation_is_wrong(self):
        deep = self.wiki / "candidates" / "deep.typ"
        deep.write_text(deep.read_text().replace("lines: 2)", "lines: 9)"))
        result = script("candidates.sh", str(self.wiki), "check")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("deep", result.stdout)
        self.assertEqual(result.stdout.splitlines()[-1].split(" ")[0], "FAIL")

    def test_an_agent_cannot_promote_its_own_drafts(self):
        result = script("candidates.sh", str(self.wiki), "promote")   # no terminal, like an agent's shell
        self.assertEqual(result.returncode, 1)
        self.assertIn("asks the wiki's owner at a terminal", result.stdout)
        self.assertTrue((self.wiki / "candidates" / "deep.typ").is_file())
        self.assertFalse((self.wiki / "pages" / "deep.typ").exists())

    def test_the_owner_promotes_drafts_into_pages_and_the_wiki_checks(self):
        code, out = at_terminal(str(self.wiki), "promote", answer="y")
        self.assertEqual(code, 0, out)
        self.assertIn("The first claim, rewritten.", (self.wiki / "pages" / "intro.typ").read_text())
        self.assertTrue((self.wiki / "pages" / "deep.typ").is_file())
        self.assertEqual(list((self.wiki / "candidates").glob("*.typ")), [])
        self.assertIn('#include "pages/intro.typ"\n#include "pages/deep.typ"', (self.wiki / "wiki.typ").read_text())
        self.assertIn("promote | 2 drafts\n- deep (new)\n- intro (changed)", (self.wiki / "log.md").read_text())
        self.assertEqual(script("check.sh", str(self.wiki)).returncode, 0)

    def test_the_owner_can_say_no_and_nothing_changes(self):
        code, out = at_terminal(str(self.wiki), "promote", "deep", answer="n")
        self.assertEqual(code, 1)
        self.assertIn("FAIL: not promoted; nothing changed", out)
        self.assertEqual((self.wiki / "wiki.typ").read_text(), self.entry)
        self.assertFalse((self.wiki / "pages" / "deep.typ").exists())

    def test_the_owner_drops_a_rejected_draft(self):
        code, out = at_terminal(str(self.wiki), "drop", "deep", answer="y")
        self.assertEqual(code, 0, out)
        self.assertFalse((self.wiki / "candidates" / "deep.typ").exists())
        self.assertIn("drop | 1 drafts\n- deep", (self.wiki / "log.md").read_text())

    def test_a_draft_named_unlike_its_slug_fails(self):
        (self.wiki / "candidates" / "deep.typ").rename(self.wiki / "candidates" / "other.typ")
        result = script("candidates.sh", str(self.wiki))
        self.assertEqual(result.returncode, 1)
        self.assertIn("candidates/other.typ is a page with slug 'deep'; name the file deep.typ", result.stdout)

    def test_a_draft_that_is_not_utf8_ends_with_fail_not_a_traceback(self):
        (self.wiki / "candidates" / "broken.typ").write_bytes(b"\xff\xfe not text")
        result = script("candidates.sh", str(self.wiki))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("UnicodeDecodeError", result.stdout)
        self.assertEqual(result.stdout.splitlines()[-1], "FAIL")
        self.assertNotIn("Traceback", result.stderr)

    def test_the_wiki_check_notes_drafts_that_are_not_in_it(self):
        result = script("check.sh", str(self.wiki))
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("note: 2 draft pages in candidates/ are not part of this run", result.stdout)


class Includes(unittest.TestCase):
    ENTRY = '#show: wiki\n#include "pages/a.typ"\n#include "pages/b.typ"\n#include "pages/c.typ"\n'
    LAYERS = {"a": "L0", "b": "L1", "c": "L2"}

    def test_a_new_page_goes_after_the_last_page_of_its_layer(self):
        self.assertEqual(add_include(self.ENTRY, "pages", "x", self.LAYERS | {"x": "L1"}),
                         '#show: wiki\n#include "pages/a.typ"\n#include "pages/b.typ"\n#include "pages/x.typ"\n'
                         '#include "pages/c.typ"\n')

    def test_a_page_shallower_than_all_goes_first_and_one_deeper_goes_last(self):
        layers = self.LAYERS | {"x": "L0", "y": "L3"}
        self.assertTrue(add_include(self.ENTRY.replace("pages/a", "pages/b0"), "pages", "x",
                                    layers | {"b0": "L1"}).startswith('#show: wiki\n#include "pages/x.typ"\n'))
        self.assertTrue(add_include(self.ENTRY, "pages", "y", layers).endswith('#include "pages/y.typ"\n'))


if __name__ == "__main__":
    unittest.main()
