import asyncio
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from jsonschema import Draft202012Validator

from leafray_mcp.errors import Failure, ToolFailure
from leafray_mcp.media import bounded_probe, parse_metadata
from leafray_mcp.workspace import FixtureWorkspace

REPO = Path(__file__).resolve().parents[1]
SECRET = "LEAFRAY_TEST_SECRET_00C"
PROJECT = {"project_id": "stage00c"}
MEDIA = {**PROJECT, "media_id": "synthetic-clip"}
TOOLS = {
    "leafray_health", "leafray_echo", "leafray_capabilities", "leafray_environment_summary",
    "leafray_project_status", "leafray_media_probe",
}
FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


def generate_fixture(root: Path) -> Path:
    directory = root / "media"
    directory.mkdir()
    fixture = directory / "synthetic.mp4"
    subprocess.run(
        [FFMPEG, "-hide_banner", "-nostdin", "-loglevel", "error", "-n",
         "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=12:duration=1",
         "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
         "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-threads", "1",
         "-c:a", "aac", "-ac", "1", "-movflags", "+faststart", str(fixture)],
        check=True, capture_output=True, timeout=15,
    )
    return fixture


class ProtocolClient:
    def __init__(self, process):
        self.proc = process
        self.request_id = 0
        self.stderr = ""
        self.closed = False

    async def send(self, message):
        self.proc.stdin.write(json.dumps(message).encode("utf-8") + b"\n")
        await self.proc.stdin.drain()

    async def request(self, method, params=None):
        self.request_id += 1
        await self.send({"jsonrpc": "2.0", "id": self.request_id, "method": method, "params": params or {}})
        while raw := await asyncio.wait_for(self.proc.stdout.readline(), 15):
            reply = json.loads(raw)
            if reply.get("id") == self.request_id:
                if "error" in reply:
                    raise AssertionError(reply["error"])
                return reply["result"]
        raise AssertionError("MCP server closed before replying")

    async def call(self, name, arguments=None):
        return await self.request("tools/call", {"name": name, "arguments": arguments or {}})

    async def close(self):
        if self.closed:
            return
        self.closed = True
        if not self.proc.stdin.is_closing():
            self.proc.stdin.close()
        try:
            await asyncio.wait_for(self.proc.wait(), 10)
        except TimeoutError:
            self.proc.kill()
            await self.proc.wait()
            raise
        self.stderr = (await self.proc.stderr.read()).decode("utf-8")


