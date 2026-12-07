"""Local CLI for operating the LeafRay Stage 00-D/00-R worker without external agents."""

import argparse
import asyncio
import json
from pathlib import Path

from .db import Database
from .decoder import BIN, PINS, setup_decoder_profile
from .errors import WorkerError, WorkerFailure, configure_worker_logging
from .ipc import WorkerPipeServer
from .local_files import check_data_root, fingerprint, locked_reader
from .worker import LeafRayWorker


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="LeafRay local worker CLI")
    parser.add_argument("--data-root", type=Path, default=Path(r"D:\LeafRayData"))
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("health", help="Initialize DB if needed and print worker health.")
    sub.add_parser("setup-decoder", help="Create the zero-capability Windows AppContainer decoder profile and verify pinned codecs.")

    p_proj = sub.add_parser("create-project", help="Create a disposable local project.")
    p_proj.add_argument("--project-id", required=True)
    p_proj.add_argument("--name", required=True)
    p_proj.add_argument("--workspace", type=Path, default=None)

    p_imp = sub.add_parser("import-media", help="Import an operator-selected H.264/AAC MP4 into the worker media store.")
    p_imp.add_argument("--project-id", required=True)
    p_imp.add_argument("--source", type=Path, required=True)

    p_ren = sub.add_parser("local-render", help="Queue (and optionally execute) a bounded 6s H.264 render job for an imported asset.")
    p_ren.add_argument("--project-id", required=True)
    p_ren.add_argument("--asset-id", required=True)
    p_ren.add_argument("--idempotency-key", default=None)
    p_ren.add_argument("--wait", action="store_true", help="Run the worker loop until the submitted job finishes.")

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
    if args.command == "setup-decoder":
        setup_decoder_profile()
        verified = {}
        for tool, expected_sha in PINS.items():
            with locked_reader(BIN / f"{tool}.exe") as fh:
                actual = fingerprint(fh)
            if actual != expected_sha:
                raise WorkerError(WorkerFailure.DENIED)
            verified[tool] = actual
        print(json.dumps({"profile": "LeafRay.LocalDecoder", "verified_pins": verified}, indent=2))
        return 0

    if args.command == "restore":
        restored = Database.restore_from(args.source, args.data_root / "projects" / "leafray.sqlite3")
        print(json.dumps({"restored": True, "integrity_ok": restored.integrity_check()}))
        return 0
    worker = LeafRayWorker(data_root=args.data_root)

    if args.command == "health":
        print(json.dumps(worker.health(), indent=2))
        return 0
    if args.command == "create-project":
        if args.workspace is None:
            check_data_root(args.data_root)
            workspace = args.data_root / "projects" / args.project_id
        else:
            workspace = args.workspace
        print(json.dumps(worker.repo.create_project(
            project_id=args.project_id, name=args.name, workspace_root=workspace
        ), indent=2))
        return 0
    if args.command == "import-media":
        res = asyncio.run(worker.media.import_file(args.project_id, args.source))
        print(json.dumps(res, indent=2))
        return 0
    if args.command == "local-render":
        job = worker.scheduler.submit_job(
            project_id=args.project_id,
            task_type="local_render",
            payload={"asset_id": args.asset_id},
            idempotency_key=args.idempotency_key,
        )
        if args.wait:
            async def _run_wait():
                worker.startup()
                try:
                    await worker.drain_until_idle(timeout_seconds=60.0)
                finally:
                    worker.shutdown_sync()
            asyncio.run(_run_wait())
            job = worker.scheduler.get_job(job["job_id"])
        print(json.dumps(job, indent=2))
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
