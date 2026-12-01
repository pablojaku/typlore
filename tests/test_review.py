"""Tests for the claim review: unit tests with a fake repo, then the real commands."""

import datetime
import json
import subprocess
import tempfile
import unittest

from helpers import ROOT, captured, commit_files, make_repo, make_wiki, mark, page, temp_dir
from typlore.cites import Citations
from typlore.claims import claims_of
from typlore.findings import CheckError, Finding, ReviewError
from typlore.run import main as check
from typlore.present import enclosing, render, rows
from typlore.review import main
from typlore.verdicts import Ledger, check_review, reviewed

SHA = "a" * 40
FILE = [f"line {n}" for n in range(1, 11)]


class FakeGit:
    """Stands in for the repo: one file, the same at every commit unless replaced."""

    def __init__(self, lines=FILE):
        self.content, self.reads = lines, 0

    def file_text(self, commit, path):
        self.reads += 1
        return "\n".join(self.content) if path == "a.py" else None

    def lines(self, commit, path):  # typlore.git.Git's interface: the file's lines, or None
        text = self.file_text(commit, path)
        return None if text is None else text.split("\n")


def cite(path="a.py", lines=(2, 3), commit=SHA, page_="intro"):
    return {"kind": "repo", "page": page_, "path": path, "lines": list(lines) if lines else None, "commit": commit}


def claims_for(html, cites, git=None):
    return claims_of({"intro": html}, Citations(cites), git or FakeGit())


class Claims(unittest.TestCase):
    def test_a_citation_becomes_a_claim_with_its_source(self):
        (claim,) = claims_for(f"<h3>Why?</h3><p>It waits. {mark(1)}</p>", [cite()])
        self.assertEqual((claim.page, claim.n, claim.text, claim.heading), ("intro", 1, "It waits.", "Why?"))
        self.assertEqual(claim.source, "a.py:2-3@aaaaaaa")
        self.assertEqual(len(claim.id), 10)

    def test_the_id_survives_a_new_commit_and_moved_lines(self):
        html = f"<p>It waits. {mark(1)}</p>"
        (old,) = claims_for(html, [cite()])
        moved = FakeGit(["new first line", *FILE])
        (new,) = claims_for(html, [cite(lines=(3, 4), commit="b" * 40)], moved)
        self.assertEqual(old.id, new.id)

    def test_the_id_changes_with_the_sentence_the_block_or_the_code(self):
        (base,) = claims_for(f"<p>It waits. {mark(1)}</p>", [cite()])
        (reworded,) = claims_for(f"<p>It never waits. {mark(1)}</p>", [cite()])
        (neighbour,) = claims_for(f"<p>It waits. {mark(1)} Unless told not to.</p>", [cite()])
        (recoded,) = claims_for(f"<p>It waits. {mark(1)}</p>", [cite()], FakeGit(["x"] * 10))
        self.assertEqual(len({base.id, reworded.id, neighbour.id, recoded.id}), 4)

    def test_side_by_side_citations_are_one_claim_with_both_ranges(self):
        html = f"<p>It waits 5 s. {mark(1)} {mark(2)} Then it calls. {mark(3)}</p>"
        both, last = claims_for(html, [cite(), cite(lines=(7, 7)), cite(lines=(9, 9))])
        self.assertEqual((both.text, both.label, both.source),
                         ("It waits 5 s.", "[1][2]", "a.py:2-3@aaaaaaa, a.py:7-7@aaaaaaa"))
        self.assertEqual(last.label, "[3]")
        (alone,) = claims_for(f"<p>It waits 5 s. {mark(1)}</p>", [cite()])
        self.assertNotEqual(both.id, alone.id)     # a second range makes it a new claim to judge

    def test_external_links_and_missing_files_are_left_out(self):
        html = f"<p>One. {mark(1)} Two. {mark(2)} Three. {mark(3)}</p>"
        cites = [{"kind": "url", "page": "intro", "url": "https://example.invalid", "title": "t"},
                 cite(path="gone.py"), cite()]
        self.assertEqual([c.n for c in claims_for(html, cites)], [3])

    def test_a_claim_pairs_with_the_citation_its_marker_names_whatever_the_list_order(self):
        # metadata can arrive in any order (shiroa reads pages one by one); the number the
        # page wrote into each citation decides which claim it belongs to
        first, second = {**cite(lines=(2, 3)), "n": 1}, {**cite(lines=(7, 8)), "n": 2}
        one, two = claims_for(f"<p>One. {mark(1)}</p><p>Two. {mark(2)}</p>", [second, first])
        self.assertEqual((one.text, one.source), ("One.", "a.py:2-3@aaaaaaa"))
        self.assertEqual((two.text, two.source), ("Two.", "a.py:7-8@aaaaaaa"))

    def test_a_claim_carries_the_lines_each_of_its_citations_points_at(self):
        html = f"<p>It waits 5 s. {mark(1)} {mark(2)} The file is short. {mark(3)}</p>"
        both, whole = claims_for(html, [cite(), cite(lines=(7, 7)), cite(lines=None)])
        self.assertEqual([(c.span, c.lines) for c in both.cited], [((2, 3), ("line 2", "line 3")), ((7, 7), ("line 7",))])
        self.assertEqual([(c.span, c.lines, c.file) for c in whole.cited], [((1, 10), tuple(FILE), tuple(FILE))])

    def test_a_citation_without_a_marker_is_an_error(self):
        with self.assertRaisesRegex(ReviewError, r"citation \[1\]"):
            claims_for("<p>No marker here.</p>", [cite()])


