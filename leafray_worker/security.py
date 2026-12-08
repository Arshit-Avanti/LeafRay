"""Path boundary validation and scoped revocable permission enforcement."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import stat

from .db import Database, utc_now_iso
from .errors import WorkerError, WorkerFailure, audit_event

VALID_SCOPES = frozenset({
    "project:read",
    "project:write",
    "timeline:edit",
    "job:read",
    "job:submit",
    "job:cancel",
})


def unlinked_path(path: Path) -> Path:
    """Verify path is absolute, traversal-free, and free of symlink/reparse ancestors."""
    if not path.is_absolute() or ".." in path.parts or (os.name == "nt" and len(path.drive) != 2):
        raise WorkerError(WorkerFailure.DENIED)
    for component in (*reversed(path.parents), path):
        info = component.lstat()
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise WorkerError(WorkerFailure.DENIED)
    return path.resolve(strict=True)


def verify_opened_file(file, expected_path: Path) -> Path:
    """Verify opened file handle matches expected_path and has nlink == 1."""
    info = os.fstat(file.fileno())
    if info.st_nlink != 1 or not stat.S_ISREG(info.st_mode):
        raise WorkerError(WorkerFailure.DENIED)
    if os.name != "nt":
        if not os.path.samestat(info, expected_path.stat()):
            raise WorkerError(WorkerFailure.DENIED)
        return expected_path.resolve(strict=True)

    import ctypes
    from ctypes import wintypes
    import msvcrt

    get_path = ctypes.WinDLL("kernel32", use_last_error=True).GetFinalPathNameByHandleW
    get_path.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    get_path.restype = wintypes.DWORD
    buffer = ctypes.create_unicode_buffer(32768)
    length = get_path(msvcrt.get_osfhandle(file.fileno()), buffer, len(buffer), 0)
    if not 0 < length < len(buffer):
        raise WorkerError(WorkerFailure.DENIED)
    resolved = Path(buffer.value.removeprefix("\\\\?\\"))
    if resolved != expected_path:
        raise WorkerError(WorkerFailure.DENIED)
    return resolved


def resolve_within_root(root: Path, relative_path: str) -> Path:
    """Resolve a safe relative path strictly within an unlinked root directory."""
    if not relative_path or ":" in relative_path or relative_path.startswith(("/", "\\")):
        raise WorkerError(WorkerFailure.DENIED)
    rel = Path(relative_path)
    if rel.is_absolute() or ".." in rel.parts:
        raise WorkerError(WorkerFailure.DENIED)
    safe_root = unlinked_path(root)
    candidate = safe_root / rel
    if candidate.exists():
        resolved = unlinked_path(candidate)
        if not resolved.is_relative_to(safe_root):
            raise WorkerError(WorkerFailure.DENIED)
        return resolved
    # Check all existing ancestors even when more than one component is missing.
    for parent in reversed(candidate.parents):
        if parent.is_relative_to(safe_root):
            try:
                unlinked_path(parent)
            except FileNotFoundError:
                break
    return candidate


def hash_token(token: str) -> str:
    """Hash a session grant token using SHA-256 (never store raw tokens in SQLite)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class PermissionManager:
    """Operator-controlled, revocable, expiring scoped grants."""

    def __init__(self, db: Database):
        self.db = db

    def issue_grant(
        self,
        *,
        client_id: str,
        project_id: str,
        scopes: list[str],
        ttl_seconds: int | None = 3600,
    ) -> dict[str, str]:
        """Issue a new scoped grant; only operator/CLI surfaces should call this."""
        if not client_id or not scopes or not set(scopes).issubset(VALID_SCOPES):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        grant_id = f"grant-{secrets.token_hex(8)}"
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        expires_at = (
            (now + timedelta(seconds=ttl_seconds)).isoformat()
            if ttl_seconds is not None
            else None
        )
        with self.db.write_transaction() as conn:
            row = conn.execute(
                "SELECT 1 FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
            if row is None:
                raise WorkerError(WorkerFailure.NOT_FOUND)
            conn.execute(
                """
                INSERT INTO scoped_permissions
                    (grant_id, client_id, project_id, scopes_json, token_hash, revoked, expires_at, created_at)
                VALUES (?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    grant_id,
                    client_id,
                    project_id,
                    json.dumps(sorted(set(scopes))),
                    hash_token(token),
                    expires_at,
                    now.isoformat(),
                ),
            )
        audit_event("grant_issued")
        return {
            "grant_id": grant_id,
            "client_id": client_id,
            "project_id": project_id,
            "scopes": sorted(set(scopes)),
            "token": token,
            "expires_at": expires_at,
        }

    def revoke_grant(self, grant_id: str) -> None:
        """Revoke an existing grant immediately."""
        with self.db.write_transaction() as conn:
            cur = conn.execute(
                "UPDATE scoped_permissions SET revoked = 1, revoked_at = ? WHERE grant_id = ?",
                (utc_now_iso(), grant_id),
            )
            if cur.rowcount == 0:
                raise WorkerError(WorkerFailure.NOT_FOUND)
        audit_event("grant_revoked")

    def authorize_in_conn(
        self, conn, *, grant_id: str, token: str, project_id: str, required_scope: str
    ) -> str:
        """Verify grant token, revocation, expiration, project scope, and capability inside an existing transaction."""
        if not grant_id or not token or required_scope not in VALID_SCOPES:
            raise WorkerError(WorkerFailure.UNAUTHORIZED)
        row = conn.execute(
            """
            SELECT client_id, project_id, scopes_json, token_hash, revoked, expires_at
            FROM scoped_permissions WHERE grant_id = ?
            """,
            (grant_id,),
        ).fetchone()
        if row is None or row["revoked"] != 0:
            audit_event("auth_denied")
            raise WorkerError(WorkerFailure.UNAUTHORIZED)
        if not hmac.compare_digest(row["token_hash"], hash_token(token)):
            audit_event("auth_denied")
            raise WorkerError(WorkerFailure.UNAUTHORIZED)
        if row["expires_at"] is not None:
            expires_dt = datetime.fromisoformat(row["expires_at"])
            if datetime.now(timezone.utc) >= expires_dt:
                audit_event("auth_expired")
                raise WorkerError(WorkerFailure.UNAUTHORIZED)
        if row["project_id"] != project_id:
            audit_event("auth_scope_denied")
            raise WorkerError(WorkerFailure.DENIED)
        scopes = json.loads(row["scopes_json"])
        if required_scope not in scopes:
            audit_event("auth_scope_denied")
            raise WorkerError(WorkerFailure.DENIED)
        return str(row["client_id"])

    def authorize(self, *, grant_id: str, token: str, project_id: str, required_scope: str) -> str:
        """Verify grant token, revocation, expiration, project scope, and capability."""
        if not grant_id or not token or required_scope not in VALID_SCOPES:
            raise WorkerError(WorkerFailure.UNAUTHORIZED)
        with self.db.read_connection() as conn:
            return self.authorize_in_conn(
                conn, grant_id=grant_id, token=token, project_id=project_id, required_scope=required_scope
            )
