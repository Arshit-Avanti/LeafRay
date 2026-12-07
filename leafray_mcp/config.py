import argparse
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import stat

from .errors import Failure, ToolFailure
from .workspace import FixtureWorkspace, opened_path, unlinked_path

MAX_GRANT_FILE_BYTES = 4096


class ServerArguments(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ToolFailure(Failure.INVALID_INPUT)


@dataclass(frozen=True)
class WorkerConfig:
    pipe_name: str
    grant_id: str
    token: str = field(repr=False)
    enable_write_tools: bool = False
    expected_server_pid: int | None = None
    server_auth_key: bytes | None = field(default=None, repr=False)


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
        parser.add_argument("--worker-endpoint-file", type=Path, default=None)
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
            with grant_path.open("rb") as grant_file:
                info = os.fstat(grant_file.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or opened_path(grant_file, grant_path) != grant_path):
                    raise ToolFailure(Failure.DENIED)
                raw_grant = grant_file.read(MAX_GRANT_FILE_BYTES + 1)
            if len(raw_grant) > MAX_GRANT_FILE_BYTES:
                raise ToolFailure(Failure.INVALID_INPUT)
            try:
                grant_data = json.loads(raw_grant.decode("utf-8"))
            except (ValueError, RecursionError):
                raise ToolFailure(Failure.INVALID_INPUT) from None
            if not isinstance(grant_data, dict):
                raise ToolFailure(Failure.INVALID_INPUT)
            grant_id = grant_data.get("grant_id")
            token = grant_data.get("token")
            if not isinstance(grant_id, str) or not isinstance(token, str) or not grant_id or not token:
                raise ToolFailure(Failure.INVALID_INPUT)
            expected_pid = grant_data.get("expected_server_pid")
            if expected_pid is not None and (not isinstance(expected_pid, int) or expected_pid <= 0):
                raise ToolFailure(Failure.INVALID_INPUT)
            auth_hex = grant_data.get("server_auth_key_hex")
            server_auth_key = None
            if auth_hex is not None:
                if not isinstance(auth_hex, str) or len(auth_hex) != 64:
                    raise ToolFailure(Failure.INVALID_INPUT)
                try:
                    server_auth_key = bytes.fromhex(auth_hex)
                except ValueError:
                    raise ToolFailure(Failure.INVALID_INPUT) from None
            if args.worker_endpoint_file is not None:
                ep_path = unlinked_path(args.worker_endpoint_file)
                if not ep_path.is_file():
                    raise ToolFailure(Failure.INVALID_INPUT)
                try:
                    ep_data = json.loads(ep_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    raise ToolFailure(Failure.INVALID_INPUT) from None
                if expected_pid is None and isinstance(ep_data.get("expected_server_pid"), int):
                    expected_pid = ep_data["expected_server_pid"]
                if server_auth_key is None and isinstance(ep_data.get("server_auth_key_hex"), str):
                    try:
                        server_auth_key = bytes.fromhex(ep_data["server_auth_key_hex"])
                    except ValueError:
                        raise ToolFailure(Failure.INVALID_INPUT) from None
            worker_cfg = WorkerConfig(
                pipe_name=args.worker_pipe,
                grant_id=grant_id,
                token=token,
                enable_write_tools=bool(args.enable_worker_write_tools),
                expected_server_pid=expected_pid,
                server_auth_key=server_auth_key,
            )
        elif args.worker_grant_file is not None or args.worker_endpoint_file is not None or args.enable_worker_write_tools:
            raise ToolFailure(Failure.INVALID_INPUT)

        return cls(FixtureWorkspace(root, args.fixture_sha256), executable, worker_cfg)