class Verdicts(unittest.TestCase):
    def setUp(self):
        self.wiki = temp_dir(self)
        html = f"<p>One. {mark(1)} Two. {mark(2)} Three. {mark(3)}</p>"
        self.claims = claims_for(html, [cite(), cite(lines=(5, 6)), cite(lines=(8, 8))])

    def test_an_unreviewed_wiki_is_reported_not_warned_and_every_claim_is_pending(self):
        self.assertFalse(reviewed(self.wiki))
        html = f"<p>One. {mark(1)}</p>"
        self.assertEqual(check_review(self.wiki, {"intro": html}, Citations([cite()]), FakeGit()),
                         ([], "not reviewed yet (no reviews.json; see the skill's Review step)"))
        self.assertEqual(len(Ledger(self.wiki, self.claims).pending()), 3)

    def test_findings_fail_unsupported_warn_partial_and_count_pending(self):
        one, two, _ = self.claims
        ledger = Ledger(self.wiki, self.claims)
        ledger.record([(one, "unsupported", "the lines are about a different queue"),
                       (two, "partial", "shows the wait, not the retry")], "tester")
        findings = ledger.findings()
        self.assertEqual([f.level for f in findings], ["FAIL", "WARN", "WARN"])
        self.assertIn(f"claim {one.id} [1] is not supported by a.py:2-3@aaaaaaa: the lines are about", findings[0].message)
        self.assertIn("only partly supported", findings[1].message)
        self.assertIn("1 of 3 cited claims not reviewed", findings[2].message)
        self.assertEqual(ledger.summary(), "3 cited claims: 0 supported, 1 partial, 1 unsupported, 1 pending")
        self.assertEqual(ledger.verdict(two)["note"], "shows the wait, not the retry")
        self.assertEqual(Ledger(self.wiki, self.claims).status(one), "unsupported")   # read back from the file

    def test_a_verdict_other_than_supported_needs_a_note_and_then_nothing_is_recorded(self):
        with self.assertRaisesRegex(ReviewError, "needs a note"):
            Ledger(self.wiki, self.claims).record([(self.claims[0], "supported", ""),
                                                   (self.claims[1], "partial", "  ")], "tester")
        self.assertFalse(reviewed(self.wiki))

    def test_recording_drops_verdicts_for_claims_that_no_longer_exist(self):
        Ledger(self.wiki, self.claims).record([(c, "supported", "") for c in self.claims], "tester")
        self.assertEqual(Ledger(self.wiki, self.claims[:2]).record([], "tester"), 1)
        saved = json.loads((self.wiki / "reviews.json").read_text())["reviews"]
        self.assertEqual(list(saved), [c.id for c in self.claims[:2]])
        self.assertEqual(saved[self.claims[0].id]["claim"], "One.")
        self.assertEqual(saved[self.claims[0].id]["by"], "tester")

    def test_a_broken_review_file_is_an_error(self):
        (self.wiki / "reviews.json").write_text('{"reviews": {"abc": {"verdict": "fine"}}}')
        with self.assertRaisesRegex(ReviewError, "valid verdict"):
            Ledger(self.wiki, self.claims)

    def test_a_broken_review_stops_the_check_as_a_check_error_with_its_message(self):
        (self.wiki / "reviews.json").write_text('{"version": 1, "reviews": []}')
        with self.assertRaisesRegex(CheckError, "must map claim ids to verdicts"):
            check_review(self.wiki, {"intro": f"<p>One. {mark(1)}</p>"}, Citations([cite()]), FakeGit())

    def test_a_review_file_whose_reviews_are_not_an_object_is_an_error(self):
        (self.wiki / "reviews.json").write_text('{"version": 1, "reviews": []}')
        with self.assertRaisesRegex(ReviewError, "must map claim ids to verdicts"):
            Ledger(self.wiki, self.claims)

    def test_render_marks_the_cited_lines_and_shows_lines_around_them(self):
        text = render(self.claims[0], around=1)
        self.assertIn("Claim: One.", text)
        self.assertIn("Context (the claim is in [[ ]]): [[One.]] Two. Three.", text)
        self.assertIn("Source [1]: a.py:2-3@aaaaaaa", text)
        self.assertIn("      1  line 1\n>     2  line 2\n>     3  line 3\n      4  line 4", text)
        self.assertNotIn("line 5", text)

    def test_render_names_the_line_a_cited_range_sits_inside(self):
        code = ["def run():", "    x = 1", "    if x:", "        go()", "LIMIT = 5"]
        (claim,) = claims_for(f"<p>It goes. {mark(1)}</p>", [cite(lines=(4, 4))], FakeGit(code))
        self.assertIn("Source [1]: a.py:4-4@aaaaaaa  inside: if x: (line 3)\n      3      if x:\n>     4          go()\n"
                      "      5  LIMIT = 5", render(claim, around=1))

    def test_render_marks_every_line_of_a_citation_without_a_range(self):
        code = ["def run():", "    go()", "LIMIT = 5"]
        (claim,) = claims_for(f"<p>The file is short. {mark(1)}</p>", [cite(lines=None)], FakeGit(code))
        self.assertEqual(render(claim, around=1).splitlines(), [
            "## 886258f34b · intro [1]", "Claim: The file is short.", "Source [1]: a.py@aaaaaaa",
            ">     1  def run():", ">     2      go()", ">     3  LIMIT = 5"])

    def test_rows_give_each_claim_its_citations_numbers_and_cited_lines(self):
        html = f"<h3>Why?</h3><p>It waits 5 s. {mark(1)} {mark(2)} Then it calls. {mark(3)}</p>"
        both, _ = claims_for(html, [cite(), cite(lines=(7, 7)), cite(lines=(9, 9))])
        self.assertEqual(rows([both]), [
            {"id": "b1117f0c55", "page": "intro", "kind": "text", "claim": "It waits 5 s.",
             "context": "It waits 5 s. Then it calls.", "heading": "Why?",
             "cites": [{"n": 1, "ref": "a.py:2-3@aaaaaaa", "cited": ["line 2", "line 3"]},
                       {"n": 2, "ref": "a.py:7-7@aaaaaaa", "cited": ["line 7"]}]}])

    def test_enclosing_names_the_block_or_the_markdown_heading_above(self):
        code = ["def run():", "    x = 1", "    if x:", "        # note", "        go()", "LIMIT = 5"]
        self.assertEqual(enclosing(code, 5, 5), "if x: (line 3)")
        self.assertEqual(enclosing(code, 2, 5), "def run(): (line 1)")
        self.assertIsNone(enclosing(code, 6, 6))
        self.assertEqual(enclosing(["# Title", "", "## Limits", "text", "more"], 5, 5, "a.md"), "## Limits (line 3)")


