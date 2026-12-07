import argparse
from dataclasses import dataclass
from pathlib import Path
import re

from .errors import Failure, ToolFailure
from .workspace import FixtureWorkspace, unlinked_path


class ServerArguments(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ToolFailure(Failure.INVALID_INPUT)


@dataclass(frozen=True)
class Config:
    workspace: FixtureWorkspace
    ffprobe: Path

    @classmethod
    def from_args(cls, argv: list[str] | None) -> "Config":
        parser = ServerArguments(description="LeafRay read-only MCP over stdio", allow_abbrev=False)
        parser.add_argument("--project-root", required=True, type=Path)
        parser.add_argument("--fixture-sha256", required=True)
        parser.add_argument("--ffprobe", required=True, type=Path)
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[0-9a-f]{64}", args.fixture_sha256):
            raise ToolFailure(Failure.INVALID_INPUT)
        root = unlinked_path(args.project_root)
        if not root.is_dir() or not args.ffprobe.is_absolute():
            raise ToolFailure(Failure.INVALID_INPUT)
        executable = unlinked_path(args.ffprobe)
        if executable.name.lower() not in {"ffprobe", "ffprobe.exe"} or not executable.is_file():
            raise ToolFailure(Failure.PROBE_UNAVAILABLE)
        return cls(FixtureWorkspace(root, args.fixture_sha256), executable)
