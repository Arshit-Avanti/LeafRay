"""Bounded operator imports and the six-second local H.264 verification render."""

import asyncio
import io
import json
import os
import secrets
import shutil

import pywintypes

from .db import utc_now_iso
from .decoder import run_codec
from .errors import WorkerError, WorkerFailure, audit_event
from .local_files import (DISK_RESERVE, MAX_MEDIA, check_data_root, fingerprint, identity,
                          locked_directory, locked_reader)
from .publication import discard_owned, owned_file, rename_new

INPUT = ["-protocol_whitelist", "fd", "-f", "mov", "-enable_drefs", "0",
         "-use_absolute_path", "0", "-i", "fd:"]
ENCODE = ["-hide_banner", "-nostdin", "-loglevel", "error", "-xerror", "-threads", "2",
          *INPUT, "-map", "0:v:0", "-map", "0:a:0", "-map_metadata", "-1", "-map_chapters", "-1",
          "-t", "6", "-filter_threads", "2", "-vf", "fps=30,scale=320:180,setsar=1",
          "-g", "60", "-bf", "0", "-b:v", "1M", "-c:a", "aac", "-ar", "48000", "-ac", "1",
          "-b:a", "96k", "-threads:v", "2"]
MUX = ["-movflags", "+frag_keyframe+delay_moov+default_base_moof", "-f", "mp4", "pipe:1"]
MAX_OUTPUT = 16 * 1024 * 1024


async def inspect_media(source, *, output=False, cancel=None):
    fields = ("codec_type,codec_name,width,height,pix_fmt,sample_rate,channels,"
              "duration,start_time,avg_frame_rate,nb_read_frames")
    buf = io.BytesIO()
    args = ["-v", "error", "-threads", "2", "-max_streams", "2"]
    if output:
        args.append("-count_frames")
    await run_codec("ffprobe", [*args, *INPUT, "-show_entries", "stream=" + fields,
                                "-of", "json"], source, buf, limit=8192, cancel=cancel, timeout=20)
    try:
        streams = json.loads(buf.getvalue())["streams"]
        video, audio = sorted(streams, key=lambda s: s["codec_type"], reverse=True)
        if not (video["codec_name"] == "h264" and audio["codec_name"] == "aac"
                and 0 < video["width"] <= 1920 and 0 < video["height"] <= 1080
                and all(0 < float(s["duration"]) <= 300 for s in (video, audio))):
            raise ValueError
        if output and not (
            video["width"] == 320 and video["height"] == 180 and video["pix_fmt"] == "yuv420p"
            and video["avg_frame_rate"] == "30/1" and int(video["nb_read_frames"]) == 180
            and int(audio["nb_read_frames"]) > 0 and audio["sample_rate"] == "48000"
            and audio["channels"] == 1
            and abs(float(video["duration"]) - 6.0) <= 1 / 30
            # AAC 1024-sample frame quantization + priming at 48 kHz adds ~37.3 ms over 6.0 s.
            and abs(float(audio["duration"]) - 6.0) <= 0.05
            and abs(float(audio["duration"]) - float(video["duration"])) <= 0.05
            and abs(float(video["start_time"]) - float(audio["start_time"])) <= 1 / 30):
            raise ValueError
        return [video, audio]
    except (KeyError, ValueError, TypeError):
        raise WorkerError(WorkerFailure.INVALID_INPUT) from None