class RecordedIds(unittest.TestCase):
    """ADR 0007: a verdict is found again by its claim's id, so no id may move."""

    PAGE = (f"<h3>Why wait?</h3><p>It waits. {mark(1)} Then it calls twice. {mark(2)} {mark(3)}</p>"
            f"<p>The whole file is short. {mark(4)}</p>"
            "<table><thead><tr><th>Answer</th><th>Action</th></tr></thead><tbody>"
            f"<tr><td>502</td><td>Stop. {mark(5)}</td></tr></tbody></table>"
            '<div class="tl-diagram"><figure><svg><text>ignored</text></svg><figcaption>One call.</figcaption></figure>'
            '<span class="tl-node-sources"><a class="tl-node-src" aria-label="Source 6" data-tl-keys="#fff">Queue</a>'
            "</span></div>")
    CITES = [cite(), cite(lines=(5, 6)), cite(lines=(8, 8)), cite(lines=None), cite(lines=(9, 10)), cite(lines=(1, 1))]
    # sha256 of the claim, its block and each cited path and lines, joined by U+001F; first 10 hex digits
    RECORDED = {
        "f34b350d52": "[1] is only partly supported by a.py:2-3@aaaaaaa",
        "a0059d7fa1": "[2][3] is only partly supported by a.py:5-6@aaaaaaa, a.py:8-8@aaaaaaa",
        "eec79a6d4e": "[4] is only partly supported by a.py@aaaaaaa",
        "f326d66c86": "[5] is only partly supported by a.py:9-10@aaaaaaa",
        "0eaffa186b": "[6] is only partly supported by a.py:1-1@aaaaaaa",
    }

    def test_every_kind_of_claim_keeps_the_id_its_verdict_was_recorded_under(self):
        wiki = temp_dir(self)
        verdicts = {ident: {"verdict": "partial", "note": "pinned"} for ident in self.RECORDED}
        (wiki / "reviews.json").write_text(json.dumps({"version": 1, "reviews": verdicts}))
        findings, summary = check_review(wiki, {"intro": self.PAGE}, Citations(self.CITES), FakeGit())
        self.assertEqual(findings, [Finding("WARN", "intro", f"claim {ident} {what}: pinned")
                                    for ident, what in self.RECORDED.items()])
        self.assertEqual(summary, "5 cited claims: 0 supported, 5 partial, 0 unsupported, 0 pending")


