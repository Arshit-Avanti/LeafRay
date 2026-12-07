"""Local CLI for operating the LeafRay Stage 00-D worker without external agents."""

import argparse
import asyncio
import json
from pathlib import Path

from .db import Database
from .errors import configure_worker_logging
from .ipc import WorkerPipeServer
from .worker import LeafRayWorker


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="LeafRay Stage 00-D local worker CLI")
    parser.add_argument("--data-root", type=Path, default=Path(r"D:\LeafRayData"))
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("health", help="Initialize DB if needed and print worker health.")

    p_proj = sub.add_parser("create-project", help="Create a disposable local project.")
    p_proj.add_argument("--project-id", required=True)
    p_proj.add_argument("--name", required=True)
    p_proj.add_argument("--workspace", type=Path, required=True)

    p_grant = sub.add_parser("issue-grant", help="Issue a scoped permission grant for a client.")
    p_grant.add_argument("--client-id", required=True)
    p_grant.add_argument("--project-id", required=True)
    p_grant.add_argument("--scopes", nargs="+", required=True)
    p_grant.add_argument("--ttl-seconds", type=int, default=3600)

    p_rev = sub.add_parser("revoke-grant", help="Revoke an existing grant.")
    p_rev.add_argument("--grant-id", required=True)

    p_bak = sub.add_parser("backup", help="Create an online SQLite backup.")
    p_bak.add_argument("--target", type=Path, required=True)

    p_res = sub.add_parser("restore", help="Restore a backup into a new data root.")
    p_res.add_argument("--source", type=Path, required=True)

    p_srv = sub.add_parser("serve", help="Run worker execution loop and Named Pipe IPC server.")
    p_srv.add_argument("--pipe-name", default=r"\\.\pipe\leafray_worker_dev")
    return parser


def main(argv: list[str] | None = None) -> int:
    configure_worker_logging()
    args = build_parser().parse_args(argv)
    if args.command == "restore":
        restored = Database.restore_from(args.source, args.data_root / "projects" / "leafray.sqlite3")
        print(json.dumps({"restored": True, "integrity_ok": restored.integrity_check()}))
        return 0
    worker = LeafRayWorker(data_root=args.data_root)

    if args.command == "health":
        print(json.dumps(worker.health(), indent=2))
        return 0
    if args.command == "create-project":
        print(json.dumps(worker.repo.create_project(
            project_id=args.project_id, name=args.name, workspace_root=args.workspace
        ), indent=2))
        return 0
    if args.command == "issue-grant":
        print(json.dumps(worker.permissions.issue_grant(
            client_id=args.client_id, project_id=args.project_id,
            scopes=args.scopes, ttl_seconds=args.ttl_seconds
        ), indent=2))
        return 0
    if args.command == "revoke-grant":
        worker.permissions.revoke_grant(args.grant_id)
        print(json.dumps({"revoked": args.grant_id}))
        return 0
    if args.command == "backup":
        worker.db.backup_to(args.target)
        print(json.dumps({"backed_up_to": str(args.target)}))
        return 0
    if args.command == "serve":
        pipe_server = WorkerPipeServer(worker, args.pipe_name)
        worker.startup()
        try:
            pipe_server.start()
            asyncio.run(worker.run_loop())
        except KeyboardInterrupt:
            worker.stop()
        finally:
            pipe_server.stop()
            worker.shutdown_sync()
        return 0
    return 1
