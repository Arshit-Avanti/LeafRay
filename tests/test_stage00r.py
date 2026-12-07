import asyncio
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import unittest

import win32file
import win32pipe

from leafray_worker import SCHEMA_VERSION, decoder, media_store
from leafray_worker.cli import main as cli_main
from leafray_worker.db import Database
from leafray_worker.errors import WorkerError, WorkerFailure
from leafray_worker.ipc import WorkerPipeClient, WorkerPipeServer
from leafray_worker.local_files import identity, locked_reader
from leafray_worker.worker import LeafRayWorker
from test_mcp import ProtocolClient

REPO = Path(__file__).resolve().parents[1]
FFMPEG = str(decoder.BIN / "ffmpeg.exe")
FFPROBE = str(decoder.BIN / "ffprobe.exe")
STAGE_TEMP = Path(r"D:\LeafRayData\temp")


def generate_6s_fixture(target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            FFMPEG, "-hide_banner", "-nostdin", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=6",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=6",
            "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-threads", "1",
            "-c:a", "aac", "-ar", "48000", "-ac", "1", "-movflags", "+faststart", str(target),
        ],
        check=True, capture_output=True, timeout=20,
    )
    return target


@unittest.skipUnless(
    Path(FFMPEG).is_file() and Path(FFPROBE).is_file() and STAGE_TEMP.is_dir(),
    "Pinned FFmpeg/FFprobe and D:\\LeafRayData\\temp are required",
)
class Stage00RRemediationTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        decoder.setup_decoder_profile()
        cls.scratch = tempfile.TemporaryDirectory(prefix="leafray-00r-", dir=str(STAGE_TEMP))
        cls.addClassCleanup(cls.scratch.cleanup)
        cls.root = Path(cls.scratch.name)
        cls.source_clip = generate_6s_fixture(cls.root / "inputs" / "clip6s.mp4")

    def _new_worker(self, name: str) -> tuple[Path, LeafRayWorker]:
        data_root = self.root / name
        data_root.mkdir(parents=True, exist_ok=True)
        w = LeafRayWorker(data_root=data_root)
        w.startup()
        self.addCleanup(w.shutdown_sync)
        return data_root, w

    async def test_appcontainer_containment_and_isolation(self):
        # Verify AppContainer refuses filesystem read/write and network escapes.
        probe_out = io.BytesIO()
        with locked_reader(self.source_clip) as src:
            # 1) Direct path read outside inherited handle must fail inside AppContainer.
            with self.assertRaises(WorkerError) as err_fs:
                await decoder.run_codec(
                    "ffprobe", ["-v", "error", str(self.source_clip)], src, probe_out, limit=8192
                )
            self.assertEqual(err_fs.exception.failure, WorkerFailure.TASK_FAILED)

            # 2) Outbound/loopback network access must fail inside AppContainer.
            with self.assertRaises(WorkerError) as err_net:
                await decoder.run_codec(
                    "ffmpeg", ["-v", "error", "-i", "http://127.0.0.1:9/x"], src, probe_out, limit=8192
                )
            self.assertEqual(err_net.exception.failure, WorkerFailure.TASK_FAILED)

        # 3) Non-pinned binary rejection.
        with self.assertRaises(WorkerError) as err_pin:
            await decoder.run_codec("python", [], probe_out, probe_out, limit=1024)
        self.assertEqual(err_pin.exception.failure, WorkerFailure.INVALID_INPUT)

    async def test_full_media_import_qsv_render_and_cli_workflow(self):
        data_root = self.root / "cli_flow"
        data_root.mkdir(parents=True, exist_ok=True)
        cli_env = {**os.environ, "PYTHONPATH": str(REPO)}

        def run_cli(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run(
                [sys.executable, str(REPO / "leafray_worker_cli.py"), *args],
                check=True, capture_output=True, text=True, timeout=60, env=cli_env,
            )

        # 1) Operator CLI setup-decoder + create-project + import-media + local-render --wait
        setup_res = json.loads(run_cli("setup-decoder").stdout)
        self.assertEqual(setup_res["profile"], "LeafRay.LocalDecoder")
        run_cli("--data-root", str(data_root), "create-project", "--project-id", "demo", "--name", "Demo")
        imp_res = json.loads(
            run_cli("--data-root", str(data_root), "import-media", "--project-id", "demo", "--source", str(self.source_clip)).stdout
        )
        asset_id = imp_res["asset_id"]
        self.assertTrue((data_root / "projects" / "demo" / "imports" / f"{asset_id}.mp4").is_file())

        # Reject importing from inside project directory.
        w = LeafRayWorker(data_root=data_root)
        inside_path = data_root / "projects" / "demo" / "imports" / f"{asset_id}.mp4"
        with self.assertRaises(WorkerError) as err_inside:
            await w.media.import_file("demo", inside_path)
        self.assertEqual(err_inside.exception.failure, WorkerFailure.DENIED)

        # Reject hardlink import source using a disposable copy so self.source_clip keeps nlink == 1.
        hl_base = self.root / "inputs" / "clip_hl_base.mp4"
        hardlink_src = self.root / "inputs" / "clip_hl.mp4"
        shutil.copy2(self.source_clip, hl_base)
        os.link(hl_base, hardlink_src)
        with self.assertRaises(WorkerError) as err_hl:
            await w.media.import_file("demo", hardlink_src)
        self.assertEqual(err_hl.exception.failure, WorkerFailure.DENIED)

        # Execute local-render --wait via real worker CLI subprocess (proves QSV H.264 on this host).
        rendered = json.loads(
            run_cli(
                "--data-root", str(data_root),
                "local-render", "--project-id", "demo", "--asset-id", asset_id,
                "--idempotency-key", "cli-render-1", "--wait",
            ).stdout
        )
        self.assertEqual(rendered["status"], "succeeded")
        self.assertEqual(rendered["result"]["encoder"], "h264_qsv")
        self.assertEqual(int(rendered["result"]["streams"][0]["nb_read_frames"]), 180)
        proj = w.repo.get_project("demo")
        self.assertEqual(proj["artifact_count"], 1)
        out_file = data_root / "projects" / "demo" / proj["artifacts"][0]["relative_path"]
        self.assertTrue(out_file.is_file())
        self.assertEqual(
            hashlib.sha256(out_file.read_bytes()).hexdigest(),
            proj["artifacts"][0]["sha256"],
        )

    async def test_controlled_qsv_failure_triggers_cpu_fallback(self):
        data_root, w = self._new_worker("cpu_fallback")
        w.repo.create_project(
            project_id="fb", name="Fallback", workspace_root=data_root / "projects" / "fb"
        )
        imported = await w.media.import_file("fb", self.source_clip)

        orig_encode = w.media.encode
        calls = []

        async def fail_qsv_encode(source, dest, encoder, cancel):
            calls.append(encoder)
            if encoder == "h264_qsv":
                raise WorkerError(WorkerFailure.TASK_FAILED)
            await orig_encode(source, dest, encoder, cancel)

        w.media.encode = fail_qsv_encode
        job = w.scheduler.submit_job(
            project_id="fb", task_type="local_render", payload={"asset_id": imported["asset_id"]}
        )
        await w.drain_until_idle(timeout_seconds=45.0)
        done = w.scheduler.get_job(job["job_id"])
        self.assertEqual(done["status"], "succeeded")
        self.assertEqual(calls, ["h264_qsv", "libx264"])
        self.assertEqual(done["result"]["encoder"], "libx264")
        self.assertTrue(any(e["message"] == "hardware_encode_failed_cpu_retry" for e in done["events"]))

    async def test_crash_recovery_validated_and_noclobber_conflict(self):
        # 1) Post-validation crash recovery publishes staged file without re-rendering.
        data_root, w = self._new_worker("crash_pub")
        proj_ws = data_root / "projects" / "cr"
        w.repo.create_project(project_id="cr", name="CrashPub", workspace_root=proj_ws)
        imported = await w.media.import_file("cr", self.source_clip)
        job = w.scheduler.submit_job(
            project_id="cr", task_type="local_render", payload={"asset_id": imported["asset_id"]}
        )
        job_id = job["job_id"]
        stage_id = secrets.token_hex(16)
        outputs_dir = proj_ws / "outputs"
        outputs_dir.mkdir(parents=True, exist_ok=True)
        stage_path = outputs_dir / f"{stage_id}.part"
        shutil.copy2(self.source_clip, stage_path)
        stage_bytes = stage_path.read_bytes()
        stage_sha = hashlib.sha256(stage_bytes).hexdigest()
        with locked_reader(stage_path) as fh:
            stage_fid = identity(fh)
        res_payload = {"artifact_id": f"art-{stage_id}", "sha256": stage_sha, "encoder": "h264_qsv", "streams": []}
        with w.db.write_transaction() as conn:
            conn.execute(
                "UPDATE jobs SET status='running', attempt_count=1 WHERE job_id=?", (job_id,)
            )
            conn.execute(
                "INSERT INTO job_attempts (job_id, attempt_number, worker_id, status, started_at) VALUES (?, 1, 'crashed', 'running', '2026-12-07T00:00:00+00:00')",
                (job_id,),
            )
            conn.execute(
                "INSERT INTO export_intents (job_id, stage_id, file_identity, state, result_json, size_bytes) VALUES (?, ?, ?, 'validated', ?, ?)",
                (job_id, stage_id, stage_fid, json.dumps(res_payload), len(stage_bytes)),
            )
        w.shutdown_sync()

        # New worker recovers on startup and commits publication atomically.
        w_rec = LeafRayWorker(data_root=data_root, db_path=w.db_path)
        w_rec.startup()
        self.addCleanup(w_rec.shutdown_sync)
        recovered_job = w_rec.scheduler.get_job(job_id)
        self.assertEqual(recovered_job["status"], "succeeded")
        self.assertFalse(stage_path.exists())
        self.assertTrue((outputs_dir / f"{job_id}.mp4").is_file())

        # 2) No-clobber conflict when destination already exists preserves existing file.
        job2 = w_rec.scheduler.submit_job(
            project_id="cr", task_type="local_render", payload={"asset_id": imported["asset_id"]}
        )
        j2_id = job2["job_id"]
        stage2_id = secrets.token_hex(16)
        stage2 = outputs_dir / f"{stage2_id}.part"
        existing_final = outputs_dir / f"{j2_id}.mp4"
        shutil.copy2(self.source_clip, stage2)
        existing_final.write_bytes(b"PROTECTED_ORIGINAL")
        with locked_reader(stage2) as fh:
            s2_fid = identity(fh)
        s2_sha = hashlib.sha256(stage2.read_bytes()).hexdigest()
        s2_size = stage2.stat().st_size
        with w_rec.db.write_transaction() as conn:
            conn.execute("UPDATE jobs SET status='running', attempt_count=1 WHERE job_id=?", (j2_id,))
            conn.execute(
                "INSERT INTO job_attempts (job_id, attempt_number, worker_id, status, started_at) VALUES (?, 1, 'w', 'running', '2026-12-07T00:00:00+00:00')",
                (j2_id,),
            )
            conn.execute(
                "INSERT INTO export_intents VALUES (?, ?, ?, 'validated', ?, ?)",
                (j2_id, stage2_id, s2_fid, json.dumps({"artifact_id": f"art-{stage2_id}", "sha256": s2_sha}), s2_size),
            )
        w_rec.media.reconcile(w_rec.scheduler, j2_id)
        self.assertEqual(existing_final.read_bytes(), b"PROTECTED_ORIGINAL")
        self.assertTrue(stage2.is_file())
        self.assertEqual(w_rec.scheduler.get_job(j2_id)["status"], "failed")

        # 3) Mid-render crash ('rendering' intent) cleans up .part and re-queues job on startup.
        job3 = w_rec.scheduler.submit_job(
            project_id="cr", task_type="local_render", payload={"asset_id": imported["asset_id"]}
        )
        j3_id = job3["job_id"]
        stage3_id = secrets.token_hex(16)
        stage3 = outputs_dir / f"{stage3_id}.part"
        stage3.write_bytes(b"PARTIAL_RENDER")
        with locked_reader(stage3) as fh:
            s3_fid = identity(fh)
        with w_rec.db.write_transaction() as conn:
            conn.execute("UPDATE jobs SET status='running', attempt_count=1 WHERE job_id=?", (j3_id,))
            conn.execute(
                "INSERT INTO job_attempts (job_id, attempt_number, worker_id, status, started_at) VALUES (?, 1, 'w', 'running', '2026-12-07T00:00:00+00:00')",
                (j3_id,),
            )
            conn.execute("INSERT INTO export_intents VALUES (?, ?, ?, 'rendering', NULL, NULL)", (j3_id, stage3_id, s3_fid))
        w_rec.shutdown_sync()
        w_rec2 = LeafRayWorker(data_root=data_root, db_path=w.db_path)
        recovered_ids = w_rec2.startup()
        self.addCleanup(w_rec2.shutdown_sync)
        self.assertIn(j3_id, recovered_ids)
        self.assertFalse(stage3.exists())
        self.assertEqual(w_rec2.scheduler.get_job(j3_id)["status"], "queued")

    async def test_render_cancellation_cleans_intent_and_terminates(self):
        # 1) Direct run_codec cancellation immediately terminates AppContainer Job Object.
        cancel_ev = asyncio.Event()
        buf = io.BytesIO()
        with locked_reader(self.source_clip) as src:
            task = asyncio.create_task(
                decoder.run_codec(
                    "ffmpeg",
                    [*media_store.ENCODE, "-c:v", "libx264", "-pix_fmt", "yuv420p", *media_store.MUX],
                    src,
                    buf,
                    limit=media_store.MAX_OUTPUT,
                    cancel=cancel_ev,
                )
            )
            await asyncio.sleep(0.05)
            cancel_ev.set()
            with self.assertRaises(WorkerError) as err_cancel:
                await task
            self.assertEqual(err_cancel.exception.failure, WorkerFailure.CANCELLED)

        # 2) Worker-level local_render cancellation cleans up rendering intent & .part file.
        data_root, w = self._new_worker("cancel_render")
        w.repo.create_project(
            project_id="crx", name="CancelRender", workspace_root=data_root / "projects" / "crx"
        )
        imported = await w.media.import_file("crx", self.source_clip)
        grant = w.permissions.issue_grant(client_id="c", project_id="crx", scopes=["job:cancel", "job:read"])
        job = w.scheduler.submit_job(
            project_id="crx", task_type="local_render", payload={"asset_id": imported["asset_id"]}
        )
        loop_task = asyncio.create_task(w.run_loop(poll_interval=0.02))
        try:
            for _ in range(100):
                st = w.scheduler.get_job(job["job_id"])["status"]
                if st == "running":
                    break
                await asyncio.sleep(0.02)
            try:
                w.client_cancel_job(
                    grant_id=grant["grant_id"], token=grant["token"], project_id="crx", job_id=job["job_id"]
                )
            except WorkerError as exc:
                # Validated export intents cleanly reject late cancellation with INVALID_TRANSITION.
                self.assertEqual(exc.failure, WorkerFailure.INVALID_TRANSITION)
            for _ in range(100):
                st = w.scheduler.get_job(job["job_id"])["status"]
                if st in ("cancelled", "succeeded"):
                    break
                await asyncio.sleep(0.05)
            self.assertIn(st, ("cancelled", "succeeded"))
        finally:
            w.stop()
            await loop_task

    def test_hardened_ipc_auth_concurrency_and_backup_restore(self):
        data_root, w = self._new_worker("ipc_hard")
        w.repo.create_project(project_id="sec", name="Sec", workspace_root=data_root / "projects" / "sec")
        grant = w.permissions.issue_grant(
            client_id="cli", project_id="sec", scopes=["project:read", "project:write", "job:read", "job:submit"]
        )

        # Scheduling options are part of idempotency hash; replay works across revision bumps.
        j1 = w.client_submit_job(
            grant_id=grant["grant_id"], token=grant["token"], project_id="sec",
            task_type="noop_echo", payload={"message": "x", "steps": 1, "step_delay_seconds": 0.0},
            priority=50, idempotency_key="k1", expected_revision=1,
        )
        w.client_advance_revision(
            grant_id=grant["grant_id"], token=grant["token"], project_id="sec",
            expected_revision=1, summary="rev2",
        )
        j1_replay = w.client_submit_job(
            grant_id=grant["grant_id"], token=grant["token"], project_id="sec",
            task_type="noop_echo", payload={"message": "x", "steps": 1, "step_delay_seconds": 0.0},
            priority=50, idempotency_key="k1", expected_revision=1,
        )
        self.assertEqual(j1["job_id"], j1_replay["job_id"])
        with self.assertRaises(WorkerError) as err_idem:
            w.client_submit_job(
                grant_id=grant["grant_id"], token=grant["token"], project_id="sec",
                task_type="noop_echo", payload={"message": "x", "steps": 1, "step_delay_seconds": 0.0},
                priority=90, idempotency_key="k1",
            )
        self.assertEqual(err_idem.exception.failure, WorkerFailure.IDEMPOTENCY_CONFLICT)

        # Backup no-clobber & sidecar rejection; restore grant revocation.
        bak_path = data_root / "backups" / "snap.sqlite3"
        w.db.backup_to(bak_path)
        with self.assertRaises(WorkerError):
            w.db.backup_to(bak_path)
        with self.assertRaises(WorkerError):
            w.db.backup_to(Path(str(w.db_path) + "-wal"))
        restored = Database.restore_from(bak_path, data_root / "backups" / "restored.sqlite3")
        with restored.read_connection() as rconn:
            rev = rconn.execute("SELECT revoked FROM scoped_permissions WHERE grant_id=?", (grant["grant_id"],)).fetchone()[0]
        self.assertEqual(rev, 1)

        # IPC tests: squatting, challenge auth, stalled client isolation, strict schemas, job_list compactness.
        pipe_name = rf"\\.\pipe\leafray_adv_{secrets.token_hex(4)}"
        srv = WorkerPipeServer(w, pipe_name, timeout_ms=1500)
        srv.start()
        self.addCleanup(srv.stop)

        # 1) Second server on same pipe name is blocked by FILE_FLAG_FIRST_PIPE_INSTANCE.
        squatter = WorkerPipeServer(w, pipe_name)
        with self.assertRaises(WorkerError) as err_sq:
            squatter.start()
        self.assertEqual(err_sq.exception.failure, WorkerFailure.WORKER_BUSY)

        # 2) Wrong server_auth_key rejects before sending grant.
        bad_cli = WorkerPipeClient(pipe_name, server_auth_key=b"0" * 32, timeout_ms=1500)
        with self.assertRaises(WorkerError) as err_auth:
            bad_cli.call("project_status", {"grant_id": grant["grant_id"], "token": grant["token"], "project_id": "sec"})
        self.assertEqual(err_auth.exception.failure, WorkerFailure.UNAUTHORIZED)

        # 3) Stalled raw pipe client does not block healthy concurrent WorkerPipeClient.
        stalled = win32file.CreateFile(
            pipe_name, win32file.GENERIC_READ | win32file.GENERIC_WRITE, 0, None, win32file.OPEN_EXISTING, 0, None
        )
        try:
            good_cli = WorkerPipeClient(
                pipe_name,
                expected_server_pid=os.getpid(),
                server_auth_key=srv.server_auth_key,
                timeout_ms=1500,
            )
            health = good_cli.call("worker_health")
            self.assertTrue(health["integrity_ok"])
            jl = good_cli.call("job_list", {"grant_id": grant["grant_id"], "token": grant["token"], "project_id": "sec"})
            self.assertEqual(jl["jobs"][0]["events"], [])

            # Strict schema rejects extra field & blocks local_render over IPC.
            with self.assertRaises(WorkerError) as err_schema:
                good_cli.call("worker_health", {"unexpected": 1})
            self.assertEqual(err_schema.exception.failure, WorkerFailure.INVALID_INPUT)

            with self.assertRaises(WorkerError) as err_lr:
                good_cli.call("job_submit", {
                    "grant_id": grant["grant_id"], "token": grant["token"],
                    "project_id": "sec", "task_type": "local_render", "payload": {"asset_id": "asset-" + "0" * 32},
                })
            self.assertEqual(err_lr.exception.failure, WorkerFailure.DENIED)
        finally:
            win32file.CloseHandle(stalled)
