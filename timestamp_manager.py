"""Windows file timestamp inspection and update helpers."""

import ctypes
import os
from datetime import datetime, timezone
from ctypes import wintypes


GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
FILE_SHARE_DELETE = 0x00000004
OPEN_EXISTING = 3
FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
FILETIME_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)


class FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", wintypes.DWORD),
        ("dwHighDateTime", wintypes.DWORD),
    ]


def inspect_timestamps(path):
    """Return local Created, Modified, and Accessed times for a path."""
    stat = os.stat(path)
    return {
        "created": datetime.fromtimestamp(stat.st_ctime),
        "modified": datetime.fromtimestamp(stat.st_mtime),
        "accessed": datetime.fromtimestamp(stat.st_atime),
    }


def _to_filetime(value):
    if value.year < 1601:
        raise ValueError("Windows timestamps cannot be earlier than 1601-01-01.")
    if value.tzinfo is None:
        try:
            value = value.astimezone()
        except OverflowError as error:
            raise ValueError("The timestamp is outside the Windows-supported range.") from error
    try:
        utc_value = value.astimezone(timezone.utc)
    except OverflowError as error:
        raise ValueError("The timestamp is outside the Windows-supported range.") from error
    delta = utc_value - FILETIME_EPOCH
    ticks = (
        (delta.days * 86400 + delta.seconds) * 10_000_000
        + delta.microseconds * 10
    )
    if ticks < 0:
        raise ValueError("Windows timestamps cannot be earlier than 1601-01-01.")
    return FILETIME(ticks & 0xFFFFFFFF, ticks >> 32)


def update_timestamps(path, updates):
    """Update only the named timestamps, preserving all other file times."""
    if os.name != "nt":
        raise OSError("Timestamp updates are supported on Windows only.")
    if not updates:
        raise ValueError("Select at least one timestamp to update.")
    if set(updates) - {"created", "modified", "accessed"}:
        raise ValueError("Only Created, Modified, and Accessed timestamps can be updated.")
    filetimes = {name: _to_filetime(value) for name, value in updates.items()}

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    )
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.SetFileTime.argtypes = (
        wintypes.HANDLE,
        ctypes.POINTER(FILETIME),
        ctypes.POINTER(FILETIME),
        ctypes.POINTER(FILETIME),
    )
    kernel32.SetFileTime.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL

    flags = FILE_FLAG_BACKUP_SEMANTICS if os.path.isdir(path) else 0
    handle = kernel32.CreateFileW(
        os.fspath(path),
        GENERIC_WRITE,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
        None,
        OPEN_EXISTING,
        flags,
        None,
    )
    if handle == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        success = kernel32.SetFileTime(
            handle,
            ctypes.byref(filetimes["created"]) if "created" in filetimes else None,
            ctypes.byref(filetimes["accessed"]) if "accessed" in filetimes else None,
            ctypes.byref(filetimes["modified"]) if "modified" in filetimes else None,
        )
        if not success:
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel32.CloseHandle(handle)
