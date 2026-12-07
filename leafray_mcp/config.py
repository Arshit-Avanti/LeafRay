import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re

from .errors import Failure, ToolFailure
from .workspace import FixtureWorkspace, unlinked_path


class ServerArguments(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ToolFailure(Failure.INVALID_INPUT)


@dataclass(frozen=True)
class WorkerConfig:
    pipe_name: str
    grant_id: str
    token: str
    enable_write_tools: bool = False


@dataclass(frozen=True)
class Config:
    workspace: FixtureWorkspace
    ffprobe: Path
    worker: WorkerConfig | None = None

    @classmethod
    def from_args(cls, argv: list[str] | None) -> "Config":
        parser = ServerArguments(description="LeafRay read-only MCP over stdio", allow_abbrev=False)
        parser.add_argument("--project-root", required=True, type=Path)
        parser.add_argument("--fixture-sha256", required=True)
        parser.add_argument("--ffprobe", required=True, type=Path)
        parser.add_argument("--worker-pipe", default=None)
        parser.add_argument("--worker-grant-file", type=Path, default=None)
        parser.add_argument("--enable-worker-write-tools", action="store_true")
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[0-9a-f]{64}", args.fixture_sha256):
            raise ToolFailure(Failure.INVALID_INPUT)
        root = unlinked_path(args.project_root)
        if not root.is_dir() or not args.ffprobe.is_absolute():
            raise ToolFailure(Failure.INVALID_INPUT)
        executable = unlinked_path(args.ffprobe)
        if executable.name.lower() not in {"ffprobe", "ffprobe.exe"} or not executable.is_file():
            raise ToolFailure(Failure.PROBE_UNAVAILABLE)

        worker_cfg: WorkerConfig | None = None
        if args.worker_pipe is not None:
            if not args.worker_pipe.startswith(r"\\.\pipe\leafray_") or args.worker_grant_file is None:
                raise ToolFailure(Failure.INVALID_INPUT)
            grant_path = unlinked_path(args.worker_grant_file)
            if not grant_path.is_file():
                raise ToolFailure(Failure.INVALID_INPUT)
            grant_data = json.loads(grant_path.read_text(encoding="utf-8"))
            grant_id = grant_data.get("grant_id")
            token = grant_data.get("token")
            if not isinstance(grant_id, str) or not isinstance(token, str) or not grant_id or not token:
                raise ToolFailure(Failure.INVALID_INPUT)
            worker_cfg = WorkerConfig(
                pipe_name=args.worker_pipe,
                grant_id=grant_id,
                token=token,
                enable_write_tools=bool(args.enable_worker_write_tools),
            )
        elif args.worker_grant_file is not None or args.enable_worker_write_tools:
            raise ToolFailure(Failure.INVALID_INPUT)

        return cls(FixtureWorkspace(root, args.fixture_sha256), executable, worker_cfg)
