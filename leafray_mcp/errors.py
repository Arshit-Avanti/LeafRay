from enum import Enum
import logging


class Failure(str, Enum):
    INVALID_INPUT = "Invalid tool arguments."
    UNKNOWN_TOOL = "The requested tool is unavailable."
    DENIED = "Project or media is outside the approved fixture."
    MEDIA_UNAVAILABLE = "The approved synthetic file is unavailable."
    MEDIA_INVALID = "The synthetic media or its metadata is invalid."
    PROBE_UNAVAILABLE = "The configured FFprobe executable is unavailable."
    PROBE_TIMEOUT = "Media probing exceeded its deadline."
    PROBE_FAILED = "FFprobe could not complete the media probe."
    RESOURCE_LIMIT = "The probe exceeded its output limit."
    BUSY = "A media probe is already running."
    WORKER_UNAVAILABLE = "The LeafRay worker service is unavailable."
    WORKER_REJECTED = "The LeafRay worker rejected the request."
    INTERNAL = "The request could not be completed."


class ToolFailure(Exception):
    def __init__(self, failure: Failure):
        super().__init__(failure.value)
        self.failure = failure


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter('{"component":"leafray_mcp","event":"%(message)s"}'))
    logger = logging.getLogger("leafray_mcp")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    # The SDK may include incoming request data in its diagnostics.
    logging.getLogger("mcp").setLevel(logging.CRITICAL + 1)


def audit(event: str) -> None:
    # Only fixed event names and enum members are passed by callers.
    logging.getLogger("leafray_mcp").info(event)