class MediaStore:
    def __init__(self, repo, data_root):
        self.repo = repo
        self.db = repo.db
        self.root = data_root

    def project(self, project_id):
        check_data_root(self.root)
        path = self.repo.get_workspace_root(project_id)
        if path != self.root / "projects" / project_id:
            raise WorkerError(WorkerFailure.DENIED)
        return path

    @staticmethod
    def reserve(path, size):
        if shutil.disk_usage(path).free < DISK_RESERVE + size:
            raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)

    def _stage_import_copy(self, project, source, stage, size):
        """Copy and verify an already-locked source handle outside SQLite's write lock."""
        src_id = identity(source)
        src_digest = fingerprint(source)
        with locked_directory(project / "imports", create=True), owned_file(stage, new=True) as dest:
            source.seek(0)
            shutil.copyfileobj(source, dest, 1024 * 1024)
            dest.flush()
            os.fsync(dest.fileno())
            digest = fingerprint(dest)
            if dest.seek(0, 2) != size or digest != src_digest:
                raise WorkerError(WorkerFailure.DENIED)
            return src_id, identity(dest), digest

    async def import_file(self, project_id, source_path):
        project = self.project(project_id)
        try:
            with locked_reader(source_path) as source:
                size = os.fstat(source.fileno()).st_size
                if source_path.is_relative_to(project) or not 0 < size <= MAX_MEDIA:
                    raise WorkerError(WorkerFailure.DENIED)
                self.reserve(project, size)
                streams = await inspect_media(source)
                asset = "asset-" + secrets.token_hex(16)
                stage = project / "imports" / (asset + ".part")
                src_id, dest_id, digest = await asyncio.to_thread(
                    self._stage_import_copy, project, source, stage, size
                )
            try:
                with (locked_directory(project / "imports"),
                      owned_file(stage) as dest,
                      self.db.write_transaction() as conn):
                    used = conn.execute(
                        "SELECT COALESCE(SUM(size_bytes),0) FROM media_assets WHERE project_id=?",
                        (project_id,),
                    ).fetchone()[0]
                    if used + size > 1024 ** 3:
                        raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
                    self.reserve(project, size)
                    if identity(dest) != dest_id or fingerprint(dest) != digest:
                        raise WorkerError(WorkerFailure.DENIED)
                    conn.execute(
                        "INSERT INTO media_assets VALUES(?,?,?,?,?,?,?,?)",
                        (asset, project_id, dest_id, digest, size, src_id, json.dumps(streams), utc_now_iso()),
                    )
                    rename_new(dest, project / "imports" / (asset + ".mp4"))
            except BaseException:
                discard_owned(stage, dest_id)
                raise
            return {"asset_id": asset, "sha256": digest, "size_bytes": size}
        except (OSError, pywintypes.error):
            raise WorkerError(WorkerFailure.DENIED) from None

    async def render(self, ctx, asset_id):
        project = self.project(ctx.project_id)
        with self.db.read_connection() as conn:
            asset = conn.execute("SELECT * FROM media_assets WHERE asset_id=? AND project_id=?",
                                 (asset_id, ctx.project_id)).fetchone()
        if not asset:
            raise WorkerError(WorkerFailure.NOT_FOUND)
        self.reserve(project, MAX_OUTPUT)
        with (locked_reader(project / "imports" / (asset_id + ".mp4")) as source,
              locked_directory(project / "outputs", create=True) as folder):
            src_id, src_sha = await asyncio.to_thread(lambda: (identity(source), fingerprint(source)))
            if src_id != asset["file_identity"] or src_sha != asset["sha256"]:
                raise WorkerError(WorkerFailure.DENIED)
            stage_id = secrets.token_hex(16)
            stage = folder / (stage_id + ".part")
            with owned_file(stage, new=True) as dest:
                file_id = identity(dest)
                with self.db.write_transaction() as conn:
                    conn.execute("INSERT INTO export_intents(job_id,stage_id,file_identity,state) "
                                 "VALUES(?,?,?,'rendering')", (ctx.job_id, stage_id, file_id))
                encoder = "h264_qsv"
                try:
                    await self.encode(source, dest, encoder, ctx.cancel_event)
                except WorkerError as exc:
                    if exc.failure != WorkerFailure.TASK_FAILED:
                        raise
                    await ctx.report_progress(0.4, "hardware_encode_failed_cpu_retry")
                    dest.seek(0)
                    dest.truncate()
                    encoder = "libx264"
                    await self.encode(source, dest, encoder, ctx.cancel_event)
                dest.flush()
                os.fsync(dest.fileno())
                streams = await inspect_media(dest, output=True, cancel=ctx.cancel_event)
                out_sha = await asyncio.to_thread(fingerprint, dest)
                result = {"artifact_id": "art-" + stage_id, "sha256": out_sha,
                          "encoder": encoder, "streams": streams}
                with self.db.write_transaction() as conn:
                    status = conn.execute("SELECT status FROM jobs WHERE job_id=?", (ctx.job_id,)).fetchone()[0]
                    if status != "running":
                        raise WorkerError(WorkerFailure.CANCELLED)
                    conn.execute("UPDATE export_intents SET state='validated',result_json=?,size_bytes=? "
                                 "WHERE job_id=?", (json.dumps(result), os.fstat(dest.fileno()).st_size, ctx.job_id))
        return result

    async def encode(self, source, dest, encoder, cancel):
        pixel = "nv12" if encoder == "h264_qsv" else "yuv420p"
        await run_codec("ffmpeg", [*ENCODE, "-c:v", encoder, "-pix_fmt", pixel, *MUX],
                        source, dest, limit=MAX_OUTPUT, cancel=cancel)

    def reconcile(self, scheduler, job_id):
        with self.db.read_connection() as conn:
            row = conn.execute("SELECT e.*,j.project_id,j.attempt_count FROM export_intents e "
                               "JOIN jobs j USING(job_id) WHERE job_id=?", (job_id,)).fetchone()
        if not row or row["state"] in ("published", "conflict"):
            return
        folder = self.project(row["project_id"]) / "outputs"
        stage = folder / (row["stage_id"] + ".part")
        final = folder / (job_id + ".mp4")
        with locked_directory(folder):
            if row["state"] == "rendering":
                if os.path.lexists(stage):
                    discard_owned(stage, row["file_identity"])
                with self.db.write_transaction() as conn:
                    conn.execute("DELETE FROM export_intents WHERE job_id=? AND state='rendering'", (job_id,))
                return
            result = json.loads(row["result_json"])
            # If the worker died after rename, accept only the recorded NTFS identity AND hash.
            candidate = stage if os.path.lexists(stage) else final
            try:
                with owned_file(candidate) as file, self.db.write_transaction() as conn:
                    if (identity(file) != row["file_identity"] or fingerprint(file) != result["sha256"]
                            or os.fstat(file.fileno()).st_size != row["size_bytes"]):
                        raise WorkerError(WorkerFailure.DENIED)
                    conn.execute(
                        "INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?)",
                        (result["artifact_id"], row["project_id"], job_id, "local_h264",
                         "outputs/" + final.name, result["sha256"], row["size_bytes"], utc_now_iso()),
                    )
                    scheduler.commit_success(conn, job_id, row["attempt_count"], result)
                    conn.execute("UPDATE export_intents SET state='published' WHERE job_id=?", (job_id,))
                    if candidate == stage:
                        rename_new(file, final)
                audit_event("job_succeeded")
            except (WorkerError, OSError, pywintypes.error) as exc:
                # Preserve both files for operator inspection on an identity/destination conflict.
                if isinstance(exc, WorkerError) and exc.failure != WorkerFailure.DENIED:
                    raise
                with self.db.write_transaction() as conn:
                    conn.execute("UPDATE export_intents SET state='conflict' WHERE job_id=?", (job_id,))
                    now = utc_now_iso()
                    conn.execute("UPDATE jobs SET status='failed',error_code='DENIED',error_message=?,"
                                 "worker_id=NULL,lease_expires_at=NULL,completed_at=?,updated_at=? WHERE job_id=?",
                                 (WorkerFailure.DENIED.value, now, now, job_id))
                    conn.execute("UPDATE job_attempts SET status='failed',error_code='DENIED',ended_at=? "
                                 "WHERE job_id=? AND attempt_number=?", (now, job_id, row["attempt_count"]))
                    conn.execute("INSERT INTO job_events(job_id,event_type,status,message,created_at) "
                                 "VALUES(?,'failed','failed','Publication conflict',?)", (job_id, now))

    def recover(self, scheduler):
        with self.db.read_connection() as conn:
            jobs = conn.execute("SELECT job_id FROM export_intents WHERE state IN ('rendering','validated')").fetchall()
        for row in jobs:
            self.reconcile(scheduler, row["job_id"])

