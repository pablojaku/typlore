"""Tests for scripts/build.sh and scripts/check.sh."""

import os
import pty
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

    def test_build_with_yes_writes_dist_and_ends_with_pass(self):
        result = script("build.sh", str(self.wiki), "-y")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.rstrip().splitlines()[-1], "PASS")
        self.assertIn("Plan:", result.stdout)
        self.assertTrue((self.wiki / "dist" / "index.html").is_file())

    def test_build_without_a_terminal_or_yes_fails_and_changes_nothing(self):
        result = script("build.sh", str(self.wiki))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertTrue(result.stdout.rstrip().splitlines()[-1].startswith("FAIL"), result.stdout)
        self.assertIn("-y", result.stdout)
        self.assertFalse((self.wiki / "dist").exists())

    def test_usage_mistakes_print_usage_and_end_with_fail(self):
        for name, args in (("build.sh", ()), ("build.sh", (str(self.wiki), "--nope")), ("check.sh", ()),
                           ("check.sh", (str(self.wiki), "--nope"))):
            with self.subTest(script=name, args=args):
                result = script(name, *args)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("usage:", result.stdout)
                self.assertTrue(result.stdout.rstrip().splitlines()[-1].startswith("FAIL"), result.stdout)

    def test_answering_no_cancels_with_fail_and_changes_nothing(self):
        pid, fd = pty.fork()  # the child gets its own session, with the pty as its terminal
        if pid == 0:
            try:
                os.execvp("bash", ["bash", str(ROOT / "scripts" / "build.sh"), str(self.wiki)])
            finally:
                os._exit(127)
        out = b""

        def read_until(marker: bytes) -> None:
            nonlocal out
            while marker not in out:
                try:
                    chunk = os.read(fd, 1024)
                except OSError:  # the child closed the terminal
                    return
                if not chunk:
                    return
                out += chunk

        read_until(b"Proceed?")
        os.write(fd, b"n\n")
        read_until(b"\0")  # everything, until the child exits
        _, status = os.waitpid(pid, 0)
        os.close(fd)
        text = out.decode().replace("\r", "")
        self.assertEqual(os.waitstatus_to_exitcode(status), 1, text)
        self.assertEqual(text.rstrip().splitlines()[-1], "FAIL: cancelled; nothing changed")
        self.assertFalse((self.wiki / "dist").exists())

    def test_check_is_read_only_and_ends_with_pass(self):
        result = script("check.sh", str(self.wiki))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(result.stdout.rstrip().splitlines()[-1].startswith("PASS"))
        self.assertFalse((self.wiki / "dist").exists())


if __name__ == "__main__":
    unittest.main()
