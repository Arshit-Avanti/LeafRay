import asyncio
import contextlib
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import tempfile
import unittest

from leafray_worker import SCHEMA_VERSION
from leafray_worker.db import Database
from leafray_worker.errors import WorkerError, WorkerFailure
from leafray_worker.ipc import WorkerPipeClient, WorkerPipeServer
from leafray_worker.orchestration import OrchestrationRouter, PlanRequest
from leafray_worker.resources import ResourcePolicy
from leafray_worker.scheduler import validate_transition
from leafray_worker.worker import LeafRayWorker
from test_mcp import ProtocolClient, generate_fixture

REPO = Path(__file__).resolve().parents[1]
FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


class WorkerCoreTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory(prefix="leafray-worker-")
        self.addCleanup(self.scratch.cleanup)
        self.data_root = Path(self.scratch.name) / "data"
        self.workspace = Path(self.scratch.name) / "proj_alpha"
        self.worker = LeafRayWorker(data_root=self.data_root)
        self.worker.startup()
        self.addCleanup(self.worker.shutdown_sync)
        self.worker.repo.create_project(
            project_id="alpha",
            name="Alpha Test Project",
            workspace_root=self.workspace,
        )
        self.grant = self.worker.permissions.issue_grant(
            client_id="test-client",
            project_id="alpha",
            scopes=["project:read", "project:write", "job:read", "job:submit", "job:cancel"],
        )

    def test_database_migrations_and_backup_restore(self):
        self.assertEqual(self.worker.db.current_version(), SCHEMA_VERSION)
        self.assertTrue(self.worker.db.integrity_check())
        backup_file = self.data_root / "backups" / "test.sqlite3"
        self.worker.db.backup_to(backup_file)
        restored_path = self.data_root / "backups" / "restored.sqlite3"
        restored_db = Database.restore_from(backup_file, restored_path)
        self.assertTrue(restored_db.integrity_check())
        self.assertEqual(restored_db.current_version(), SCHEMA_VERSION)
        with restored_db.read_connection() as conn:
            self.assertEqual(conn.execute(
                "SELECT revoked FROM scoped_permissions WHERE grant_id = ?",
                (self.grant["grant_id"],),
            ).fetchone()["revoked"], 1)
        with self.assertRaises(WorkerError) as err:
            Database.restore_from(backup_file, self.worker.db_path)
        self.assertEqual(err.exception.failure, WorkerFailure.DENIED)

    async def test_concurrent_database_initialization(self):
        path = self.data_root / "parallel-init.sqlite3"
        databases = await asyncio.gather(*(asyncio.to_thread(Database, path) for _ in range(4)))
        self.assertTrue(all(db.current_version() == SCHEMA_VERSION for db in databases))

    def test_lifecycle_transitions_and_payload_validation(self):
        with self.assertRaises(WorkerError) as ctx:
            validate_transition("succeeded", "queued")
        self.assertEqual(ctx.exception.failure, WorkerFailure.INVALID_TRANSITION)

        for bad_task in ("python_exec", "sql_query", "shell", "powershell"):
            with self.assertRaises(WorkerError) as err:
                self.worker.client_submit_job(
                    grant_id=self.grant["grant_id"],
                    token=self.grant["token"],
                    project_id="alpha",
                    task_type=bad_task,
                    payload={"code": "print(1)"},
                )
            self.assertEqual(err.exception.failure, WorkerFailure.INVALID_INPUT)

        with self.assertRaises(WorkerError) as err:
            self.worker.client_submit_job(
                grant_id=self.grant["grant_id"],
                token=self.grant["token"],
                project_id="alpha",
                task_type="noop_echo",
                payload={"message": "ok", "extra_shell": "rm -rf /"},
            )
        self.assertEqual(err.exception.failure, WorkerFailure.INVALID_INPUT)

    async def test_successful_execution_and_progress(self):
        job = self.worker.client_submit_job(
            grant_id=self.grant["grant_id"],
            token=self.grant["token"],
            project_id="alpha",
            task_type="noop_echo",
            payload={"message": "hello-00d", "steps": 3, "step_delay_seconds": 0.01},
        )
        await self.worker.drain_until_idle()
        done = self.worker.client_job_status(
            grant_id=self.grant["grant_id"],
            token=self.grant["token"],
            project_id="alpha",
            job_id=job["job_id"],
        )
        self.assertEqual(done["status"], "succeeded")
        self.assertEqual(done["progress"], 1.0)
        self.assertEqual(done["result"], {"echo": "hello-00d", "steps_completed": 3})

    @unittest.skipUnless(FFMPEG and FFPROBE, "FFmpeg and FFprobe required for preview artifact test")
    async def test_synthetic_preview_artifact(self):
        generate_fixture(self.workspace)
        job = self.worker.client_submit_job(
            grant_id=self.grant["grant_id"],
            token=self.grant["token"],
            project_id="alpha",
            task_type="synthetic_preview",
            payload={
                "relative_media_path": "media/synthetic.mp4",
                "output_relative_path": "renders/preview.mp4",
            },
        )
        await self.worker.drain_until_idle()
        done = self.worker.client_job_status(
            grant_id=self.grant["grant_id"],
            token=self.grant["token"],
            project_id="alpha",
            job_id=job["job_id"],
        )
        self.assertEqual(done["status"], "succeeded")
        proj = self.worker.client_project_status(
            grant_id=self.grant["grant_id"],
            token=self.grant["token"],
            project_id="alpha",
        )
        self.assertEqual(proj["artifact_count"], 1)
        self.assertTrue((self.workspace / "renders" / "preview.mp4").is_file())

        # A second legitimate preview request must preserve the existing export.
        dest = self.workspace / "renders" / "preview.mp4"
        first_preview = dest.read_bytes()
        second = self.worker.scheduler.submit_job(
            project_id="alpha",
            task_type="synthetic_preview",
            payload={
                "relative_media_path": "media/synthetic.mp4",
                "output_relative_path": "renders/preview.mp4",
            },
        )
        await self.worker.drain_until_idle()
        self.assertEqual(self.worker.scheduler.get_job(second["job_id"])["error_code"], "DENIED")
        self.assertEqual(dest.read_bytes(), first_preview)

    async def test_idempotency_and_concurrent_submission(self):
        def submit_one():
            return self.worker.client_submit_job(
                grant_id=self.grant["grant_id"],
                token=self.grant["token"],
                project_id="alpha",
                task_type="noop_echo",
                payload={"message": "idem-msg", "steps": 1, "step_delay_seconds": 0.0},
                idempotency_key="idem-key-1",
            )

        results = await asyncio.gather(*(asyncio.to_thread(submit_one) for _ in range(5)))
        job_ids = {r["job_id"] for r in results}
        self.assertEqual(len(job_ids), 1)

        with self.assertRaises(WorkerError) as err:
            self.worker.client_submit_job(
                grant_id=self.grant["grant_id"],
                token=self.grant["token"],
                project_id="alpha",
                task_type="noop_echo",
                payload={"message": "different-msg", "steps": 1, "step_delay_seconds": 0.0},
                idempotency_key="idem-key-1",
            )
        self.assertEqual(err.exception.failure, WorkerFailure.IDEMPOTENCY_CONFLICT)

    async def test_retry_exhaustion_and_dependency_blocking(self):
        parent = self.worker.client_submit_job(
            grant_id=self.grant["grant_id"],
            token=self.grant["token"],
            project_id="alpha",
            task_type="failing_task",
            payload={"reason": "boom"},
            max_attempts=2,
            retry_delay_seconds=0.01,
        )
        child = self.worker.client_submit_job(
            grant_id=self.grant["grant_id"],
            token=self.grant["token"],
            project_id="alpha",
            task_type="noop_echo",
            payload={"message": "after-parent", "steps": 1, "step_delay_seconds": 0.0},
            depends_on=[parent["job_id"]],
        )
        await self.worker.drain_until_idle()
        p_done = self.worker.scheduler.get_job(parent["job_id"])
        c_done = self.worker.scheduler.get_job(child["job_id"])
        self.assertEqual(p_done["status"], "failed")
        self.assertEqual(p_done["attempt_count"], 2)
        self.assertEqual(c_done["status"], "blocked")
        self.assertEqual(c_done["error_code"], WorkerFailure.DEPENDENCY_FAILED.name)

    async def test_cancellation_and_timeout(self):
        queued = self.worker.client_submit_job(
            grant_id=self.grant["grant_id"],
            token=self.grant["token"],
            project_id="alpha",
            task_type="noop_echo",
            payload={"message": "cancel-me", "steps": 5, "step_delay_seconds": 0.1},
        )
        cancelled = self.worker.client_cancel_job(
            grant_id=self.grant["grant_id"],
            token=self.grant["token"],
            project_id="alpha",
            job_id=queued["job_id"],
        )
        self.assertEqual(cancelled["status"], "cancelled")

        timed_out = self.worker.client_submit_job(
            grant_id=self.grant["grant_id"],
            token=self.grant["token"],
            project_id="alpha",
            task_type="noop_echo",
            payload={"message": "slow", "steps": 10, "step_delay_seconds": 0.2},
            timeout_seconds=0.05,
            max_attempts=1,
        )
        await self.worker.drain_until_idle()
        t_done = self.worker.scheduler.get_job(timed_out["job_id"])
        self.assertEqual(t_done["status"], "failed")
        self.assertEqual(t_done["error_code"], WorkerFailure.TASK_TIMEOUT.name)

    async def test_resource_based_blocking(self):
        self.worker.shutdown_sync()
        tight_worker = LeafRayWorker(
            data_root=self.data_root,
            db_path=self.worker.db_path,
            policy=ResourcePolicy(min_available_ram_bytes=1024 * 1024 * 1024 * 1024),  # 1 TiB
        )
        tight_worker.startup()
        self.addCleanup(tight_worker.shutdown_sync)
        job = tight_worker.client_submit_job(
            grant_id=self.grant["grant_id"],
            token=self.grant["token"],
            project_id="alpha",
            task_type="noop_echo",
            payload={"message": "ram-blocked", "steps": 1, "step_delay_seconds": 0.0},
        )
        await tight_worker.step()
        blocked = tight_worker.scheduler.get_job(job["job_id"])
        self.assertEqual(blocked["status"], "blocked")
        self.assertEqual(blocked["error_code"], WorkerFailure.RESOURCE_BLOCKED.name)
        self.assertEqual(blocked["attempt_count"], 0)

    async def test_saturated_slots_do_not_consume_attempts(self):
        jobs = [self.worker.scheduler.submit_job(
            project_id="alpha", task_type="noop_echo",
            payload={"message": "slot", "steps": 1, "step_delay_seconds": 0.15},
            max_attempts=1,
        ) for _ in range(3)]
        for _ in range(3):
            await self.worker.step()
        self.assertEqual(self.worker.scheduler.get_job(jobs[-1]["job_id"])["status"], "blocked")
        await self.worker.drain_until_idle()
        for job in jobs:
            done = self.worker.scheduler.get_job(job["job_id"])
            self.assertEqual((done["status"], done["attempt_count"]), ("succeeded", 1))

    async def test_running_job_cancellation_from_client_thread(self):
        job = self.worker.scheduler.submit_job(
            project_id="alpha", task_type="noop_echo",
            payload={"message": "cancel", "steps": 10, "step_delay_seconds": 0.08},
        )
        await self.worker.step()
        await asyncio.sleep(0.12)
        await asyncio.to_thread(
            self.worker.client_cancel_job, grant_id=self.grant["grant_id"],
            token=self.grant["token"], project_id="alpha", job_id=job["job_id"],
        )
        await self.worker.drain_until_idle()
        self.assertEqual(self.worker.scheduler.get_job(job["job_id"])["status"], "cancelled")

    async def test_worker_restart_recovery(self):
        job = self.worker.client_submit_job(
            grant_id=self.grant["grant_id"],
            token=self.grant["token"],
            project_id="alpha",
            task_type="noop_echo",
            payload={"message": "recover-me", "steps": 2, "step_delay_seconds": 0.01},
            max_attempts=3,
        )
        # Simulate crash mid-run by setting job status to 'running' directly in DB.
        with self.worker.db.write_transaction() as conn:
            conn.execute(
                "UPDATE jobs SET status = 'running', attempt_count = 1, worker_id = 'dead-worker' WHERE job_id = ?",
                (job["job_id"],),
            )
            conn.execute(
                "INSERT INTO job_attempts (job_id, attempt_number, worker_id, status, started_at) VALUES (?, 1, 'dead-worker', 'running', '2026-12-07T00:00:00+00:00')",
                (job["job_id"],),
            )

        restarted = LeafRayWorker(data_root=self.data_root, db_path=self.worker.db_path)
        with self.assertRaises(WorkerError) as err:
            restarted.startup()
        self.assertEqual(err.exception.failure, WorkerFailure.WORKER_BUSY)
        self.assertEqual(self.worker.scheduler.get_job(job["job_id"])["status"], "running")
        self.worker.shutdown_sync()
        recovered = restarted.startup()
        self.addCleanup(restarted.shutdown_sync)
        self.assertIn(job["job_id"], recovered)
        await restarted.drain_until_idle()
        done = restarted.scheduler.get_job(job["job_id"])
        self.assertEqual(done["status"], "succeeded")
        self.assertEqual(done["attempt_count"], 2)

    def test_revisions_permissions_revocation_and_secret_hygiene(self):
        proj = self.worker.client_advance_revision(
            grant_id=self.grant["grant_id"],
            token=self.grant["token"],
            project_id="alpha",
            expected_revision=1,
            summary="Advance to rev 2",
        )
        self.assertEqual(proj["revision"], 2)

        with self.assertRaises(WorkerError) as err:
            self.worker.client_advance_revision(
                grant_id=self.grant["grant_id"],
                token=self.grant["token"],
                project_id="alpha",
                expected_revision=1,
                summary="Stale write",
            )
        self.assertEqual(err.exception.failure, WorkerFailure.REVISION_CONFLICT)

        # Raw grant token must NEVER be stored in SQLite.
        with contextlib.closing(sqlite3.connect(self.worker.db_path)) as conn:
            raw_db_text = conn.execute(
                "SELECT token_hash FROM scoped_permissions WHERE grant_id = ?", (self.grant["grant_id"],)
            ).fetchone()[0]
        self.assertNotEqual(raw_db_text, self.grant["token"])

        # Cross-project access denied.
        with self.assertRaises(WorkerError) as err:
            self.worker.client_project_status(
                grant_id=self.grant["grant_id"],
                token=self.grant["token"],
                project_id="other-project",
            )
        self.assertEqual(err.exception.failure, WorkerFailure.DENIED)

        # Revocation takes effect immediately.
        self.worker.permissions.revoke_grant(self.grant["grant_id"])
        with self.assertRaises(WorkerError) as err:
            self.worker.client_project_status(
                grant_id=self.grant["grant_id"],
                token=self.grant["token"],
                project_id="alpha",
            )
        self.assertEqual(err.exception.failure, WorkerFailure.UNAUTHORIZED)

    def test_orchestration_offline_and_fail_closed(self):
        router = OrchestrationRouter()
        req = PlanRequest(project_id="alpha", prompt="Create a clean 10s highlight", allow_cloud=False)
        proposal = router.generate_plan(req, preferred_provider="antigravity-hydrogen")
        self.assertEqual(proposal.provider_id, "deterministic-local-v1")
        self.assertFalse(proposal.is_test_adapter)

        with self.assertRaises(WorkerError) as err:
            router.generate_plan(req, preferred_provider="codex-dev")
        self.assertEqual(err.exception.failure, WorkerFailure.DENIED)


