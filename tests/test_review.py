"""Tests for the claim review: unit tests with a fake repo, then the real commands."""

import json
import tempfile
import unittest
from pathlib import Path

from test_claims import mark
from typlore_cites import Citations
from typlore_review import Loaded, ReviewError, Sources, build_items, check_review
from typlore_verdicts import Ledger, reviewed

SHA = "a" * 40
FILE = [f"line {n}" for n in range(1, 11)]


class FakeGit:
    """Stands in for the repo: one file, the same at every commit unless replaced."""

    def __init__(self, lines=FILE):
        self.content, self.reads = lines, 0

    def file_text(self, commit, path):
        self.reads += 1
        return "\n".join(self.content) if path == "a.py" else None

    def lines(self, commit, path):  # typlore_git.Git's interface: the file's lines, or None
        text = self.file_text(commit, path)
        return None if text is None else text.split("\n")


def cite(path="a.py", lines=(2, 3), commit=SHA, page_="intro"):
    return {"kind": "repo", "page": page_, "path": path, "lines": list(lines) if lines else None, "commit": commit}


def items_for(html, cites, git=None):
    git = git or FakeGit()
    return build_items(Loaded({"intro": html}, Citations(cites), git), Sources(git))


class Items(unittest.TestCase):
    def test_a_citation_becomes_a_claim_with_its_source(self):
        (item,) = items_for(f"<h3>Why?</h3><p>It waits. {mark(1)}</p>", [cite()])
        self.assertEqual((item.page, item.n, item.claim, item.heading), ("intro", 1, "It waits.", "Why?"))
        self.assertEqual(item.source, "a.py:2-3@aaaaaaa")
        self.assertEqual(len(item.id), 10)

    def test_the_id_survives_a_new_commit_and_moved_lines(self):
        html = f"<p>It waits. {mark(1)}</p>"
        (old,) = items_for(html, [cite()])
        moved = FakeGit(["new first line", *FILE])
        (new,) = items_for(html, [cite(lines=(3, 4), commit="b" * 40)], moved)
        self.assertEqual(old.id, new.id)

    def test_the_id_changes_with_the_sentence_the_block_or_the_code(self):
        (base,) = items_for(f"<p>It waits. {mark(1)}</p>", [cite()])
        (reworded,) = items_for(f"<p>It never waits. {mark(1)}</p>", [cite()])
        (neighbour,) = items_for(f"<p>It waits. {mark(1)} Unless told not to.</p>", [cite()])
        (recoded,) = items_for(f"<p>It waits. {mark(1)}</p>", [cite()], FakeGit(["x"] * 10))
        self.assertEqual(len({base.id, reworded.id, neighbour.id, recoded.id}), 4)

    def test_side_by_side_citations_are_one_claim_with_both_ranges(self):
        html = f"<p>It waits 5 s. {mark(1)} {mark(2)} Then it calls. {mark(3)}</p>"
        both, last = items_for(html, [cite(), cite(lines=(7, 7)), cite(lines=(9, 9))])
        self.assertEqual((both.claim, both.label, both.source),
                         ("It waits 5 s.", "[1][2]", "a.py:2-3@aaaaaaa, a.py:7-7@aaaaaaa"))
        self.assertEqual(last.label, "[3]")
        (alone,) = items_for(f"<p>It waits 5 s. {mark(1)}</p>", [cite()])
        self.assertNotEqual(both.id, alone.id)     # a second range makes it a new claim to judge

    def test_external_links_and_missing_files_are_left_out(self):
        html = f"<p>One. {mark(1)} Two. {mark(2)} Three. {mark(3)}</p>"
        cites = [{"kind": "url", "page": "intro", "url": "https://example.invalid", "title": "t"},
                 cite(path="gone.py"), cite()]
        self.assertEqual([i.n for i in items_for(html, cites)], [3])

    def test_a_claim_pairs_with_the_citation_its_marker_names_whatever_the_list_order(self):
        # metadata can arrive in any order (shiroa reads pages one by one); the number the
        # page wrote into each citation decides which claim it belongs to
        first, second = {**cite(lines=(2, 3)), "n": 1}, {**cite(lines=(7, 8)), "n": 2}
        one, two = items_for(f"<p>One. {mark(1)}</p><p>Two. {mark(2)}</p>", [second, first])
        self.assertEqual((one.claim, one.source), ("One.", "a.py:2-3@aaaaaaa"))
        self.assertEqual((two.claim, two.source), ("Two.", "a.py:7-8@aaaaaaa"))

    def test_a_citation_without_a_marker_is_an_error(self):
        with self.assertRaisesRegex(ReviewError, r"citation \[1\]"):
            items_for("<p>No marker here.</p>", [cite()])


