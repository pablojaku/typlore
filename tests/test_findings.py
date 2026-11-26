"""Tests for how a run ends (src/typlore/findings.py): findings worst first, then PASS or FAIL."""

import unittest

import helpers  # noqa: F401  (puts src/ on sys.path)
from typlore.findings import Finding, report


def run(findings, strict=False):
    lines: list[str] = []
    passed, counted = report(findings, strict=strict, say=lines.append)
    return passed, counted, lines


class Report(unittest.TestCase):
    def test_failures_come_first_then_pages_in_order_and_each_page_keeps_its_order(self):
        findings = [Finding("WARN", "b", "second b"), Finding("FAIL", "z", "bad"),
                    Finding("WARN", "a", "only a"), Finding("WARN", "b", "third b")]
        self.assertEqual(run(findings)[2], ["  FAIL z: bad", "  WARN a: only a",
                                            "  WARN b: second b", "  WARN b: third b"])

    def test_a_failure_fails_and_warnings_fail_only_when_strict(self):
        self.assertEqual(run([])[:2], (True, "0 failures, 0 warnings"))
        self.assertEqual(run([Finding("WARN", "a", "w")])[:2], (True, "0 failures, 1 warnings"))
        self.assertEqual(run([Finding("WARN", "a", "w")], strict=True)[:2], (False, "0 failures, 1 warnings"))
        self.assertEqual(run([Finding("FAIL", "a", "f")])[:2], (False, "1 failures, 0 warnings"))


if __name__ == "__main__":
    unittest.main()
