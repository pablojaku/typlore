"""The claim review's command line over claims held in memory: no test here builds a wiki."""

import json
import os
import unittest
from unittest import mock

from helpers import captured, mark, temp_dir
from typlore.cites import Citations
from typlore.claims import claims_of
from typlore.review import main

FILE = [f"line {n}" for n in range(1, 11)]
PAGE = f"<p>The café waits. {mark(1)}</p><p>Then it calls. {mark(2)}</p>"
# A claim's id: sha256 of the claim, "" (no other text in its block), "a.py" and its cited lines, joined by
# U+001F; first 10 hex digits (ADR 0007). WAITS cites "line 2"; CALLS cites "line 8\nline 9".
WAITS, CALLS = "ae3b487678", "edffbe31ed"
FIRST_PENDING_AS_JSON = """[
  {
    "id": "ae3b487678",
    "page": "intro",
    "kind": "text",
    "claim": "The café waits.",
    "context": "",
    "heading": "",
    "cites": [
      {
        "n": 1,
        "ref": "a.py:2-2@aaaaaaa",
        "cited": [
          "line 2"
        ]
      }
    ]
  }
]
"""
WAITS_SHOWN = [f"## {WAITS} · intro [1]", "Claim: The café waits.", "Source [1]: a.py:2-2@aaaaaaa",
               "      1  line 1", ">     2  line 2", "      3  line 3", "      4  line 4"]
CALLS_SHOWN = [f"## {CALLS} · intro [2]", "Claim: Then it calls.", "Source [2]: a.py:8-9@aaaaaaa",
               "      6  line 6", "      7  line 7", ">     8  line 8", ">     9  line 9", "     10  line 10"]


class Repo:
    """Stands in for the documented repo: a.py, ten lines, the same at every commit."""

    def lines(self, commit, path):
        return FILE if path == "a.py" else None


def load(wiki, args):
    cites = [{"kind": "repo", "page": "intro", "path": "a.py", "lines": lines, "commit": "a" * 40}
             for lines in ([2, 2], [8, 9])]
    return claims_of({"intro": PAGE}, Citations(cites), Repo())


class ReviewOptions(unittest.TestCase):
    def setUp(self):
        self.wiki = temp_dir(self).resolve()
        self.saved = self.wiki / "reviews.json"

    def review(self, *args: str) -> tuple[int, list[str]]:
        code, out = captured(lambda: main([str(self.wiki), *args], load=load))
        return code, out.splitlines()

    def verdicts_file(self, by: str, *ids: str) -> str:
        file = self.wiki / "verdicts.json"
        file.write_text(json.dumps({"by": by, "verdicts": [{"id": i, "verdict": "supported"} for i in ids]}))
        return str(file)

    def test_a_review_with_every_claim_supported_passes_and_exits_0(self):
        for ident in (WAITS, CALLS):
            self.review("set", ident, "supported", "--by", "tester")
        self.assertEqual(self.review(), (0, [
            f"typlore review: {self.wiki}", "PASS (2 cited claims: 2 supported, 0 partial, 0 unsupported, 0 pending)"]))

    def test_a_partial_verdict_passes_a_plain_review_and_fails_a_strict_one(self):
        self.review("set", WAITS, "supported", "--by", "tester")
        self.review("set", CALLS, "partial", "--by", "tester", "--note", "shows the call, not the wait")
        head = [f"typlore review: {self.wiki}", f"  WARN intro: claim {CALLS} [2] is only partly supported by "
                                                "a.py:8-9@aaaaaaa: shows the call, not the wait"]
        counted = "(2 cited claims: 1 supported, 1 partial, 0 unsupported, 0 pending)"
        self.assertEqual(self.review(), (0, [*head, f"PASS {counted}"]))
        self.assertEqual(self.review("--strict"), (1, [*head, f"FAIL {counted}"]))

    def test_pending_with_a_limit_shows_that_many_claims_two_lines_around_each_range_and_exits_0(self):
        self.assertEqual(self.review("pending", "--limit", "1"), (0, [*WAITS_SHOWN, "", "1 of 2 pending claims shown"]))

    def test_pending_json_is_indented_by_two_with_its_text_as_written(self):
        code, out = captured(lambda: main([str(self.wiki), "pending", "--limit", "1", "--json"], load=load))
        self.assertEqual((code, out), (0, FIRST_PENDING_AS_JSON))

    def test_show_prints_the_claims_in_the_order_asked_with_two_lines_around_each_range(self):
        self.assertEqual(self.review("show", CALLS, WAITS), (0, [*CALLS_SHOWN, "", *WAITS_SHOWN]))

    def test_apply_with_an_id_no_claim_has_records_none_of_its_verdicts(self):
        code, lines = self.review("apply", self.verdicts_file("tester", WAITS, "nope"))
        self.assertEqual((code, lines), (1, ["  no current claim has id nope; nothing recorded", "FAIL"]))
        self.assertFalse(self.saved.exists())

    def test_apply_takes_the_reviewer_from_the_command_line_before_the_files(self):
        code, lines = self.review("apply", self.verdicts_file("filed", WAITS), "--by", "asked")
        self.assertEqual((code, lines), (0, [f"recorded 1 verdicts by asked in {self.saved}",
                                            "2 cited claims: 1 supported, 0 partial, 0 unsupported, 1 pending"]))
        self.assertEqual(json.loads(self.saved.read_text())["reviews"][WAITS]["by"], "asked")

    def test_set_without_by_is_a_usage_mistake_and_records_nothing(self):
        code, lines = self.review("set", WAITS, "supported")
        self.assertEqual((code, lines[-1]), (1, "FAIL: the following arguments are required: --by"))
        self.assertFalse(self.saved.exists())

    def test_help_says_what_the_review_does_and_ends_with_pass(self):
        with mock.patch.dict(os.environ, {"COLUMNS": "200"}):   # argparse wraps its help to the terminal's width
            code, out = captured(main, ["--help"])
        self.assertEqual(code, 0, out)
        self.assertIn("Review whether each cited claim in a typlore wiki is supported by the lines it cites.",
                      out.splitlines())
        self.assertEqual(out.splitlines()[-1], "PASS")


if __name__ == "__main__":
    unittest.main()
