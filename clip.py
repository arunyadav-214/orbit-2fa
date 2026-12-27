"""Copy only on explicit request. No clipboard reads. Never clear newer content."""
import ctypes as ct
from ctypes import wintypes
import time


class CodeClipboard:
    def __init__(self):
        self.sequence = None
        self.deadline = 0
        self.user = u = ct.WinDLL("user32", use_last_error=True)
        self.kernel = k = ct.WinDLL("kernel32", use_last_error=True)
        u.OpenClipboard.argtypes = [wintypes.HWND]
        u.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
        u.RegisterClipboardFormatW.restype = wintypes.UINT
        u.GetClipboardSequenceNumber.restype = wintypes.DWORD
        u.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        u.SetClipboardData.restype = wintypes.HANDLE
        k.GlobalAlloc.argtypes = [wintypes.UINT, ct.c_size_t]
        k.GlobalAlloc.restype = wintypes.HANDLE
        for fn in (k.GlobalLock, k.GlobalUnlock, k.GlobalFree):
            fn.argtypes = [wintypes.HANDLE]
        k.GlobalLock.restype = ct.c_void_p
        k.GlobalFree.restype = wintypes.HANDLE

    def _put(self, fmt, data):
        handle = self.kernel.GlobalAlloc(2, len(data))  # GMEM_MOVEABLE
        if not handle:
            raise OSError
        try:
            pointer = self.kernel.GlobalLock(handle)
            if not pointer:
                raise OSError
            try:
                ct.memmove(pointer, data, len(data))
            finally:
                self.kernel.GlobalUnlock(handle)
            if not self.user.SetClipboardData(fmt, handle):
                raise OSError
            handle = None  # Windows now owns this block
        finally:
            if handle:
                self.kernel.GlobalFree(handle)

    def copy(self, hwnd, code, seconds):
        u = self.user
        exclude = u.RegisterClipboardFormatW("ExcludeClipboardContentFromMonitorProcessing")
        if not exclude or not u.OpenClipboard(hwnd):
            raise OSError
        try:
            if not u.EmptyClipboard():
                raise OSError
            self._put(exclude, b"\x01\x00\x00\x00")
            self._put(13, (code + "\0").encode("utf-16-le"))  # CF_UNICODETEXT
            self.sequence = u.GetClipboardSequenceNumber() or None
            self.deadline = time.monotonic() + max(0, min(seconds, 15))
        finally:
            u.CloseClipboard()

    def clear_if_due(self, force=False):
        if self.sequence is None:
            return
        if force:
            self.deadline = 0
        if time.monotonic() < self.deadline or not self.user.OpenClipboard(None):
            return
        try:
            if self.user.GetClipboardSequenceNumber() != self.sequence or self.user.EmptyClipboard():
                self.sequence = None
        finally:
            self.user.CloseClipboard()
