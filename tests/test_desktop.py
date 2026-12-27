"""Integration tests with a hidden Tk window, temporary storage and a fake clipboard."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from clip import CodeClipboard


class ClipboardTests(unittest.TestCase):
    def test_only_clear_our_copy(self):
        clipboard = CodeClipboard.__new__(CodeClipboard)
        user = clipboard.user = Mock()
        clipboard.sequence = 22
        clipboard.deadline = 0
        user.GetClipboardSequenceNumber.return_value = 23
        clipboard.clear_if_due()
        user.EmptyClipboard.assert_not_called()
        self.assertIsNone(clipboard.sequence)
        clipboard.sequence = 23
        clipboard.deadline = time.monotonic() + 100
        clipboard.clear_if_due()
        user.EmptyClipboard.assert_not_called()
        clipboard.clear_if_due(True)
        user.EmptyClipboard.assert_called_once()
        self.assertIsNone(clipboard.sequence)

    def test_busy_clipboard_retries(self):
        clipboard = CodeClipboard.__new__(CodeClipboard)
        user = clipboard.user = Mock()
        clipboard.sequence, clipboard.deadline = 33, 0
        user.OpenClipboard.return_value = False
        clipboard.clear_if_due()
        self.assertEqual(clipboard.sequence, 33)
        user.OpenClipboard.return_value = True
        user.GetClipboardSequenceNumber.return_value = 33
        clipboard.clear_if_due()
        self.assertIsNone(clipboard.sequence)


@unittest.skipUnless(os.name == "nt", "Requires Windows and Tk")
class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        from orbit import Orbit
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.temp_file = Path(folder.name) / "test.bin"
        self.ui = Orbit(self.root, self.temp_file, clip=Mock())
        self.password = "passphrase just for tests"
        self.errors = []
        self.root.report_callback_exception = lambda *err: self.errors.append(err)
        self.root.update()

    def tearDown(self):
        self.root.after_cancel(self.ui.timer)
        self.ui.release()
        self.ui.board.destroy()
        self.root.update()
        self.assertEqual(self.errors, [])

    def create_vault(self):
        for entry in self.ui.entries.values():
            entry.insert(0, self.password)
        self.ui.submit()
        self.root.update()
        self.assertIsNotNone(self.ui.vault)

    def test_demo(self):
        ui = self.ui
        ui.start_demo()
        ui.select(2)
        with patch("time.time", return_value=59):
            ui.entries["code"].insert(0, ui.accounts[2].code())
            ui.submit()
            self.assertIn("Success", ui.board.itemcget(ui.status, "text"))
            ui.copy()
            self.assertEqual(ui.clip.copy.call_args.args[1], ui.accounts[2].code())
            self.assertEqual(ui.clip.copy.call_args.args[2], 1)
        ui.toggle_code()
        self.assertTrue(ui.hidden)
        ui.lock()
        self.assertFalse(self.temp_file.exists())
        self.assertEqual(ui.screen, "welcome")

    def test_vault_flow(self):
        ui = self.ui
        self.create_vault()
        ui.add()
        ui.entries["service"].insert(0, "Example service")
        ui.entries["secret"].insert(0, "JBSWY3DPEHPK3PXP")
        ui.submit()
        self.assertEqual(len(ui.accounts), 1)
        ui.add(link=True)
        ui.entries["uri"].insert(0, "otpauth://totp/College:test?secret=GEZDGNBVGY3TQOJQ")
        ui.submit()
        self.assertEqual(len(ui.accounts), 2)
        ui.manage()
        ui.entries["service"].insert("end", " portal")
        ui.submit()
        ui.lock()
        self.assertIsNone(ui.vault)
        ui.entries["password"].insert(0, self.password)
        ui.submit()
        ui.search.insert(0, "portal")
        ui.filter_rows()
        self.assertEqual(ui.matches(), [1])
        ui.select_first()
        self.assertEqual(ui.accounts[ui.current].service, "College portal")
        ui.manage()
        ui.confirm_remove()
        self.assertEqual(len(ui.accounts), 2)
        ui.submit()
        self.assertEqual(len(ui.accounts), 1)
        ui.add()
        ui.entries["secret"].insert(0, "private draft")
        ui.last_action -= 301
        self.root.after_cancel(ui.timer)
        ui.tick()
        self.assertEqual(ui.screen, "welcome")
        self.assertIsNone(ui.vault)
        self.assertNotIn("secret", ui.entries)