class Verdicts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wiki = Path(self.tmp.name)
        html = f"<p>One. {mark(1)} Two. {mark(2)} Three. {mark(3)}</p>"
        self.items = items_for(html, [cite(), cite(lines=(5, 6)), cite(lines=(8, 8))])

    def tearDown(self):
        self.tmp.cleanup()

    def test_an_unreviewed_wiki_is_reported_not_warned_and_every_claim_is_pending(self):
        self.assertFalse(reviewed(self.wiki))
        html = f"<p>One. {mark(1)}</p>"
        self.assertEqual(check_review(self.wiki, {"intro": html}, Citations([cite()]), FakeGit()),
                         ([], "not reviewed yet (no reviews.json; see the skill's Review step)"))
        self.assertEqual(len(Ledger(self.wiki, self.items).pending()), 3)

    def test_findings_fail_unsupported_warn_partial_and_count_pending(self):
        one, two, _ = self.items
        ledger = Ledger(self.wiki, self.items)
        ledger.record([(one, "unsupported", "the lines are about a different queue"),
                       (two, "partial", "shows the wait, not the retry")], "tester")
        findings = ledger.findings()
        self.assertEqual([f.level for f in findings], ["FAIL", "WARN", "WARN"])
        self.assertIn(f"claim {one.id} [1] is not supported by a.py:2-3@aaaaaaa: the lines are about", findings[0].message)
        self.assertIn("only partly supported", findings[1].message)
        self.assertIn("1 of 3 cited claims not reviewed", findings[2].message)
        self.assertEqual(ledger.summary(), "3 cited claims: 0 supported, 1 partial, 1 unsupported, 1 pending")
        self.assertEqual(ledger.verdict(two)["note"], "shows the wait, not the retry")
        self.assertEqual(Ledger(self.wiki, self.items).status(one), "unsupported")   # read back from the file

    def test_a_verdict_other_than_supported_needs_a_note_and_then_nothing_is_recorded(self):
        with self.assertRaisesRegex(ReviewError, "needs a note"):
            Ledger(self.wiki, self.items).record([(self.items[0], "supported", ""),
                                                  (self.items[1], "partial", "  ")], "tester")
        self.assertFalse(reviewed(self.wiki))

    def test_recording_drops_verdicts_for_claims_that_no_longer_exist(self):
        Ledger(self.wiki, self.items).record([(i, "supported", "") for i in self.items], "tester")
        self.assertEqual(Ledger(self.wiki, self.items[:2]).record([], "tester"), 1)
        saved = json.loads((self.wiki / "reviews.json").read_text())["reviews"]
        self.assertEqual(list(saved), [i.id for i in self.items[:2]])
        self.assertEqual(saved[self.items[0].id]["claim"], "One.")
        self.assertEqual(saved[self.items[0].id]["by"], "tester")

    def test_a_broken_review_file_is_an_error(self):
        (self.wiki / "reviews.json").write_text('{"reviews": {"abc": {"verdict": "fine"}}}')
        with self.assertRaisesRegex(ReviewError, "valid verdict"):
            Ledger(self.wiki, self.items)


if __name__ == "__main__":
    unittest.main()
