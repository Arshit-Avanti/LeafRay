"""Windows handle checks and no-replace publication for operator-selected media."""

from contextlib import ExitStack, contextmanager
import hashlib
import msvcrt
import os
from pathlib import Path
import stat

import win32con
import win32file

from .errors import WorkerError, WorkerFailure
from .security import verify_opened_file

DATA_ROOT = Path(r"D:\LeafRayData")
MAX_MEDIA = 128 * 1024 * 1024
DISK_RESERVE = 1024 ** 3


def check_local(path: Path) -> None:
    if (not path.is_absolute() or len(path.drive) != 2
            or win32file.GetDriveType(path.anchor) != win32file.DRIVE_FIXED
            or any(part in (".", "..") or part.endswith((" ", ".")) or ":" in part
                   or any(ord(c) < 32 for c in part) or Path(part).is_reserved()
                   for part in path.parts[1:])):
        raise WorkerError(WorkerFailure.DENIED)


def check_data_root(root: Path) -> None:
    check_local(root)
    if root != DATA_ROOT and not root.is_relative_to(DATA_ROOT / "temp"):
        raise WorkerError(WorkerFailure.DENIED)


@contextmanager
def locked_directory(path: Path, *, create=False):
    """Pin each directory before descending. Deny write/delete sharing on ancestors."""
    check_local(path)
    with ExitStack() as stack:
        for directory in (*reversed(path.parents), path):
            if create and directory != Path(path.anchor):
                directory.mkdir(exist_ok=True)
            handle = win32file.CreateFile(
                str(directory), 0x80, win32con.FILE_SHARE_READ,
                None, win32con.OPEN_EXISTING, win32con.FILE_FLAG_BACKUP_SEMANTICS
                | win32file.FILE_FLAG_OPEN_REPARSE_POINT, None)
            stack.callback(handle.Close)
            attrs = win32file.GetFileInformationByHandle(handle)[0]
            final = Path(win32file.GetFinalPathNameByHandle(handle, 0).removeprefix("\\\\?\\"))
            if (final != directory or attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or not attrs & stat.FILE_ATTRIBUTE_DIRECTORY):
                raise WorkerError(WorkerFailure.DENIED)
        yield path


@contextmanager
def locked_reader(path: Path):
    check_local(path)
    with locked_directory(path.parent):
        handle = win32file.CreateFile(str(path), win32con.GENERIC_READ, win32con.FILE_SHARE_READ,
                                      None, win32con.OPEN_EXISTING,
                                      win32file.FILE_FLAG_OPEN_REPARSE_POINT, None)
        with os.fdopen(msvcrt.open_osfhandle(handle.Detach(), os.O_RDONLY | os.O_BINARY), "rb") as file:
            verify_opened_file(file, path)
            if os.fstat(file.fileno()).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise WorkerError(WorkerFailure.DENIED)
            yield file


def identity(file) -> str:
    info = os.fstat(file.fileno())
    return f"{info.st_dev:x}:{info.st_ino:x}"


def fingerprint(file) -> str:
    file.seek(0)
    digest = hashlib.file_digest(file, "sha256").hexdigest()
    file.seek(0)
    return digest
