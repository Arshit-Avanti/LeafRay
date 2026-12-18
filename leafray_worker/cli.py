"""Local CLI for operating the LeafRay worker, media store, proxies, and timelines."""

import argparse
import asyncio
from datetime import datetime, timedelta, timezone
import getpass
import json
import os
import secrets
from pathlib import Path
import sys
import threading

from pydantic import ValidationError

from .components import component_catalog, import_reviewed_overlay
from .creative_advice import CreativeSignals, FreeTierGrant, GeminiFreeAdvice, advice_schema
from .db import Database
from .composition import Canvas, CompositionSpec, FrameRate
from .decoder import BIN, PINS, setup_decoder_profile
from .desktop_ipc import DesktopOperatorServer
from .editing import CreativeBrief, TimelineReference
from .errors import WorkerError, WorkerFailure, configure_worker_logging
from .ipc import (
    WorkerPipeServer,
    read_endpoint_descriptor,
    remove_endpoint_descriptor,
    write_endpoint_descriptor,
)
from .local_files import check_data_root, fingerprint, locked_directory, locked_reader
from .production import ProductionRequest, production_status, submit_production
from .production_program import CompositionProgram
from .templates import CreativeIntent
from .timeline import ASPECT_PRESETS, ClipTransform, OutputProfile, TRANSITION_KINDS, TransitionSpec
from .worker import LeafRayWorker