def run(command, *args: str) -> tuple[int, str]:
    return captured(command, list(args))


class ReviewCommand(unittest.TestCase):
    """The commands against a real repo and a real typst build."""

    def setUp(self):
        self.project = temp_dir(self)
        self.repo = self.project / "repo"
        self.sha = make_repo(self.repo, {"a.py": "\n".join(FILE) + "\n"})
        body = ('It waits for its turn.#src("a.py", lines: (2, 3))\n\n'
                'Then it calls `gh`.#src("a.py", lines: 5)\n\n#example[`a.py`][A turn.]')
        self.wiki = make_wiki(self.project, self.repo, {"intro": page("intro", self.sha, body=body)})

    def pending_ids(self) -> list[str]:
        code, out = run(main, str(self.wiki), "pending", "--json")
        self.assertEqual(code, 0, out)
        return [row["id"] for row in json.loads(out)]

    def test_review_cycle_from_pending_to_pass(self):
        code, out = run(check, str(self.wiki))
        self.assertEqual(code, 0, out)
        self.assertIn("not reviewed yet", out)          # no reviews.json: reported, not warned
        self.assertIn("0 warnings", out)

        code, out = run(main, str(self.wiki), "pending")
        self.assertIn("Claim: It waits for its turn.", out)
        self.assertIn(">     2  line 2", out)
        self.assertIn("2 of 2 pending claims shown", out)

        first, second = self.pending_ids()
        code, out = run(main, str(self.wiki), "set", first, "supported", "--by", "tester")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.pending_ids(), [second])

        code, out = run(check, str(self.wiki))          # reviewed in part: the rest warns
        self.assertEqual(code, 0, out)
        self.assertIn("WARN intro: 1 of 2 cited claims not reviewed", out)

        verdicts = self.project / "verdicts.json"
        verdicts.write_text(json.dumps({"by": "tester", "verdicts": [
            {"id": second, "verdict": "unsupported", "note": "line 5 never calls gh"}]}))
        code, out = run(main, str(self.wiki), "apply", str(verdicts))
        self.assertEqual(code, 0, out)

        code, out = run(check, str(self.wiki))          # an unsupported claim fails the check
        self.assertEqual(code, 1)
        self.assertIn(f"FAIL intro: claim {second} [2] is not supported", out)
        code, out = run(main, str(self.wiki))
        self.assertEqual(code, 1)
        self.assertTrue(out.rstrip().endswith("FAIL (2 cited claims: 1 supported, 0 partial, 1 unsupported, 0 pending)"), out)

    def test_pending_json_gives_a_built_pages_claims_their_recorded_ids_and_cited_lines(self):
        code, out = run(main, str(self.wiki), "pending", "--json")
        self.assertEqual(code, 0, out)
        ref = f"@{self.sha[:7]}"
        self.assertEqual(json.loads(out), [
            {"id": "dfcfbf1d88", "page": "intro", "kind": "text", "claim": "It waits for its turn.", "context": "",
             "heading": "Page intro", "cites": [{"n": 1, "ref": "a.py:2-3" + ref, "cited": ["line 2", "line 3"]}]},
            {"id": "7315b90766", "page": "intro", "kind": "text", "claim": "Then it calls `gh`.", "context": "",
             "heading": "Page intro", "cites": [{"n": 2, "ref": "a.py:5-5" + ref, "cited": ["line 5"]}]}])

    def test_show_prints_each_claim_beside_its_cited_lines_with_its_verdict(self):
        run(main, str(self.wiki), "set", "7315b90766", "partial", "--by", "tester", "--note", "line 5 never calls gh")
        code, out = run(main, str(self.wiki), "show", "7315b90766", "dfcfbf1d88", "--around", "1")
        self.assertEqual(code, 0, out)
        ref, today = f"@{self.sha[:7]}", datetime.date.today().isoformat()
        self.assertEqual(out.splitlines(), [
            "## 7315b90766 · intro [2]", "Panel: Page intro", "Claim: Then it calls `gh`.",
            f"Verdict: partial (tester, {today}): line 5 never calls gh", "Source [2]: a.py:5-5" + ref,
            "      4  line 4", ">     5  line 5", "      6  line 6", "",
            "## dfcfbf1d88 · intro [1]", "Panel: Page intro", "Claim: It waits for its turn.",
            "Source [1]: a.py:2-3" + ref, "      1  line 1", ">     2  line 2", ">     3  line 3", "      4  line 4"])

    def test_changing_the_cited_code_expires_the_verdict(self):
        first, second = self.pending_ids()
        for claim in (first, second):
            run(main, str(self.wiki), "set", claim, "supported", "--by", "tester")
        self.assertEqual(self.pending_ids(), [])

        new_sha = commit_files(self.repo, {"a.py": "\n".join(["line 1", "changed", *FILE[2:]]) + "\n"})
        page_file = self.wiki / "pages" / "intro.typ"
        page_file.write_text(page_file.read_text().replace(self.sha, new_sha))
        self.assertEqual(len(self.pending_ids()), 1)    # only the claim whose lines changed

    def test_unknown_ids_and_missing_reviewer_record_nothing(self):
        code, out = run(main, str(self.wiki), "set", "nope", "supported", "--by", "tester")
        self.assertEqual(code, 1)
        self.assertIn("no current claim has id nope", out)
        verdicts = self.project / "verdicts.json"
        verdicts.write_text(json.dumps({"verdicts": [{"id": self.pending_ids()[0], "verdict": "supported"}]}))
        code, out = run(main, str(self.wiki), "apply", str(verdicts))
        self.assertEqual(code, 1)
        self.assertIn("say who judged", out)
        self.assertFalse((self.wiki / "reviews.json").exists())

    def test_a_usage_mistake_ends_with_fail_and_exit_1(self):
        for args in ((), (str(self.wiki), "--nope"), (str(self.wiki), "set", "x", "fine", "--by", "t")):
            with self.subTest(args=args):
                code, out = run(main, *args)
                self.assertEqual(code, 1)
                self.assertTrue(out.rstrip().splitlines()[-1].startswith("FAIL: "), out)
        result = subprocess.run(["bash", str(ROOT / "scripts" / "review.sh")], capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout.splitlines()[-1]), (1, "FAIL: no wiki directory given"))


class MissingBlob(unittest.TestCase):
    def test_a_cited_file_git_cant_read_ends_with_its_message_not_unexpected_error(self):
        class PartialClone(FakeGit):
            def file_text(self, commit, path):
                raise CheckError("a.py is in commit abc1234, but its contents aren't in this clone")

        load = lambda wiki, args: claims_of({"intro": f"<p>It waits. {mark(1)}</p>"}, Citations([cite()]), PartialClone())
        with tempfile.TemporaryDirectory() as wiki:
            code, out = run(lambda argv: main(argv, load=load), wiki, "pending")
        self.assertEqual(code, 1)
        self.assertIn("  a.py is in commit abc1234, but its contents aren't in this clone", out)
        self.assertNotIn("unexpected error", out)
        self.assertEqual(out.rstrip().splitlines()[-1], "FAIL")


if __name__ == "__main__":
    unittest.main()