@unittest.skipUnless(FFMPEG and FFPROBE, "FFmpeg and FFprobe are required for the synthetic fixture")
class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory(prefix="leafray-tests-")
        cls.addClassCleanup(cls.scratch.cleanup)
        cls.root = Path(cls.scratch.name)
        cls.fixture = generate_fixture(cls.root)

    async def asyncSetUp(self):
        digest = hashlib.sha256(self.fixture.read_bytes()).hexdigest()
        self.client = await self.start(self.root, digest)
        self.handshake = await self.client.request(
            "initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                           "clientInfo": {"name": "leafray-tests", "version": "1"}},
        )
        await self.client.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    async def start(self, root, digest):
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-E", "-s", "-B", str(REPO / "leafray_mcp_server.py"),
            "--project-root", str(root), "--fixture-sha256", digest, "--ffprobe", FFPROBE,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, env={**os.environ, "LEAFRAY_PRIVATE_TEST": SECRET},
        )
        client = ProtocolClient(process)
        self.addAsyncCleanup(client.close)
        return client

    async def test_startup_and_health(self):
        self.assertEqual(self.handshake["serverInfo"], {"name": "leafray", "version": "0.1.0"})
        health = (await self.client.call("leafray_health"))["structuredContent"]
        self.assertTrue(health["protocol_ready"])
        self.assertTrue(health["dependencies"]["ffprobe_available"])
        self.assertTrue(health["dependencies"]["python"].startswith("3.12."))

    async def test_discovery_and_schema(self):
        result = (await self.client.request("tools/list"))["tools"]
        self.assertEqual({item["name"] for item in result}, TOOLS)
        for tool in result:
            with self.subTest(tool=tool["name"]):
                for field in ("inputSchema", "outputSchema"):
                    schema = tool[field]
                    Draft202012Validator.check_schema(schema)
                    self.assertFalse(schema["additionalProperties"])
                self.assertTrue(tool["annotations"]["readOnlyHint"])
                self.assertFalse(tool["annotations"]["openWorldHint"])

    async def test_nonce_echo(self):
        result = await self.client.call("leafray_echo", {"nonce": "unit-echo_00C"})
        self.assertFalse(result.get("isError", False))
        self.assertEqual(result["structuredContent"], dict(nonce="unit-echo_00C", status="ok",
                                                           api_version="1", fixture=True))

    async def test_invalid_schema(self):
        for args in ({}, {"nonce": 8}, {"nonce": "x" * 65}, {"nonce": "a/b"}, {"nonce": SECRET, "extra": True}):
            with self.subTest(key_set=list(args)):
                result = await self.client.call("leafray_echo", args)
                self.assertTrue(result["isError"])
                self.assertEqual(result["structuredContent"]["code"], "INVALID_INPUT")
                self.assertNotIn(SECRET, json.dumps(result))

    async def test_unsupported_tool(self):
        result = await self.client.call(SECRET)
        self.assertEqual(result["structuredContent"]["code"], "UNKNOWN_TOOL")
        self.assertNotIn(SECRET, json.dumps(result))

    async def test_capabilities_exclude_planned_from_implemented(self):
        caps = (await self.client.call("leafray_capabilities"))["structuredContent"]
        self.assertIn("media_probe", caps["implemented"])
        self.assertIn("publishing", caps["planned"])
        self.assertNotIn("publishing", caps["implemented"])
        self.assertIn("shell_execution", caps["unavailable"])
        self.assertFalse(set(caps["implemented"]) & set(caps["planned"]))

    async def test_sanitised_environment_and_logs(self):
        result = await self.client.call("leafray_environment_summary")
        self.assertIn("Intel Core Ultra 5 125H", json.dumps(result))
        await self.client.call("leafray_echo", {"nonce": SECRET, "extra": True})
        await self.client.close()
        evidence = json.dumps(result) + self.client.stderr
        for prohibited in (SECRET, str(self.root), str(Path.home()), "LEAFRAY_PRIVATE_TEST"):
            self.assertNotIn(prohibited, evidence)
        self.assertTrue(all(json.loads(line)["component"] == "leafray_mcp"
                            for line in self.client.stderr.splitlines()))

    async def test_approved_and_denied_projects(self):
        result = (await self.client.call("leafray_project_status", PROJECT))["structuredContent"]
        self.assertEqual(result, dict(project_id="stage00c", revision=1, state="read_only_fixture",
                                      media_ids=["synthetic-clip"]))
        denied = await self.client.call("leafray_project_status", {"project_id": "other-project"})
        self.assertEqual(denied["structuredContent"]["code"], "DENIED")

    async def test_synthetic_media_probe(self):
        result = await self.client.call("leafray_media_probe", MEDIA)
        self.assertEqual(result["structuredContent"], dict(duration_seconds=1.0, width=160,
            height=90, frame_rate=12.0, video_codec="h264", audio_codec="aac", audio_channels=1,
            size_bytes=self.fixture.stat().st_size))

    async def test_paths_urls_and_process_args_rejected(self):
        for entries in ({"media_id": "../outside"}, {"media_id": r"C:\Windows\file.mp4"},
                        {"media_id": "https://example.invalid"}, {"media_id": r"\\host\share"},
                        {"media_id": "clip:stream"}, {"args": ["-version"]}, {"path": "synthetic.mp4"}):
            result = await self.client.call("leafray_media_probe", {**MEDIA, **entries})
            self.assertEqual(result["structuredContent"]["code"], "INVALID_INPUT")
        result = await self.client.call("leafray_media_probe", {**MEDIA, "media_id": "other"})
        self.assertEqual(result["structuredContent"]["code"], "DENIED")

    async def test_malformed_record_followed_by_valid_request(self):
        self.client.proc.stdin.write(b'{"invalid":"' + SECRET.encode() + b'"\n')
        await self.client.proc.stdin.drain()
        result = await self.client.call("leafray_echo", {"nonce": "still-ready"})
        self.assertEqual(result["structuredContent"]["nonce"], "still-ready")
        await self.client.close()
        self.assertIn("malformed_record", self.client.stderr)
        self.assertNotIn(SECRET, self.client.stderr)

    async def test_oversized_record_closes_connection(self):
        self.client.proc.stdin.write(b"x" * (16 * 1024 + 1) + b"\n")
        await self.client.proc.stdin.drain()
        await asyncio.wait_for(self.client.proc.wait(), 10)
        self.assertEqual(self.client.proc.returncode, 0)
        self.assertEqual(await self.client.proc.stdout.read(), b"")
        await self.client.close()
        self.assertIn("input_limit", self.client.stderr)

    async def test_clean_shutdown(self):
        await self.client.close()
        self.assertEqual(self.client.proc.returncode, 0)
        self.assertIn('"event":"stop"', self.client.stderr)

    async def test_invalid_startup_is_sanitised(self):
        client = await self.start(self.root, SECRET)
        await asyncio.wait_for(client.proc.wait(), 10)
        self.assertEqual(client.proc.returncode, 2)
        self.assertEqual(await client.proc.stdout.read(), b"")
        await client.close()
        self.assertIn("startup_config_invalid", client.stderr)
        self.assertNotIn(SECRET, client.stderr)


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix="leafray-boundary-")
        self.addCleanup(scratch.cleanup)
        self.parent = Path(scratch.name)
        self.root = self.parent / "stage00c"
        self.media = self.root / "media"
        self.media.mkdir(parents=True)
        self.file = self.media / "synthetic.mp4"
        self.fixture = b"permitted synthetic fixture bytes"
        self.workspace = FixtureWorkspace(self.root, hashlib.sha256(self.fixture).hexdigest())

    def denied(self, workspace=None):
        with self.assertRaises(ToolFailure) as caught:
            (workspace or self.workspace).read_fixture("stage00c", "synthetic-clip")
        self.assertEqual(caught.exception.failure, Failure.DENIED)

    def test_fixture_identity_and_digest(self):
        self.file.write_bytes(self.fixture)
        self.assertEqual(self.workspace.read_fixture("stage00c", "synthetic-clip"), self.fixture)
        self.file.write_bytes(b"replacement")
        self.denied()

    def test_missing_fixture(self):
        with self.assertRaises(ToolFailure) as caught:
            self.workspace.read_fixture("stage00c", "synthetic-clip")
        self.assertEqual(caught.exception.failure, Failure.MEDIA_UNAVAILABLE)

    def test_traversal_in_configured_root(self):
        self.denied(replace(self.workspace, root=self.root / ".." / self.root.name))

    def test_symlink(self):
        other = self.parent / "outside.mp4"
        other.write_bytes(self.fixture)
        try:
            self.file.symlink_to(other)
        except OSError as exc:
            self.skipTest(f"Symlink unavailable ({exc.winerror if os.name == 'nt' else exc.errno})")
        self.denied()

    @unittest.skipUnless(os.name == "nt", "Requires Windows junction support")
    def test_junction(self):
        target = self.parent / "outside"
        target.mkdir()
        (target / self.file.name).write_bytes(self.fixture)
        self.media.rmdir()
        shell = Path(os.environ["SYSTEMROOT"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        env = {**os.environ, "LEAFRAY_TEST_LINK": str(self.media), "LEAFRAY_TEST_TARGET": str(target)}
        command = "New-Item -ItemType Junction -Path $env:LEAFRAY_TEST_LINK -Target $env:LEAFRAY_TEST_TARGET -ErrorAction Stop"
        result = subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-Command", command],
                                capture_output=True, env=env, timeout=10)
        if result.returncode != 0 or not self.media.is_junction():
            self.skipTest("Junction creation unavailable")
        self.addCleanup(self.media.rmdir)
        self.denied()

    def test_hardlink(self):
        target = self.parent / "outside.mp4"
        target.write_bytes(self.fixture)
        try:
            os.link(target, self.file)
        except OSError:
            self.skipTest("Hard links unavailable")
        self.denied()


class ProbeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="leafray-probe-")
        self.addCleanup(directory.cleanup)
        self.cwd = Path(directory.name)

    async def probe_error(self, failure, code, **kwargs):
        with self.assertRaises(ToolFailure) as error:
            await bounded_probe([sys.executable, "-c", code], b"", cwd=self.cwd, **kwargs)
        self.assertEqual(error.exception.failure, failure)
        self.assertNotIn(SECRET, str(error.exception))

    async def test_timeout(self):
        await self.probe_error(Failure.PROBE_TIMEOUT, "import time;time.sleep(10)", timeout=0.25)

    async def test_bounded_output(self):
        await self.probe_error(Failure.RESOURCE_LIMIT, "print('x' * 40000)", output_limit=1024)

    async def test_process_failure(self):
        await self.probe_error(Failure.PROBE_FAILED, f"import sys;sys.stderr.write('{SECRET}');sys.exit(7)")

    async def test_missing_process(self):
        with self.assertRaises(ToolFailure) as error:
            await bounded_probe([str(self.cwd / "ffprobe.exe")], b"", cwd=self.cwd)
        self.assertEqual(error.exception.failure, Failure.PROBE_UNAVAILABLE)

    async def test_malformed_media(self):
        if not FFPROBE:
            self.skipTest("FFprobe unavailable")
        from leafray_mcp.media import probe_media
        with self.assertRaises(ToolFailure) as error:
            await probe_media(Path(FFPROBE), self.cwd, SECRET.encode())
        self.assertEqual(error.exception.failure, Failure.PROBE_FAILED)
        self.assertNotIn(SECRET, str(error.exception))

    async def test_malformed_metadata(self):
        for data in (b"{}", b"\xff", b'{"streams": [null]}'):
            with self.subTest(data=data):
                with self.assertRaises(ToolFailure) as error:
                    parse_metadata(data, 10)
                self.assertEqual(error.exception.failure, Failure.MEDIA_INVALID)