def _default_endpoint_file(data_root: Path) -> Path:
    return data_root / "projects" / "worker_endpoint.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="LeafRay local worker CLI")
    parser.add_argument("--data-root", type=Path, default=Path(r"D:\LeafRayData"))
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("application-discover", help="Discover supported Windows applications and their integration status.")
    p_capcut = sub.add_parser("application-launch-capcut", help="Open the installed CapCut Desktop application.")
    p_capcut.add_argument("--authorize", action="store_true", help="Authorize local CapCut launch and Proton verification.")
    p_capcut.add_argument("--confirm-eligibility", action="store_true",
                          help="Confirm CapCut is permitted in the computer's actual location and for the account.")
    p_capcut.add_argument("--connect-vpn", action="store_true", help="Authorize use of Proton's configured connection.")
    p_vpn = sub.add_parser("application-vpn", help="Observe Proton VPN or use its authorized Connect control.")
    p_vpn.add_argument("--authorize", action="store_true", help="Authorize Proton TLS verification and optional connect.")
    p_vpn.add_argument("--connect", action="store_true")
    p_vpn.add_argument("--require-non-india", action="store_true")
    p_vpn.add_argument("--capture-window", action="store_true", help="Collect a screenshot digest from Proton's window.")
    p_vpn.add_argument("--watch-seconds", type=int, choices=range(121), metavar="0..120", default=0)

    p_app = sub.add_parser("application-run", help="Submit a typed edit session with explicit engine routing.")
    p_app.add_argument("--project-id", required=True)
    p_app.add_argument("--request-id", required=True)
    p_app.add_argument("--instructions", required=True, type=Path)
    p_app.add_argument("--wait", action="store_true")
    sub.add_parser("application-schema", help="Print the local edit session schema.")
    sub.add_parser("application-providers", help="List API-only creative planner availability.")
    p_planner = sub.add_parser("application-plan", help="Request a structured plan for an approved fixture.")
    p_planner.add_argument("--provider", required=True, help="Audited Windows Generic Credential target.")
    p_planner.add_argument("--brief", required=True, type=Path)
    p_planner.add_argument("--approved-fixture", action="store_true")

    sub.add_parser("health", help="Initialize DB if needed and print worker health.")
    sub.add_parser("setup-decoder", help="Create the zero-capability Windows AppContainer decoder profile and verify pinned codecs.")

    sub.add_parser("antigravity-probe", help="Check one included-quota Antigravity nonce with no project data.")
    sub.add_parser("production-components", help="List runtime component contracts and availability.")
    sub.add_parser("production-program-schema", help="Print the validated V2 production program schema.")
    overlay = sub.add_parser("import-reviewed-overlay", help="Import a hash-pinned AG-02 alpha fixture into a disposable project.")
    overlay.add_argument("--project-id", required=True)
    overlay.add_argument("--component-id", required=True)

    sub.add_parser("creative-advice-schema", help="Print the JSON contract for the manual Antigravity handoff.")
    advice = sub.add_parser("creative-advice", help="Request one structured suggestion for approved fixture metadata.")
    advice.add_argument("--signals", type=Path, required=True, help="Local CreativeSignals JSON.")
    advice.add_argument("--approved-fixture", required=True, choices=["approved_synthetic", "approved_public"])
    advice.add_argument("--confirmed-billing-disabled", required=True, action="store_true",
                        help="Attest that the designated key belongs to a currently eligible Free tier project.")
    production = sub.add_parser("produce", help="Queue analysis, an editable timeline, and a validated video.")
    production.add_argument("--project-id", required=True)
    production.add_argument("--asset-id", action="append", default=[])
    production.add_argument("--brief", type=Path, help="Local CreativeIntent JSON.")
    production.add_argument("--advice", type=Path, help="Optional structured creative advice JSON.")
    production.add_argument("--program", type=Path, help="Optional local V2 composition program JSON.")
    production.add_argument("--request-id", default=None)
    production.add_argument("--cpu", action="store_true")
    production.add_argument("--wait", action="store_true")

    p_proj = sub.add_parser("create-project", help="Create a disposable local project.")
    p_proj.add_argument("--project-id", required=True)
    p_proj.add_argument("--name", required=True)
    p_proj.add_argument("--workspace", type=Path, default=None)

    p_imp = sub.add_parser("import-media", help="Import an operator-selected video, audio, or image file into the worker media store.")
    p_imp.add_argument("--project-id", required=True)
    p_imp.add_argument("--source", type=Path, required=True)

    p_list_m = sub.add_parser("list-media", help="List imported media assets and cached proxies for a project.")
    p_list_m.add_argument("--project-id", required=True)

    analyze = sub.add_parser("analyze-footage", help="Queue analysis of up to 120 seconds of an imported source.")
    analyze.add_argument("--project-id", required=True)
    analyze.add_argument("--asset-id", required=True)
    analyze.add_argument("--start-us", type=int, default=0)
    analyze.add_argument("--end-us", type=int)
    analyze.add_argument("--sampling", choices=("standard", "detailed"), default="standard")
    analyze.add_argument("--idempotency-key")
    analyze.add_argument("--wait", action="store_true")

    analysis_list = sub.add_parser("footage-list", help="List analysis receipts for a project asset.")
    analysis_list.add_argument("--project-id", required=True)
    analysis_list.add_argument("--asset-id", required=True)
    analysis_list.add_argument("--limit", type=int, default=20)
    analysis_list.add_argument("--offset", type=int, default=0)

    analysis_get = sub.add_parser("footage-get", help="Read a versioned analysis by project and receipt ID.")
    analysis_get.add_argument("--project-id", required=True)
    analysis_get.add_argument("--analysis-id", required=True)

    planning = sub.add_parser("timeline-planning-context", help="Read the scoped timeline, creative brief and footage evidence.")
    planning.add_argument("--reference", type=Path, required=True)
    planning.add_argument("--brief", type=Path, required=True)
    planning.add_argument("--analysis-id", action="append", default=[])
    planning.add_argument("--grant-id", required=True)

    p_proxy = sub.add_parser("generate-proxy", help="Generate or reuse a cached 540p H.264/AAC proxy for a video asset.")
    p_proxy.add_argument("--project-id", required=True)
    p_proxy.add_argument("--asset-id", required=True)

    p_ren = sub.add_parser("local-render", help="Queue (and optionally execute) a bounded 6s H.264 render job for an imported asset.")
    p_ren.add_argument("--project-id", required=True)
    p_ren.add_argument("--asset-id", required=True)
    p_ren.add_argument("--idempotency-key", default=None)
    p_ren.add_argument("--wait", action="store_true", help="Run the worker loop until the submitted job finishes.")

    p_tl_c = sub.add_parser("timeline-create", help="Create a new versioned project timeline.")
    p_tl_c.add_argument("--project-id", required=True)
    p_tl_c.add_argument("--name", required=True)
    p_tl_c.add_argument("--aspect-ratio", choices=["16:9", "9:16", "1:1", "custom"], default="16:9")
    p_tl_c.add_argument("--width", type=int, default=None)
    p_tl_c.add_argument("--height", type=int, default=None)
    p_tl_c.add_argument("--fps", type=int, default=30)
    p_tl_c.add_argument("--fps-denominator", type=int, default=1)
    p_tl_c.add_argument("--composition", action="store_true", help="Create a frame-addressed v2 composition.")

    p_tl_l = sub.add_parser("timeline-list", help="List timelines in a project.")
    p_tl_l.add_argument("--project-id", required=True)

    p_tl_s = sub.add_parser("timeline-show", help="Show the full JSON specification of a timeline.")
    p_tl_s.add_argument("--project-id", required=True)
    p_tl_s.add_argument("--timeline-id", required=True)
    p_tl_s.add_argument("--revision", type=int)

    for command in ("timeline-validate-proposal", "timeline-apply-proposal"):
        proposal = sub.add_parser(command)
        proposal.add_argument("--proposal", type=Path, required=True)
        proposal.add_argument("--evidence", type=Path)
        proposal.add_argument("--analysis-id", action="append", default=[])
        proposal.add_argument("--grant-id", required=True)

    p_tl_add = sub.add_parser("timeline-add-clip", help="Append or place a clip onto a timeline track.")
    p_tl_add.add_argument("--project-id", required=True)
    p_tl_add.add_argument("--timeline-id", required=True)
    p_tl_add.add_argument("--expected-revision", type=int, required=True)
    p_tl_add.add_argument("--asset-id", required=True)
    p_tl_add.add_argument("--track-index", type=int, default=0)
    p_tl_add.add_argument("--audio-track", action="store_true")
    p_tl_add.add_argument("--start-ms", type=int, default=None)
    p_tl_add.add_argument("--in-ms", type=int, default=0)
    p_tl_add.add_argument("--out-ms", type=int, default=None)
    p_tl_add.add_argument("--scale-mode", choices=["fit", "fill", "stretch"], default="fit")
    p_tl_add.add_argument("--opacity", type=float, default=1.0)
    p_tl_add.add_argument("--x", type=int, default=0)
    p_tl_add.add_argument("--y", type=int, default=0)
    p_tl_add.add_argument("--width", type=int, default=None)
    p_tl_add.add_argument("--height", type=int, default=None)
    p_tl_add.add_argument("--transition", choices=list(TRANSITION_KINDS), default="hard_cut")
    p_tl_add.add_argument("--transition-ms", type=int, default=0)
    p_tl_add.add_argument("--volume", type=float, default=1.0)
    p_tl_add.add_argument("--muted", action="store_true")
    p_tl_add.add_argument("--fade-in-ms", type=int, default=0)
    p_tl_add.add_argument("--fade-out-ms", type=int, default=0)

    p_tl_trim = sub.add_parser("timeline-trim-clip", help="Update in/out trim bounds (and optional placement) of a clip.")
    p_tl_trim.add_argument("--project-id", required=True)
    p_tl_trim.add_argument("--timeline-id", required=True)
    p_tl_trim.add_argument("--expected-revision", type=int, required=True)
    p_tl_trim.add_argument("--clip-id", required=True)
    p_tl_trim.add_argument("--in-ms", type=int, required=True)
    p_tl_trim.add_argument("--out-ms", type=int, required=True)
    p_tl_trim.add_argument("--start-ms", type=int, default=None)

    p_tl_split = sub.add_parser("timeline-split-clip", help="Split a video clip into two sequential clips at an offset.")
    p_tl_split.add_argument("--project-id", required=True)
    p_tl_split.add_argument("--timeline-id", required=True)
    p_tl_split.add_argument("--expected-revision", type=int, required=True)
    p_tl_split.add_argument("--clip-id", required=True)
    p_tl_split.add_argument("--split-offset-ms", type=int, required=True)

    p_tl_ord = sub.add_parser("timeline-reorder", help="Reorder clips on a timeline video track.")
    p_tl_ord.add_argument("--project-id", required=True)
    p_tl_ord.add_argument("--timeline-id", required=True)
    p_tl_ord.add_argument("--expected-revision", type=int, required=True)
    p_tl_ord.add_argument("--track-index", type=int, default=0)
    p_tl_ord.add_argument("--clip-ids", nargs="+", required=True)

    p_tl_tr = sub.add_parser("timeline-set-transition", help="Set incoming transition on a base-track clip.")
    p_tl_tr.add_argument("--project-id", required=True)
    p_tl_tr.add_argument("--timeline-id", required=True)
    p_tl_tr.add_argument("--expected-revision", type=int, required=True)
    p_tl_tr.add_argument("--clip-id", required=True)
    p_tl_tr.add_argument("--transition", choices=list(TRANSITION_KINDS), required=True)
    p_tl_tr.add_argument("--transition-ms", type=int, default=0)

    p_tl_r = sub.add_parser("render-timeline", help="Queue (and optionally execute) a preview or final timeline render.")
    p_tl_r.add_argument("--project-id", required=True)
    p_tl_r.add_argument("--timeline-id", required=True)
    p_tl_r.add_argument("--revision", type=int, help="Render this historical revision; default pins the head.")
    p_tl_r.add_argument("--mode", choices=["preview", "final"], default="final")
    p_tl_r.add_argument("--idempotency-key", default=None)
    p_tl_r.add_argument("--wait", action="store_true")

    p_js = sub.add_parser("job-status", help="Inspect worker job status, progress, events, and result.")
    p_js.add_argument("--job-id", required=True)

    p_jc = sub.add_parser("job-cancel", help="Request cancellation of a queued or running job.")
    p_jc.add_argument("--project-id", required=True)
    p_jc.add_argument("--job-id", required=True)

    p_grant = sub.add_parser("issue-grant", help="Issue a scoped permission grant for a client.")
    p_grant.add_argument("--client-id", required=True)
    p_grant.add_argument("--project-id", required=True)
    p_grant.add_argument("--scopes", nargs="+", required=True)
    p_grant.add_argument("--ttl-seconds", type=int, default=3600)
    p_grant.add_argument("--endpoint-file", type=Path, default=None)
    p_grant.add_argument("--no-endpoint-file", action="store_true")

    p_rev = sub.add_parser("revoke-grant", help="Revoke an existing grant.")
    p_rev.add_argument("--grant-id", required=True)

    p_bak = sub.add_parser("backup", help="Create an online SQLite backup.")
    p_bak.add_argument("--target", type=Path, required=True)

    p_res = sub.add_parser("restore", help="Restore a backup into a new data root.")
    p_res.add_argument("--source", type=Path, required=True)

    p_srv = sub.add_parser("serve", help="Run worker execution loop and Named Pipe IPC server.")
    p_srv.add_argument("--pipe-name", default=r"\\.\pipe\leafray_worker_dev")
    p_srv.add_argument("--endpoint-file", type=Path, default=None)

    p_dsrv = sub.add_parser("desktop-serve", help="Run parent-authenticated Desktop Named Pipe IPC server.")
    p_vgem = sub.add_parser("verify-gemini-routes", help="Independently verify dual Gemini 3.8 Flash credentials without exposing secrets.")
    p_vgem.add_argument("--billing-disabled-confirmed", nargs="*", default=[], help="Confirmed billing-disabled target names.")
    p_vgem.add_argument("--live-test", action="store_true", help="Run synthetic live check only on confirmed billing-disabled targets.")
    p_dsrv.add_argument("--pipe-name", required=True)
    return parser


