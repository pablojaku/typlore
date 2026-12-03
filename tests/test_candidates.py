import unittest

from helpers import at_terminal, make_repo, make_wiki, page, script, temp_dir
from typlore.candidates import _counts, add_include

README = "one\ntwo\nthree\n"


class Gate(unittest.TestCase):
    def setUp(self):
        self.tmp = temp_dir(self)
        project = self.tmp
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

    def test_list_says_which_drafts_are_new_and_which_change_a_page(self):
        result = script("candidates.sh", str(self.wiki))
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("deep (L1): Page deep. new page", result.stdout)
        self.assertIn("intro (L0): Page intro. changes pages/intro.typ (+1 -1 lines)", result.stdout)
        self.assertEqual(result.stdout.splitlines()[-1], "PASS (2 drafts)")

    def test_diff_shows_a_draft_against_its_page(self):
        call = (self.wiki / "pages" / "intro.typ").read_text().splitlines()[1]
        result = script("candidates.sh", str(self.wiki), "diff", "intro")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stdout.splitlines(), [
            "--- pages/intro.typ",
            "+++ candidates/intro.typ",
            "@@ -1,4 +1,4 @@",
            ' #import "../../src/typlore.typ": *',
            " " + call,
            '-  The first claim.#src("README.md", lines: 1)',
            '+  The first claim, rewritten.#src("README.md", lines: 1)',
            " ]",
            "",
            "PASS (changed page)",
        ])

    def test_diff_shows_a_new_draft_whole_and_says_it_is_a_new_page(self):
        call = (self.wiki / "candidates" / "deep.typ").read_text().splitlines()[1]
        result = script("candidates.sh", str(self.wiki), "diff", "deep")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stdout.splitlines(), [
            "--- pages/deep.typ",
            "+++ candidates/deep.typ",
            "@@ -0,0 +1,4 @@",
            '+#import "../../src/typlore.typ": *',
            "+" + call,
            '+  A deeper claim.#src("README.md", lines: 2)',
            "+]",
            "",
            "PASS (new page)",
        ])

    def test_diff_of_a_draft_that_does_not_exist_fails_and_names_it(self):
        result = script("candidates.sh", str(self.wiki), "diff", "nosuch")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(result.stdout.splitlines(), ["  no draft named nosuch in candidates/", "FAIL"])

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
        self.assertIn(f"  FAIL deep: README.md at {self.sha[:7]}: lines 9-9 run past the end of the file (3 lines)",
                      result.stdout.splitlines())
        self.assertEqual(result.stdout.splitlines()[-1],
                         "FAIL (2 pages, 2 citations, 1 failures, 1 warnings); nothing written")
        self.assertEqual(sorted(p.name for p in self.wiki.iterdir() if p.name.startswith(".")), [])
        self.assertFalse((self.wiki / "candidates" / "preview").exists())

    def test_check_strict_fails_on_a_warning_and_writes_no_preview(self):
        result = script("candidates.sh", str(self.wiki), "check", "--strict")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(result.stdout.splitlines()[-1],
                         "FAIL (2 pages, 2 citations, 0 failures, 1 warnings); nothing written")
        self.assertFalse((self.wiki / "candidates" / "preview").exists())

    def test_check_and_promote_with_no_drafts_pass_and_say_so(self):
        for draft in (self.wiki / "candidates").glob("*.typ"):
            draft.unlink()
        for command in ("check", "promote"):
            with self.subTest(command=command):
                result = script("candidates.sh", str(self.wiki), command)
                self.assertEqual((result.returncode, result.stdout.splitlines()),
                                 (0, ["PASS (no drafts in candidates/)"]))

    def test_an_agent_cannot_promote_its_own_drafts(self):
        result = script("candidates.sh", str(self.wiki), "promote")   # no terminal, like an agent's shell
        self.assertEqual(result.returncode, 1)
        self.assertIn("asks the wiki's owner at a terminal", result.stdout)
        self.assertTrue((self.wiki / "candidates" / "deep.typ").is_file())
        self.assertFalse((self.wiki / "pages" / "deep.typ").exists())

    def test_the_owner_promotes_drafts_into_pages_and_the_wiki_checks(self):
        code, out = at_terminal("candidates.sh", str(self.wiki), "promote", answer="y\n")
        self.assertEqual(code, 0, out)
        self.assertIn("The first claim, rewritten.", (self.wiki / "pages" / "intro.typ").read_text())
        self.assertTrue((self.wiki / "pages" / "deep.typ").is_file())
        self.assertEqual(list((self.wiki / "candidates").glob("*.typ")), [])
        self.assertIn('#include "pages/intro.typ"\n#include "pages/deep.typ"', (self.wiki / "wiki.typ").read_text())
        self.assertIn("promote | 2 drafts\n- deep (new)\n- intro (changed)", (self.wiki / "log.md").read_text())
        self.assertEqual(script("check.sh", str(self.wiki)).returncode, 0)

    def test_the_owner_can_say_no_and_nothing_changes(self):
        code, out = at_terminal("candidates.sh", str(self.wiki), "promote", "deep", answer="n\n")
        self.assertEqual(code, 1)
        self.assertIn("FAIL: not promoted; nothing changed", out)
        self.assertEqual((self.wiki / "wiki.typ").read_text(), self.entry)
        self.assertFalse((self.wiki / "pages" / "deep.typ").exists())

    def test_enter_alone_at_the_promote_question_is_no_and_nothing_changes(self):
        code, out = at_terminal("candidates.sh", str(self.wiki), "promote", answer="\n")
        self.assertEqual(code, 1, out)
        self.assertIn("Promote these 2 drafts into pages/? [y/N] ", out)
        self.assertEqual(out.rstrip().splitlines()[-1], "FAIL: not promoted; nothing changed")
        self.assertEqual(sorted(p.name for p in (self.wiki / "candidates").glob("*.typ")), ["deep.typ", "intro.typ"])
        self.assertEqual(sorted(p.name for p in (self.wiki / "pages").iterdir()), ["intro.typ"])
        self.assertEqual((self.wiki / "wiki.typ").read_text(), self.entry)
        self.assertEqual((self.wiki / "log.md").read_text(), "# demo wiki log\n")

    def test_enter_alone_at_the_drop_question_is_no_and_nothing_changes(self):
        code, out = at_terminal("candidates.sh", str(self.wiki), "drop", "deep", answer="\n")
        self.assertEqual(code, 1, out)
        self.assertIn("Delete these 1 drafts? [y/N] ", out)
        self.assertEqual(out.rstrip().splitlines()[-1], "FAIL: not dropped; nothing changed")
        self.assertEqual(sorted(p.name for p in (self.wiki / "candidates").glob("*.typ")), ["deep.typ", "intro.typ"])
        self.assertEqual((self.wiki / "log.md").read_text(), "# demo wiki log\n")

    def test_promote_by_name_promotes_only_that_draft(self):
        published = (self.wiki / "pages" / "intro.typ").read_text()
        draft = (self.wiki / "candidates" / "deep.typ").read_text()
        code, out = at_terminal("candidates.sh", str(self.wiki), "promote", "deep", answer="y\n")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.wiki / "pages" / "deep.typ").read_text(), draft)
        self.assertEqual((self.wiki / "pages" / "intro.typ").read_text(), published)
        self.assertEqual(sorted(p.name for p in (self.wiki / "candidates").glob("*.typ")), ["intro.typ"])
        self.assertEqual((self.wiki / "wiki.typ").read_text(), self.entry + '#include "pages/deep.typ"\n')
        self.assertRegex((self.wiki / "log.md").read_text(),
                         r"\A# demo wiki log\n\n## \[\d{4}-\d\d-\d\d\] promote \| 1 drafts\n- deep \(new\)\n\Z")

    def test_naming_drafts_that_do_not_exist_fails_and_names_each(self):
        result = script("candidates.sh", str(self.wiki), "promote", "nosuch", "deep", "other")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(result.stdout.splitlines(), ["  no draft named nosuch, other in candidates/", "FAIL"])

    def test_a_promoted_page_is_included_between_the_published_pages_of_its_layer(self):
        (self.wiki / "pages" / "arch.typ").write_text(
            '#import "../../src/typlore.typ": *\n' + page("arch", self.sha, layer="L2", up="<intro>"))
        (self.wiki / "wiki.typ").write_text(self.entry + '#include "pages/arch.typ"\n')
        code, out = at_terminal("candidates.sh", str(self.wiki), "promote", "deep", answer="y\n")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.wiki / "wiki.typ").read_text(),
                         self.entry + '#include "pages/deep.typ"\n#include "pages/arch.typ"\n')

    def test_the_owner_drops_a_rejected_draft(self):
        code, out = at_terminal("candidates.sh", str(self.wiki), "drop", "deep", answer="y\n")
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

    def test_help_says_what_the_gate_is_and_ends_with_pass(self):
        result = script("candidates.sh", "--help")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("The review gate: the agent drafts pages into WIKI_DIR/candidates/, the owner promotes them.",
                      " ".join(result.stdout.split()))
        self.assertEqual(result.stdout.splitlines()[-1], "PASS")


