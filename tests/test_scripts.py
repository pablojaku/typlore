"""Tests for scripts/check.sh."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, make_repo, make_wiki, page

README = "".join(f"line {n}\n" for n in range(1, 6))


def script(name: str, *args: str) -> subprocess.CompletedProcess:
    # A new session has no controlling terminal, like an agent's shell.
    return subprocess.run(["bash", str(ROOT / "scripts" / name), *args],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL, start_new_session=True)


class Scripts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        project = Path(self.tmp.name)
        sha = make_repo(project / "repo", {"README.md": README})
        good = page("intro", sha, body='Claim.#src("README.md", lines: (1, 2))')
        self.wiki = make_wiki(project, project / "repo", {"intro": good})

    def tearDown(self):
        self.tmp.cleanup()

    def test_usage_mistakes_print_usage_and_end_with_fail(self):
        for name, args in (("check.sh", ()), ("check.sh", (str(self.wiki), "--nope"))):
            with self.subTest(script=name, args=args):
                result = script(name, *args)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("usage:", result.stdout)
                self.assertTrue(result.stdout.rstrip().splitlines()[-1].startswith("FAIL"), result.stdout)

    def test_check_is_read_only_and_ends_with_pass(self):
        result = script("check.sh", str(self.wiki))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(result.stdout.rstrip().splitlines()[-1].startswith("PASS"))
        self.assertFalse((self.wiki / "dist").exists())


if __name__ == "__main__":
    unittest.main()
