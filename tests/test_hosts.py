"""Site installation and recovery against real temporary directories."""

import unittest
from pathlib import Path
from unittest import mock

from helpers import temp_dir
from typlore.findings import CheckError
from typlore.hosts import MARKER, install_site


class InstallSite(unittest.TestCase):
    def setUp(self):
        self.root = temp_dir(self)
        self.built = self.root / "built"
        self.out = self.root / "published"
        self.built.mkdir()
        self.out.mkdir()
        (self.built / "index.html").write_text("new site")
        (self.out / MARKER).write_text("previous build")
        (self.out / "index.html").write_text("last good site")

    def staging(self):
        return list(self.root.glob(".published-*"))

    def test_a_successful_install_replaces_the_site_and_removes_its_backup(self):
        install_site(self.built, self.out)
        self.assertEqual((self.out / "index.html").read_text(), "new site")
        self.assertTrue((self.out / MARKER).is_file())
        self.assertEqual(self.staging(), [])

    def test_a_failed_or_interrupted_swap_restores_the_previous_site(self):
        for error in (OSError("swap failed"), KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__):
                rename = Path.rename

                def fail_swap(path, target):
                    if path.name == "site" and target == self.out:
                        raise error
                    return rename(path, target)

                with mock.patch.object(Path, "rename", fail_swap):
                    with self.assertRaises(type(error)) as caught:
                        install_site(self.built, self.out)
                self.assertIs(caught.exception, error)
                self.assertTrue(self.out.is_dir(), "the previous site was deleted")
                self.assertEqual((self.out / "index.html").read_text(), "last good site")
                self.assertEqual(self.staging(), [])

    def test_an_interrupt_just_after_moving_the_previous_site_restores_it(self):
        rename = Path.rename

        def interrupt_move(path, target):
            result = rename(path, target)
            if path == self.out:
                raise KeyboardInterrupt
            return result

        with mock.patch.object(Path, "rename", interrupt_move):
            with self.assertRaises(KeyboardInterrupt):
                install_site(self.built, self.out)
        self.assertTrue(self.out.is_dir(), "the previous site was deleted")
        self.assertEqual((self.out / "index.html").read_text(), "last good site")
        self.assertEqual(self.staging(), [])

    def test_a_failed_rollback_preserves_the_backup_and_reports_where_it_is(self):
        rename = Path.rename
        backups = []

        def fail_swap_and_rollback(path, target):
            if target == self.out:
                if path.name == "old":
                    backups.append(path)
                    raise PermissionError("restore denied")
                raise OSError("swap failed")
            return rename(path, target)

        with mock.patch.object(Path, "rename", fail_swap_and_rollback):
            with self.assertRaises(Exception) as caught:
                install_site(self.built, self.out)
        self.assertEqual(len(backups), 1)
        self.assertTrue(backups[0].is_dir(), "the last good site was deleted after rollback failed")
        self.assertEqual((backups[0] / "index.html").read_text(), "last good site")
        self.assertTrue((backups[0] / MARKER).is_file())
        self.assertIsInstance(caught.exception, CheckError)
        self.assertIn(str(backups[0]), str(caught.exception))
        self.assertIn(str(self.out), str(caught.exception))
        self.assertIn("restore denied", str(caught.exception))

    def test_an_interrupt_after_restoration_keeps_the_original_failure(self):
        rename = Path.rename
        error = OSError("swap failed")

        def interrupt_restored(path, target):
            if path.name == "site" and target == self.out:
                raise error
            result = rename(path, target)
            if path.name == "old":
                raise KeyboardInterrupt
            return result

        with mock.patch.object(Path, "rename", interrupt_restored):
            with self.assertRaises(OSError) as caught:
                install_site(self.built, self.out)
        self.assertIs(caught.exception, error)
        self.assertEqual((self.out / "index.html").read_text(), "last good site")
        self.assertEqual(self.staging(), [])


if __name__ == "__main__":
    unittest.main()