@unittest.skipUnless(FFMPEG and FFPROBE, "FFmpeg and FFprobe required for MCP integration tests")
class DualMCPClientSharedStateTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory(prefix="leafray-dual-mcp-")
        cls.addClassCleanup(cls.scratch.cleanup)
        cls.root = Path(cls.scratch.name)
        cls.fixture_root = cls.root / "fixture"
        cls.fixture_root.mkdir()
        cls.fixture = generate_fixture(cls.fixture_root)
        cls.digest = hashlib.sha256(cls.fixture.read_bytes()).hexdigest()

    async def test_two_independent_mcp_clients_share_worker_state(self):
        data_root = self.root / "data"
        proj_ws = self.root / "proj_shared"
        worker = LeafRayWorker(data_root=data_root)
        worker.startup()
        worker.repo.create_project(project_id="shared", name="Shared Project", workspace_root=proj_ws)
        grant = worker.permissions.issue_grant(
            client_id="mcp-client",
            project_id="shared",
            scopes=["project:read", "project:write", "job:read", "job:submit", "job:cancel"],
        )
        grant_file = self.root / "grant.json"
        grant_file.write_text(json.dumps({"grant_id": grant["grant_id"], "token": grant["token"]}), encoding="utf-8")

        pipe_name = rf"\\.\pipe\leafray_test_{secrets.token_hex(4)}"
        pipe_server = WorkerPipeServer(worker, pipe_name)
        pipe_server.start()
        loop_task = asyncio.create_task(worker.run_loop(poll_interval=0.05))
        self.addCleanup(pipe_server.stop)
        self.addCleanup(worker.stop)

        async def launch_mcp(enable_writes: bool) -> ProtocolClient:
            args = [
                "-E", "-s", "-B", str(REPO / "leafray_mcp_server.py"),
                "--project-root", str(self.fixture_root),
                "--fixture-sha256", self.digest,
                "--ffprobe", FFPROBE,
                "--worker-pipe", pipe_name,
                "--worker-grant-file", str(grant_file),
            ]
            if enable_writes:
                args.append("--enable-worker-write-tools")
            proc = await asyncio.create_subprocess_exec(
                os.sys.executable, *args,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            client = ProtocolClient(proc)
            self.addAsyncCleanup(client.close)
            await client.request(
                "initialize",
                {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "c", "version": "1"}},
            )
            await client.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            return client

        client_a = await launch_mcp(enable_writes=True)
        client_b = await launch_mcp(enable_writes=False)

        tools_b = {t["name"] for t in (await client_b.request("tools/list"))["tools"]}
        self.assertIn("leafray_worker_project_status", tools_b)
        self.assertNotIn("leafray_job_submit", tools_b)

        tools_a = {t["name"]: t for t in (await client_a.request("tools/list"))["tools"]}
        self.assertEqual(tools_a["leafray_job_submit"]["inputSchema"]["properties"]["task_type"]["const"],
                         "noop_echo")

        sub = (await client_a.call("leafray_job_submit", {
            "project_id": "shared",
            "task_type": "noop_echo",
            "payload": {"message": "dual-client", "steps": 2, "step_delay_seconds": 0.01},
            "idempotency_key": "dual-1",
        }))["structuredContent"]
        job_id = sub["job_id"]

        # Poll from independent read-only client B until succeeded.
        for _ in range(40):
            st = (await client_b.call("leafray_job_status", {"project_id": "shared", "job_id": job_id}))["structuredContent"]
            if st["status"] == "succeeded":
                break
            await asyncio.sleep(0.05)
        self.assertEqual(st["status"], "succeeded")

        # Advance revision directly on worker and confirm both clients see revision 2.
        worker.client_advance_revision(
            grant_id=grant["grant_id"],
            token=grant["token"],
            project_id="shared",
            expected_revision=1,
            summary="Revision 2",
        )
        p_a = (await client_a.call("leafray_worker_project_status", {"project_id": "shared"}))["structuredContent"]
        p_b = (await client_b.call("leafray_worker_project_status", {"project_id": "shared"}))["structuredContent"]
        self.assertEqual(p_a["revision"], 2)
        self.assertEqual(p_b["revision"], 2)

        worker.stop()
        await loop_task
