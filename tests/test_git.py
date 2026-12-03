"""Integration tests for the read-only Git adapter, against a real temp repo."""

import os
import subprocess
import unittest

from helpers import GIT_ENV, commit_files, git, make_repo, temp_dir
from typlore.git import Git, split_lines
from typlore.findings import CheckError


class GitAdapter(unittest.TestCase):
    def setUp(self):
        self.tmp = temp_dir(self)
        self.repo = self.tmp / "repo"
        self.first = make_repo(self.repo, {"a.md": "one\ntwo\nthree\n", "b.md": "b\n"})
        self.git = Git(self.repo)

    def test_head_and_commit_exists(self):
        self.assertEqual(self.git.head(), self.first)
        self.assertTrue(self.git.commit_exists(self.first))
        self.assertFalse(self.git.commit_exists("0" * 40))

    def test_a_file_id_is_not_a_commit(self):
        blob = git(self.repo, "rev-parse", "HEAD:a.md")
        self.assertIs(self.git.commit_exists(blob), False)

    def test_line_count_reads_committed_bytes_only(self):
        (self.repo / "a.md").write_text("changed in the working tree only\n")
        self.assertEqual(self.git.line_count(self.first, "a.md"), 3)
        self.assertIsNone(self.git.line_count(self.first, "missing.md"))

    def test_a_cited_file_is_read_once_and_split_as_git_numbers_lines(self):
        lines = self.git.lines(self.first, "a.md")
        self.assertIs(self.git.lines(self.first, "a.md"), lines)       # the second ask is the cached list
        self.assertEqual(self.git.line_count(self.first, "a.md"), len(lines))
        self.assertEqual(split_lines("a\n\nb"), ["a", "", "b"])
        self.assertEqual(split_lines("a\r\nb\n"), ["a", "b"])           # a Windows line end
        self.assertEqual(split_lines(""), [])

    def test_line_count_counts_a_last_line_without_newline(self):
        sha = commit_files(self.repo, {"c.md": "x\ny"})
        self.assertEqual(self.git.line_count(sha, "c.md"), 2)

    def test_lines_are_numbered_like_git_whatever_the_bytes(self):
        sha = commit_files(self.repo, {"ff.c": "l1\nl2\n\fl3\nl4\nl5\n"})
        (self.repo / "crlf.txt").write_bytes(b"a\r\nb\r\nlone\rcr\n")
        (self.repo / "latin1.c").write_bytes("/* M\xfcller */\nint x;\n".encode("latin-1"))
        sha = commit_files(self.repo, {})
        self.assertEqual(self.git.line_count(sha, "ff.c"), 5)          # a form feed isn't a line end
        self.assertEqual(self.git.line_count(sha, "crlf.txt"), 3)      # nor is a lone \r
        self.assertEqual(self.git.line_count(sha, "latin1.c"), 2)      # not UTF-8: still counted
        self.assertIn("\ufffd", self.git.file_text(sha, "latin1.c"))

    def test_path_exists_for_files_and_folders(self):
        sha = commit_files(self.repo, {"docs/x.md": "x\n"})
        self.assertTrue(self.git.path_exists(sha, "docs"))
        self.assertTrue(self.git.path_exists(sha, "docs/"))
        self.assertTrue(self.git.path_exists(sha, "docs/x.md"))
        self.assertFalse(self.git.path_exists(sha, "docs/y.md"))
        self.assertFalse(self.git.path_exists(self.first, "docs/x.md"))

    def test_a_commit_the_repo_lacks_holds_no_file(self):
        self.assertIsNone(self.git.file_text("0" * 40, "a.md"))
        self.assertIs(self.git.path_exists("0" * 40, "a.md"), False)

    def test_status_leaves_the_index_untouched(self):
        index = self.repo / ".git" / "index"
        before = index.read_bytes()
        os.utime(self.repo / "a.md", (1, 1))  # stale stat data: plain git status rewrites the index
        self.assertEqual(self.git.uncommitted(["a.md"]), [])
        self.assertEqual(index.read_bytes(), before)

    def test_fsmonitor_in_the_repo_config_starts_no_daemon(self):
        git(self.repo, "config", "core.fsmonitor", "true")
        try:
            os.utime(self.repo / "a.md", (1, 1))
            self.git.uncommitted(["a.md"])
            self.git.changed_since(self.first, ["a.md"])
            self.assertEqual([p.name for p in (self.repo / ".git").iterdir() if "fsmonitor" in p.name], [])
        finally:  # if one did start, don't leave it running
            subprocess.run(["git", "-C", str(self.repo), "fsmonitor--daemon", "stop"], capture_output=True)

    def test_a_partial_clone_is_read_without_downloading(self):
        commit_files(self.repo, {"a.md": "changed\n"})
        git(self.repo, "config", "uploadpack.allowFilter", "true")
        clone = self.tmp / "clone"
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", self.repo.as_uri(), str(clone)],
                       check=True, capture_output=True, env=GIT_ENV)
        objects = lambda: sorted(p for p in (clone / ".git" / "objects").rglob("*") if p.is_file())
        before = objects()
        partial = Git(clone)
        self.assertTrue(partial.path_exists(self.first, "a.md"))       # the trees are there
        self.assertEqual(partial.line_count(partial.head(), "a.md"), 1)  # and HEAD's files
        with self.assertRaises(CheckError) as stop:
            partial.line_count(self.first, "a.md")                      # the old a.md isn't
        short = git(self.repo, "rev-parse", "--short=7", self.first)
        self.assertEqual(str(stop.exception),
                         f"a.md is in commit {short}, but its contents aren't in this clone (a partial clone?), "
                         "and the check doesn't download. Download them once, then check again: "
                         f"git -C {clone} cat-file -e {self.first}:a.md")
        self.assertIsNone(partial.line_count(self.first, "nope.md"))
        self.assertEqual(partial.changed_since(self.first, ["a.md"]), ["a.md"])
        self.assertEqual(partial.uncommitted(["a.md"]), [])
        self.assertEqual(objects(), before)                             # nothing was fetched

    def test_changed_since_lists_only_requested_paths(self):
        commit_files(self.repo, {"a.md": "new\n", "b.md": "new b\n"})
        self.assertEqual(self.git.changed_since(self.first, ["a.md"]), ["a.md"])
        self.assertEqual(self.git.changed_since(self.first, []), [])

    def test_changed_since_lists_a_renamed_file_under_both_names(self):
        git(self.repo, "mv", "b.md", "c.md")
        git(self.repo, "commit", "-q", "-m", "rename")
        self.assertEqual(self.git.changed_since(self.first, ["b.md", "c.md"]), ["b.md", "c.md"])

    def test_paths_are_paths_not_patterns(self):
        files = {"app/[slug]/page.tsx": "a\n", "app/s/page.tsx": "b\n", "star*.txt": "c\n", "starX.txt": "d\n"}
        sha = commit_files(self.repo, files)
        commit_files(self.repo, {"app/s/page.tsx": "B\n", "starX.txt": "D\n", "a.md": "new\n"})
        (self.repo / "app/s/page.tsx").write_text("edited\n")
        cited = ["app/[slug]/page.tsx", "star*.txt"]
        self.assertEqual(self.git.changed_since(sha, cited), [])     # [slug] and * match only themselves
        self.assertEqual(self.git.uncommitted(cited), [])
        self.assertEqual(self.git.changed_since(sha, [":!a.md", "a.md"]), ["a.md"])  # no exclude magic
        self.assertEqual(self.git.changed_since(sha, ["app"]), ["app/s/page.tsx"])  # a folder still counts

    def test_uncommitted_lists_modified_and_untracked_paths(self):
        (self.repo / "a.md").write_text("edited\n")
        (self.repo / "new.md").write_text("untracked\n")
        self.assertEqual(sorted(self.git.uncommitted(["a.md", "new.md", "b.md"])),
                         ["a.md", "new.md"])

    def test_uncommitted_with_no_paths_lists_nothing(self):
        (self.repo / "a.md").write_text("edited\n")
        self.assertEqual(self.git.uncommitted([]), [])

    def test_uncommitted_lists_each_file_in_an_untracked_folder(self):
        (self.repo / "docs" / "sub").mkdir(parents=True)
        (self.repo / "docs" / "sub" / "new.md").write_text("untracked\n")
        self.assertEqual(self.git.uncommitted(["docs"]), ["docs/sub/new.md"])


if __name__ == "__main__":
    unittest.main()
