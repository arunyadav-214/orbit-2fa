"""Local Windows vault. No fallback to plaintext and no network operations."""
from __future__ import annotations

import ctypes as ct
from ctypes import wintypes
from dataclasses import asdict
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import tempfile

from tokens import Account, InputError

MAGIC = b"ORBIT2FA\x01"
SALT_BYTES = 16
MAX_FILE = 4 * 1024 * 1024
ROUNDS = 600_000
CRYPTPROTECT_UI_FORBIDDEN = 1


class VaultError(Exception):
    """Safe message without account details or paths."""


def default_path() -> Path:
    if os.name != "nt" or not os.environ.get("LOCALAPPDATA"):
        raise VaultError("Saving a vault requires Windows and a local user profile.")
    return Path(os.environ["LOCALAPPDATA"]) / "Orbit2FA" / "vault.bin"


class _Blob(ct.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ct.c_void_p)]


def _dpapi(data: bytes, entropy: bytes, protect: bool) -> bytes:
    if os.name != "nt":
        raise VaultError("The vault requires Windows Data Protection.")
    library = ct.WinDLL("crypt32", use_last_error=True)
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    fn = library.CryptProtectData if protect else library.CryptUnprotectData
    ptr = ct.POINTER(_Blob)
    fn.argtypes = [ptr, ct.c_void_p, ptr, ct.c_void_p, ct.c_void_p, wintypes.DWORD, ptr]
    fn.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ct.c_void_p]
    kernel.LocalFree.restype = ct.c_void_p

    buf, extra = ct.create_string_buffer(data), ct.create_string_buffer(entropy)
    src = _Blob(len(data), ct.addressof(buf))
    salt = _Blob(len(entropy), ct.addressof(extra))
    dst = _Blob()
    try:
        ok = fn(ct.byref(src), None, ct.byref(salt), None, None,
                CRYPTPROTECT_UI_FORBIDDEN, ct.byref(dst))
        if not ok:
            raise ct.WinError(ct.get_last_error())
        return ct.string_at(dst.pbData, dst.cbData)
    finally:
        for block in (src, salt, dst):
            if block.pbData:
                ct.memset(block.pbData, 0, block.cbData)
        if dst.pbData:
            kernel.LocalFree(dst.pbData)


def _keys(password: str, salt: bytes) -> bytes:
    if not isinstance(password, str) or not 12 <= len(password) <= 512 or not password.strip():
        raise InputError("Choose a password of 12 to 512 characters.")
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ROUNDS, dklen=64)


def _read(path: Path) -> bytes:
    with path.open("rb") as stream:
        contents = stream.read(MAX_FILE + 1)
    if len(contents) > MAX_FILE:
        raise VaultError("This vault is too large. It has not been changed.")
    return contents


class Vault:
    """Keep the unlocked keys only for this session. Reject stale simultaneous writes."""

    def __init__(self, path: Path, salt: bytes, keys: bytes):
        self.path = path
        self.salt = salt
        self._keys = keys
        self._revision = None
        self.accounts: list[Account] = []

    @classmethod
    def create(cls, path: Path, password: str) -> Vault:
        salt = secrets.token_bytes(SALT_BYTES)
        vault = cls(path, salt, _keys(password, salt))
        vault.save([])
        return vault

    @classmethod
    def unlock(cls, path: Path, password: str) -> Vault:
        try:
            data = _read(path)
            start = len(MAGIC) + SALT_BYTES
            if not data.startswith(MAGIC) or len(data) <= start:
                raise ValueError
            salt = data[len(MAGIC):start]
            keys = _keys(password, salt)
            decoded = _dpapi(data[start:], keys[:32], False)
            tag, body = decoded[:32], decoded[32:]
            if not hmac.compare_digest(tag, hmac.digest(keys[32:], body, "sha256")):
                raise ValueError
            records = json.loads(body.decode("utf-8"))
            if type(records) is not list:
                raise ValueError
            accounts = [Account(**row) for row in records]
        except (OSError, ValueError, TypeError, RecursionError):
            raise VaultError("Check your password, Windows profile and vault file.") from None
        vault = cls(path, salt, keys)
        vault.accounts = accounts
        vault._revision = hashlib.sha256(data).digest()
        return vault

    def save(self, accounts: list[Account]) -> None:
        if not self._keys:
            raise VaultError("Unlock your vault first.")
        if os.name != "nt":
            raise VaultError("This vault requires Windows.")
        import msvcrt

        body = json.dumps([asdict(account) for account in accounts],
                          separators=(",", ":")).encode("utf-8")
        tag = hmac.digest(self._keys[32:], body, "sha256")
        tmp = None
        try:
            data = MAGIC + self.salt + _dpapi(tag + body, self._keys[:32], True)
            if len(data) > MAX_FILE:
                raise VaultError("The vault is full. No changes saved.")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            lock_path = self.path.with_suffix(".lock")
            with lock_path.open("a+b") as lock:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                try:
                    if self._revision is None:
                        if self.path.exists():
                            raise VaultError("A vault already exists. Reopen Orbit to unlock it.")
                    elif hashlib.sha256(_read(self.path)).digest() != self._revision:
                        raise VaultError("Vault changed elsewhere. Lock and unlock to reload.")
                    with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as stream:
                        tmp = Path(stream.name)
                        stream.write(data)
                        stream.flush()
                        os.fsync(stream.fileno())
                    if self._revision is None:
                        # On Windows rename fails if the destination already exists.
                        os.rename(tmp, self.path)
                    else:
                        os.replace(tmp, self.path)
                    tmp = None
                    self._revision = hashlib.sha256(data).digest()
                    self.accounts = list(accounts)
                finally:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            raise VaultError("Could not write the vault. Check access and close other copies.") from None
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass

    def lock(self) -> None:
        self._keys = b""
        self.accounts = []