def _wait_worker(worker: LeafRayWorker, timeout_seconds: float = 180.0) -> None:
    async def _run_wait():
        worker.startup()
        try:
            await worker.drain_until_idle(timeout_seconds=timeout_seconds)
        finally:
            worker.shutdown_sync()

    asyncio.run(_run_wait())


def _read_edit_json(path: Path) -> object:
    try:
        with locked_reader(path.absolute()) as source:
            raw = source.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024:
            raise ValueError
        return json.loads(raw)
    except (OSError, ValueError, RecursionError):
        raise WorkerError(WorkerFailure.INVALID_INPUT) from None


def _application_command(args) -> int:
    from .control_runtime import local_runtime

    # Load the deterministic controller under the same deny-by-default boundary.
    with local_runtime():
        from .application_controller import ApplicationController, ApplicationEditRequest, UnsupportedEdit

        controller = ApplicationController()
    if args.command == "application-schema":
        print(json.dumps(ApplicationEditRequest.model_json_schema(), indent=2))
        return 0
    if args.command == "application-discover":
        with local_runtime():
            evidence = controller.discover()
        print(json.dumps(evidence, indent=2))
        return 0
    if args.command in {"application-providers", "application-plan"}:
        from dataclasses import asdict

        from .application_planning import (
            PROVIDERS, ApplicationCreativeBrief, PlannerUnavailable, plan_application_edit,
        )

        if args.command == "application-providers":
            print(json.dumps([asdict(provider) for provider in PROVIDERS], indent=2))
            return 0
        try:
            brief = ApplicationCreativeBrief.model_validate(_read_edit_json(args.brief))
            plan = plan_application_edit(args.provider, brief, approved_fixture=args.approved_fixture)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        except PlannerUnavailable as exc:
            print(json.dumps({"status": "blocked", "reason": str(exc)}), file=sys.stderr)
            return 2
        print(plan.model_dump_json(indent=2))
        return 0
    if args.command == "application-launch-capcut":
        with local_runtime() as runtime:
            report = controller.launch_capcut(
                authorized=args.authorize, eligible=args.confirm_eligibility, connect_vpn=args.connect_vpn,
            )
        print(json.dumps({**report, "runtime": runtime.snapshot()}, indent=2))
        return 0 if report["status"] in {"ready", "already_open"} else 2
    if args.command == "application-vpn":
        from dataclasses import asdict
        import time

        from leafray_stack.autonomous.proton_vpn import ProtonVpnController

        if (args.connect or args.capture_window) and not args.authorize:
            raise WorkerError(WorkerFailure.DENIED)
        with local_runtime() as runtime:
            vpn = ProtonVpnController(authorized=args.authorize)
            status = (vpn.ensure_connected(require_non_india=args.require_non_india)
                      if args.connect else vpn.observe(require_non_india=args.require_non_india))
            observations = [asdict(status)]
            deadline = time.monotonic() + args.watch_seconds
            recovery_available = args.connect
            while status.connected and time.monotonic() < deadline:
                time.sleep(min(5, max(0, deadline - time.monotonic())))
                status = vpn.observe(require_non_india=args.require_non_india)
                observations.append(asdict(status))
                remaining = deadline - time.monotonic()
                if not status.connected and recovery_available and remaining > 1:
                    recovery_available = False
                    status = vpn.ensure_connected(
                        timeout_s=min(remaining, 25), require_non_india=args.require_non_india,
                    )
                    observations.append(asdict(status))
            window = vpn.capture_window() if args.capture_window else None
        print(json.dumps({"observations": observations, "window": window, "runtime": runtime.snapshot()}, indent=2))
        return 0 if status.connected else 2
    try:
        request = ApplicationEditRequest.model_validate(_read_edit_json(args.instructions))
        with local_runtime():
            worker = LeafRayWorker(data_root=args.data_root) if controller.route(request).scheduled_engine else None
            report = controller.submit(worker, args.project_id, args.request_id, request)
    except ValidationError:
        raise WorkerError(WorkerFailure.INVALID_INPUT) from None
    except UnsupportedEdit as exc:
        print(json.dumps({"status": "blocked", "route": controller.route(request).receipt(), "reason": str(exc)}))
        return 2
    if args.wait and report["jobs"]:
        report["jobs"] = asyncio.run(controller.run_jobs(worker, report["jobs"]))
        report["status"] = ("succeeded" if all(j["status"] == "succeeded" for j in report["jobs"])
                            else "incomplete")
    print(json.dumps(report, indent=2))
    return 0 if report["status"] in {"submitted", "succeeded"} else 2


