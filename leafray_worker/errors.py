"""Typed error codes and sanitized structured audit logging for leafray_worker."""

from enum import Enum
import logging


class WorkerFailure(str, Enum):
    INVALID_INPUT = "Invalid worker request or arguments."
    UNAUTHORIZED = "Missing, expired, or revoked permission grant."
    DENIED = "Operation is outside the approved scope or policy."
    NOT_FOUND = "Requested project, job, or artifact was not found."
    REVISION_CONFLICT = "Project revision does not match the current state."
    IDEMPOTENCY_CONFLICT = "Idempotency key was reused with different parameters."
    INVALID_TRANSITION = "Requested job state transition is not permitted."
    DEPENDENCY_FAILED = "A prerequisite job did not succeed."
    RESOURCE_BLOCKED = "Insufficient memory, disk space, or worker concurrency."
    TASK_FAILED = "Registered task execution failed."
    STUDIO_DEPENDENCY = "The local Pro Studio Python runtime is missing a required dependency."
    INFERENCE_BUSY = "Inference busy. Another local job still holds the AI slot. Retry after it finishes."
    TASK_TIMEOUT = "Registered task exceeded its execution deadline."
    CANCELLED = "Job was cancelled."
    INTERRUPTED = "Job was interrupted by a worker restart."
    WORKER_BUSY = "An execution worker already owns this database."
    DATABASE_ERROR = "Database operation could not be completed."
    INTERNAL = "Internal worker error."


class WorkerError(Exception):
    """Domain error carrying a fixed WorkerFailure code and an optional safe message."""

    def __init__(self, failure: WorkerFailure, *, safe_message: str | None = None):
        self.safe_message = safe_message or failure.value
        super().__init__(self.safe_message)
        self.failure = failure


def configure_worker_logging() -> None:
    """Configure sanitized JSON event logging on stderr."""
    logger = logging.getLogger("leafray_worker")
    if logger.handlers:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter('{"component":"leafray_worker","event":"%(message)s"}'))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def audit_event(event: str) -> None:
    """Emit a fixed, secret-free audit event token."""
    logging.getLogger("leafray_worker").info(event)
