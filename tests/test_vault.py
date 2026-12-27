"""Use a temporary folder and synthetic credentials only."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tokens import Account, InputError
from vault import Vault, VaultError


@unittest.skipUnless(os.name == "nt", "Requires Windows DPAPI")
class VaultTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "data" / "vault.bin"
        self.password = "public test phrase 123"
        self.account = Account("Demo only", "sample@example.org", "JBSWY3DPEHPK3PXP")
        self.store = Vault.create(self.path, self.password)
        self.store.save([self.account])

    def test_encryption_and_reopen(self):
        disk = self.path.read_bytes()
        for field in (self.password, self.account.secret, self.account.service, self.account.username):
            self.assertNotIn(field.encode(), disk)
        self.store.lock()
        self.assertFalse(self.store.accounts)
        with self.assertRaises(VaultError):
            self.store.save([])
        restored = Vault.unlock(self.path, self.password)
        self.assertEqual(restored.accounts, [self.account])

    def test_bad_password_and_damage(self):
        with self.assertRaises(VaultError):
            Vault.unlock(self.path, "incorrect test password")
        data = self.path.read_bytes()
        self.path.write_bytes(data[:64] + bytes([data[64] ^ 1]) + data[65:])
        with self.assertRaises(VaultError):
            Vault.unlock(self.path, self.password)
        self.path.write_bytes(b"bad")
        with self.assertRaises(VaultError):
            Vault.unlock(self.path, self.password)

    def test_conflicts(self):
        with self.assertRaises(VaultError):
            Vault.create(self.path, self.password)
        old = Vault.unlock(self.path, self.password)
        self.store.save([])
        with self.assertRaises(VaultError):
            old.save([self.account])
        self.assertFalse(Vault.unlock(self.path, self.password).accounts)

    def test_unsuccessful_save(self):
        original = self.path.read_bytes()
        with patch("vault.os.replace", side_effect=OSError):
            with self.assertRaises(VaultError):
                self.store.save([])
        self.assertEqual(self.store.accounts, [self.account])
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(len(list(self.path.parent.iterdir())), 2)

    def test_reject_short_password(self):
        with self.assertRaises(InputError):
            Vault.create(self.path, "short")
