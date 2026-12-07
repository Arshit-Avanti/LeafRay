"""Handle-relative no-clobber rename, and deletion of recorded file identities only."""

from contextlib import contextmanager
import ctypes as ct
from ctypes import wintypes as w
import msvcrt
import os
from pathlib import Path

import win32con
import win32file

from .errors import WorkerError, WorkerFailure
from .local_files import identity, locked_directory
from .security import verify_opened_file


@contextmanager
def owned_file(path, *, new=False):
    """Hold parent chain and exclusive write/delete rights through verification and rename."""
    with locked_directory(path.parent):
        access = win32con.GENERIC_READ | win32con.DELETE
        if new:
            access |= win32con.GENERIC_WRITE
        handle = win32file.CreateFile(str(path), access, win32con.FILE_SHARE_READ, None,
                                      win32con.CREATE_NEW if new else win32con.OPEN_EXISTING,
                                      win32file.FILE_FLAG_OPEN_REPARSE_POINT, None)
        with os.fdopen(msvcrt.open_osfhandle(handle.Detach(), os.O_BINARY |
                       (os.O_RDWR if new else os.O_RDONLY)), "w+b" if new else "rb") as file:
            verify_opened_file(file, path)
            yield file


def _set_info(file, kind, data):
    setter = ct.WinDLL("kernel32", use_last_error=True).SetFileInformationByHandle
    setter.argtypes = [w.HANDLE, ct.c_int, ct.c_void_p, w.DWORD]
    if not setter(msvcrt.get_osfhandle(file.fileno()), kind, ct.byref(data), ct.sizeof(data)):
        raise ct.WinError(ct.get_last_error())


def rename_new(file, destination: Path):
    # FILE_RENAME_INFO with ReplaceIfExists false. Caller pins destination parents.
    name = str(destination)
    class Rename(ct.Structure):
        _fields_ = [("replace", w.DWORD), ("root", w.HANDLE), ("length", w.DWORD),
                    ("name", w.WCHAR * (len(name.encode("utf-16-le")) // 2 + 1))]
    try:
        _set_info(file, 3, Rename(length=len(name.encode("utf-16-le")), name=name))
    except FileExistsError:
        raise WorkerError(WorkerFailure.DENIED) from None


def discard_owned(path, expected):
    try:
        with owned_file(path) as file:
            if identity(file) != expected:
                raise WorkerError(WorkerFailure.DENIED)
            _set_info(file, 4, ct.c_ubyte(1))  # FileDispositionInfo
    except OSError as exc:
        if exc.winerror != 2:
            raise

