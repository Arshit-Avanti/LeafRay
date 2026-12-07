from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import stat

from .errors import Failure, ToolFailure

PROJECT_ID = "stage00c"
MEDIA_ID = "synthetic-clip"
FIXTURE_MAX_BYTES = 2 * 1024 * 1024


def unlinked_path(path: Path) -> Path:
    if not path.is_absolute() or ".." in path.parts or (os.name == "nt" and len(path.drive) != 2):
        raise ToolFailure(Failure.DENIED)
    for component in (*reversed(path.parents), path):
        info = component.lstat()
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ToolFailure(Failure.DENIED)
    return path.resolve(strict=True)


def opened_path(file, path: Path) -> Path:
    if os.name != "nt":
        if not os.path.samestat(os.fstat(file.fileno()), path.stat()):
            raise ToolFailure(Failure.DENIED)
        return path.resolve(strict=True)
    import ctypes
    from ctypes import wintypes
    import msvcrt

    get_path = ctypes.WinDLL("kernel32", use_last_error=True).GetFinalPathNameByHandleW
    get_path.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    get_path.restype = wintypes.DWORD
    buffer = ctypes.create_unicode_buffer(32768)
    length = get_path(msvcrt.get_osfhandle(file.fileno()), buffer, len(buffer), 0)
    if not 0 < length < len(buffer):
        raise ToolFailure(Failure.DENIED)
    return Path(buffer.value.removeprefix("\\\\?\\"))


@dataclass(frozen=True)
class FixtureWorkspace:
    root: Path
    sha256: str

    def check_project(self, project_id: str) -> None:
        if project_id != PROJECT_ID:
            raise ToolFailure(Failure.DENIED)

    def read_fixture(self, project_id: str, media_id: str) -> bytes:
        self.check_project(project_id)
        if media_id != MEDIA_ID:
            raise ToolFailure(Failure.DENIED)
        try:
            root = unlinked_path(self.root)
            fixture = root / "media" / "synthetic.mp4"
            if unlinked_path(fixture) != fixture:
                raise ToolFailure(Failure.DENIED)
            with fixture.open("rb") as file:
                info = os.fstat(file.fileno())
                if opened_path(file, fixture) != fixture or info.st_nlink != 1:
                    raise ToolFailure(Failure.DENIED)
                if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= FIXTURE_MAX_BYTES:
                    raise ToolFailure(Failure.MEDIA_INVALID)
                data = file.read(FIXTURE_MAX_BYTES + 1)
                if len(data) != info.st_size:
                    raise ToolFailure(Failure.MEDIA_INVALID)
        except OSError:
            raise ToolFailure(Failure.MEDIA_UNAVAILABLE) from None
        if hashlib.sha256(data).hexdigest() != self.sha256:
            raise ToolFailure(Failure.DENIED)
        return data