def main(argv: list[str] | None = None) -> int:
    from leafray_stack.runtime_paths import configure_runtime_paths

    configure_worker_logging()
    args = build_parser().parse_args(argv)
    configure_runtime_paths(args.data_root)
    if args.command in {"application-discover", "application-vpn", "application-schema",
                        "application-run", "application-providers", "application-plan", "application-launch-capcut"}:
        return _application_command(args)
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

    if args.command == "antigravity-probe":
        from .antigravity import probe_included_antigravity

        check_data_root(args.data_root)
        scratch = args.data_root / "temp"
        with locked_directory(scratch, create=True):
            result = asyncio.run(probe_included_antigravity(scratch))
        print(json.dumps(result, indent=2))
        return 0

    if args.command == "production-program-schema":
        print(json.dumps(CompositionProgram.model_json_schema(), indent=2))
        return 0

    if args.command == "production-components":
        print(json.dumps(component_catalog(), indent=2))
        return 0

    if args.command == "creative-advice-schema":
        print(json.dumps(advice_schema(), indent=2))
        return 0

    if args.command == "verify-gemini-routes":
        from leafray_stack.autonomous.ai_provider import verify_dual_gemini_configurations
        rep = verify_dual_gemini_configurations(
            confirmed_billing_disabled_targets=tuple(args.billing_disabled_confirmed),
            live_test=bool(args.live_test),
        )
        print(json.dumps(rep, indent=2))
        return 0

    if args.command == "creative-advice":
        try:
            signals = CreativeSignals.model_validate(_read_edit_json(args.signals))
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        grant = FreeTierGrant(datetime.now(timezone.utc) + timedelta(minutes=5), 1, args.approved_fixture)
        provider = GeminiFreeAdvice(grant)
        try:
            receipt = asyncio.run(provider.advise(signals))
        except WorkerError:
            if provider.diagnostic:
                print(json.dumps({"provider": "gemini-developer-api", "diagnostic": provider.diagnostic}),
                      file=sys.stderr)
            raise
        print(json.dumps({
            "provider": receipt.provider, "model": receipt.model,
            "input_tokens": receipt.input_tokens, "output_tokens": receipt.output_tokens,
        }), file=sys.stderr)
        print(receipt.advice.model_dump_json())
        return 0

    worker = LeafRayWorker(data_root=args.data_root)

    if args.command == "import-reviewed-overlay":
        asset = asyncio.run(import_reviewed_overlay(worker.media, args.project_id, args.component_id))
        print(json.dumps(asset, indent=2))
        return 0

    if args.command == "produce":
        try:
            intent = CreativeIntent.model_validate(_read_edit_json(args.brief)) if args.brief else CreativeIntent()
            req = ProductionRequest.model_validate({
                "asset_ids": args.asset_id, "intent": intent, "prefer_qsv": not args.cpu,
                "creative_advice": _read_edit_json(args.advice) if args.advice else None,
                "program": _read_edit_json(args.program) if args.program else None,
            })
            request_id = args.request_id or secrets.token_hex(16)
            if not 8 <= len(request_id) <= 80 or not request_id.isascii() or not all(
                c.isalnum() or c in "-_" for c in request_id
            ):
                raise WorkerError(WorkerFailure.INVALID_INPUT)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        job = submit_production(worker, args.project_id, req, request_id)
        if args.wait:
            _wait_worker(worker, timeout_seconds=1800.0)
        status = production_status(worker, args.project_id, job["job_id"])
        print(json.dumps(status, indent=2))
        return int(args.wait and status["job"]["status"] != "succeeded")

    if args.command == "health":
        print(json.dumps(worker.health(), indent=2))
        return 0
    if args.command == "create-project":
        if args.workspace is None:
            check_data_root(args.data_root)
            workspace = args.data_root / "projects" / args.project_id
        else:
            workspace = args.workspace
        print(
            json.dumps(
                worker.repo.create_project(
                    project_id=args.project_id, name=args.name, workspace_root=workspace
                ),
                indent=2,
            )
        )
        return 0
    if args.command == "import-media":
        res = asyncio.run(worker.media.import_file(args.project_id, args.source))
        print(json.dumps(res, indent=2))
        return 0
    if args.command == "list-media":
        print(json.dumps({"assets": worker.media.list_assets(args.project_id)}, indent=2))
        return 0
    if args.command == "analyze-footage":
        job = worker.scheduler.submit_job(
            project_id=args.project_id, task_type="footage_analysis", timeout_seconds=160, max_attempts=1,
            payload={"asset_id": args.asset_id, "start_us": args.start_us, "end_us": args.end_us,
                     "sampling": args.sampling}, idempotency_key=args.idempotency_key,
        )
        if args.wait:
            _wait_worker(worker, timeout_seconds=170)
            job = worker.scheduler.get_job(job["job_id"])
        print(json.dumps(job, indent=2))
        return int(args.wait and job["status"] != "succeeded")
    if args.command == "footage-list":
        print(json.dumps({"analyses": worker.footage.list(args.project_id, args.asset_id,
                                                        limit=args.limit, offset=args.offset)}, indent=2))
        return 0
    if args.command == "footage-get":
        print(worker.footage.get(args.project_id, args.analysis_id).model_dump_json(indent=2))
        return 0
    if args.command == "timeline-planning-context":
        try:
            reference = TimelineReference.model_validate(_read_edit_json(args.reference))
            brief = CreativeBrief.model_validate(_read_edit_json(args.brief))
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        result = worker.editing.context(reference, brief, analysis_ids=args.analysis_id, grant_id=args.grant_id,
                                        token=getpass.getpass("LeafRay grant token: "))
        print(result.model_dump_json(indent=2))
        return 0
    if args.command == "generate-proxy":
        res = asyncio.run(worker.media.ensure_proxy(args.project_id, args.asset_id))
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
            _wait_worker(worker, timeout_seconds=90.0)
            job = worker.scheduler.get_job(job["job_id"])
        print(json.dumps(job, indent=2))
        return 0
    if args.command == "timeline-create":
        if args.aspect_ratio == "custom":
            if not args.width or not args.height:
                raise WorkerError(WorkerFailure.INVALID_INPUT)
            w, h = args.width, args.height
        else:
            default_w, default_h = ASPECT_PRESETS[args.aspect_ratio]["final"]
            w = args.width or default_w
            h = args.height or default_h
        try:
            if args.composition:
                profile = {"composition": CompositionSpec(output=Canvas(
                    width=w, height=h, frame_rate=FrameRate(numerator=args.fps, denominator=args.fps_denominator),
                ))}
            else:
                if args.fps_denominator != 1:
                    raise WorkerError(WorkerFailure.INVALID_INPUT)
                profile = {"output_profile": OutputProfile(aspect_ratio=args.aspect_ratio, width=w, height=h, fps=args.fps)}
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        result = worker.timelines.create_timeline(project_id=args.project_id, name=args.name, **profile)
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "timeline-list":
        print(json.dumps({"timelines": worker.timelines.list_timelines(args.project_id)}, indent=2))
        return 0
    if args.command == "timeline-show":
        print(json.dumps(worker.timelines.get_timeline(args.project_id, args.timeline_id, args.revision), indent=2))
        return 0
    if args.command in ("timeline-validate-proposal", "timeline-apply-proposal"):
        proposal = _read_edit_json(args.proposal)
        evidence = _read_edit_json(args.evidence) if args.evidence else []
        if not isinstance(evidence, list):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        auth = {"grant_id": args.grant_id, "token": getpass.getpass("LeafRay grant token: ")}
        if args.command == "timeline-validate-proposal":
            result = worker.editing.validate(proposal, evidence=evidence, analysis_ids=args.analysis_id, **auth)
            print(result.model_dump_json(indent=2))
            return int(result.candidate is None)
        print(json.dumps(worker.editing.apply(proposal, evidence=evidence, analysis_ids=args.analysis_id, **auth), indent=2))
        return 0
    if args.command == "timeline-add-clip":
        transform = ClipTransform(
            scale_mode=args.scale_mode,
            opacity=args.opacity,
            x=args.x,
            y=args.y,
            width=args.width,
            height=args.height,
        )
        trans = TransitionSpec(kind=args.transition, duration_ms=args.transition_ms)
        tl = worker.timelines.add_clip(
            project_id=args.project_id,
            timeline_id=args.timeline_id,
            expected_revision=args.expected_revision,
            asset_id=args.asset_id,
            track_index=args.track_index,
            start_ms=args.start_ms,
            in_ms=args.in_ms,
            out_ms=args.out_ms,
            transform=transform,
            transition_in=trans,
            volume=args.volume,
            muted=args.muted,
            fade_in_ms=args.fade_in_ms,
            fade_out_ms=args.fade_out_ms,
            is_audio_track=args.audio_track,
        )
        print(json.dumps(tl, indent=2))
        return 0
    if args.command == "timeline-trim-clip":
        tl = worker.timelines.trim_clip(
            project_id=args.project_id,
            timeline_id=args.timeline_id,
            expected_revision=args.expected_revision,
            clip_id=args.clip_id,
            in_ms=args.in_ms,
            out_ms=args.out_ms,
            start_ms=args.start_ms,
        )
        print(json.dumps(tl, indent=2))
        return 0
    if args.command == "timeline-split-clip":
        tl = worker.timelines.split_clip(
            project_id=args.project_id,
            timeline_id=args.timeline_id,
            expected_revision=args.expected_revision,
            clip_id=args.clip_id,
            split_offset_ms=args.split_offset_ms,
        )
        print(json.dumps(tl, indent=2))
        return 0
    if args.command == "timeline-reorder":
        tl = worker.timelines.reorder_clips(
            project_id=args.project_id,
            timeline_id=args.timeline_id,
            expected_revision=args.expected_revision,
            clip_ids=args.clip_ids,
            track_index=args.track_index,
        )
        print(json.dumps(tl, indent=2))
        return 0
    if args.command == "timeline-set-transition":
        tl = worker.timelines.set_transition(
            project_id=args.project_id,
            timeline_id=args.timeline_id,
            expected_revision=args.expected_revision,
            clip_id=args.clip_id,
            kind=args.transition,
            duration_ms=args.transition_ms,
        )
        print(json.dumps(tl, indent=2))
        return 0
    if args.command == "render-timeline":
        job = worker.scheduler.submit_job(
            project_id=args.project_id,
            task_type="timeline_render",
            payload={"timeline_id": args.timeline_id, "mode": args.mode, "timeline_revision": args.revision},
            idempotency_key=args.idempotency_key,
            timeout_seconds=300.0,
        )
        if args.wait:
            _wait_worker(worker, timeout_seconds=300.0)
            job = worker.scheduler.get_job(job["job_id"])
        print(json.dumps(job, indent=2))
        return 0
    if args.command == "job-status":
        print(json.dumps(worker.scheduler.get_job(args.job_id), indent=2))
        return 0
    if args.command == "job-cancel":
        print(json.dumps(worker.cancel_job(args.job_id, project_id=args.project_id), indent=2))
        return 0
    if args.command == "issue-grant":
        grant = worker.permissions.issue_grant(
            client_id=args.client_id,
            project_id=args.project_id,
            scopes=args.scopes,
            ttl_seconds=args.ttl_seconds,
        )
        if not args.no_endpoint_file:
            ep_path = args.endpoint_file or _default_endpoint_file(args.data_root)
            if ep_path.is_file():
                ep = read_endpoint_descriptor(ep_path)
                grant["pipe_name"] = ep["pipe_name"]
                grant["expected_server_pid"] = ep["expected_server_pid"]
                grant["server_auth_key_hex"] = ep["server_auth_key"].hex()
        print(json.dumps(grant, indent=2))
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
        ep_path = args.endpoint_file or _default_endpoint_file(args.data_root)
        worker.startup()
        try:
            pipe_server.start()
            write_endpoint_descriptor(
                ep_path,
                pipe_name=pipe_server.pipe_name,
                pid=os.getpid(),
                server_auth_key=pipe_server.server_auth_key,
            )
            asyncio.run(worker.run_loop())
        except KeyboardInterrupt:
            worker.stop()
        finally:
            remove_endpoint_descriptor(ep_path)
            pipe_server.stop()
            worker.shutdown_sync()
        return 0
    if args.command == "desktop-serve":
        if sys.stdin is None or sys.stdout is None:
            return 1
        try:
            init_line = sys.stdin.readline()
            init_data = json.loads(init_line)
            session_key = bytes.fromhex(init_data["session_key_hex"])
            parent_pid = int(init_data["parent_pid"]) if init_data.get("parent_pid") is not None else None
        except (OSError, KeyError, TypeError, ValueError):
            raise WorkerError(WorkerFailure.UNAUTHORIZED) from None

        pipe_server = DesktopOperatorServer(
            worker,
            args.pipe_name,
            session_auth_key=session_key,
            allowed_client_pid=parent_pid,
        )
        async def _serve_desktop() -> None:
            loop = asyncio.get_running_loop()

            def watch_parent_stdin() -> None:
                try:
                    while sys.stdin.read(1):
                        pass
                except OSError:
                    pass
                try:
                    loop.call_soon_threadsafe(worker.stop)
                except RuntimeError:
                    pass  # The desktop already shut down the worker over IPC.

            threading.Thread(target=watch_parent_stdin, daemon=True).start()
            print(json.dumps({"ready": True, "pipe_name": pipe_server.pipe_name, "pid": os.getpid()}), flush=True)
            await worker.run_loop()

        try:
            worker.startup()
            pipe_server.start()
            asyncio.run(_serve_desktop())
        except WorkerError as exc:
            print(json.dumps({"ready": False, "failure": exc.failure.name}), flush=True)
            return 1
        except KeyboardInterrupt:
            worker.stop()
        finally:
            pipe_server.stop()
            worker.shutdown_sync()
        return 0
    return 1