class Includes(unittest.TestCase):
    ENTRY = '#show: wiki\n#include "pages/a.typ"\n#include "pages/b.typ"\n#include "pages/c.typ"\n'
    LAYERS = {"a": "L0", "b": "L1", "c": "L2"}

    def test_a_new_page_goes_after_the_last_page_of_its_layer(self):
        self.assertEqual(add_include(self.ENTRY, "pages", "x", self.LAYERS | {"x": "L1"}),
                         '#show: wiki\n#include "pages/a.typ"\n#include "pages/b.typ"\n#include "pages/x.typ"\n'
                         '#include "pages/c.typ"\n')

    def test_a_page_shallower_than_all_goes_first_and_one_deeper_goes_last(self):
        layers = self.LAYERS | {"x": "L0", "y": "L3"}
        self.assertEqual(add_include(self.ENTRY.replace("pages/a", "pages/b0"), "pages", "x", layers | {"b0": "L1"}),
                         '#show: wiki\n#include "pages/x.typ"\n#include "pages/b0.typ"\n#include "pages/b.typ"\n'
                         '#include "pages/c.typ"\n')
        self.assertEqual(add_include(self.ENTRY, "pages", "y", layers),
                         '#show: wiki\n#include "pages/a.typ"\n#include "pages/b.typ"\n#include "pages/c.typ"\n'
                         '#include "pages/y.typ"\n')

    def test_the_first_include_of_an_entry_goes_on_a_line_of_its_own_at_the_end(self):
        for entry in ("#show: wiki\n", "#show: wiki", "#show: wiki\n\n"):
            with self.subTest(entry=entry):
                self.assertEqual(add_include(entry, "pages", "x", {"x": "L0"}), '#show: wiki\n#include "pages/x.typ"\n')


class Counts(unittest.TestCase):
    def test_the_summary_counts_every_added_and_removed_line(self):
        for old, new, want in (("a\nb\nc\n", "x\ny\nc\nd\n", " (+3 -2 lines)"),
                               ("a\n", "a\nb\nc\n", " (+2 -0 lines)"),
                               ("a\nb\nc\n", "a\n", " (+0 -2 lines)"),
                               ("a\nb\n", "a\nb\n", " (no change)")):
            with self.subTest(old=old, new=new):
                self.assertEqual(_counts(old, new), want)


if __name__ == "__main__":
    unittest.main()
