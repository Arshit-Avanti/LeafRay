"""Reviewed AG-02 SDR color transforms for the isolated FFmpeg renderer."""

import hashlib
import math
from pathlib import Path
import secrets
import struct
from typing import Literal

import pywintypes

from .errors import WorkerError, WorkerFailure
from .local_files import fingerprint, identity, locked_reader
from .publication import owned_file

ColorLook = Literal["ag02.restaurant-rec709.v1"]
RESTAURANT_LOOK: ColorLook = "ag02.restaurant-rec709.v1"
LUT_PATH = Path(
    r"D:\LeafRayData\worktrees\leafray-ag02\leafray_stack\creative_assets\luts\restaurant_appetizing_v1.cube"
)
LUT_SHA256 = "06086bc3370cc391465fe3b1ecba90b11f5b71943aec414aa5284faba5b9801b"
CUBE_SIZE = 17
HALD_LEVEL = 5
MAX_LUT_BYTES = 220_000


def compatible_rec709(records) -> bool:
    matches = []
    for record in records:
        stream = next((s for s in record["streams"] if s.get("codec_type") == "video"), {})
        matches.append(
            record["asset_kind"] == "video"
            and all(stream.get(k) == "bt709" for k in ("color_space", "color_transfer", "color_primaries"))
            and stream.get("color_range") == "tv"
        )
    return bool(matches) and all(matches)


def _cube_table(raw: bytes) -> list[tuple[float, float, float]]:
    if hashlib.sha256(raw).hexdigest() != LUT_SHA256:
        raise WorkerError(WorkerFailure.DENIED)
    rows = []
    size = None
    try:
        for line in raw.decode("ascii").splitlines():
            parts = line.strip().split()
            if not parts or parts[0].startswith("#") or parts[0] == "TITLE":
                continue
            if parts[0] == "LUT_3D_SIZE" and size is None:
                size = int(parts[1])
            elif parts[0] in ("DOMAIN_MIN", "DOMAIN_MAX"):
                required = 0.0 if parts[0] == "DOMAIN_MIN" else 1.0
                if len(parts) != 4 or any(float(v) != required for v in parts[1:]):
                    raise ValueError
            else:
                values = tuple(float(v) for v in parts)
                if len(values) != 3 or any(not math.isfinite(v) or not 0 <= v <= 1 for v in values):
                    raise ValueError
                rows.append(values)
        if size != CUBE_SIZE or len(rows) != CUBE_SIZE ** 3:
            raise ValueError
    except (UnicodeError, ValueError, IndexError):
        raise WorkerError(WorkerFailure.INVALID_INPUT) from None
    return rows


def _to_hald(table: list[tuple[float, float, float]]) -> bytes:
    """Resample the reviewed 17-point RGB cube into a 25-point Hald CLUT."""
    grid = HALD_LEVEL ** 2
    side = HALD_LEVEL ** 3
    data = bytearray(f"P6\n{side} {side}\n65535\n".encode("ascii"))
    axes = []
    for index in range(grid):
        position = (CUBE_SIZE - 1) * index / (grid - 1)
        low = min(CUBE_SIZE - 2, int(position))
        offset = position - low
        axes.append(((low, 1 - offset), (low + 1, offset)))
    for b in axes:
        for g in axes:
            for r in axes:
                rgb = [0.0, 0.0, 0.0]
                for bv, bw in b:
                    for gv, gw in g:
                        for rv, rw in r:
                            pixel = table[rv + CUBE_SIZE * (gv + CUBE_SIZE * bv)]
                            weight = rw * gw * bw
                            for channel in range(3):
                                rgb[channel] += pixel[channel] * weight
                data.extend(struct.pack(">HHH", *(round(value * 65535) for value in rgb)))
    return bytes(data)


def stage_hald(look: ColorLook, directory: Path) -> tuple[Path, tuple[str, str]]:
    if look != RESTAURANT_LOOK:
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    try:
        with locked_reader(LUT_PATH) as source:
            raw = source.read(MAX_LUT_BYTES + 1)
            if len(raw) > MAX_LUT_BYTES:
                raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
        data = _to_hald(_cube_table(raw))
        rendered = directory / ("color-" + secrets.token_hex(8) + ".ppm")
        with owned_file(rendered, new=True) as output:
            output.write(data)
            output.flush()
            return rendered, (identity(output), fingerprint(output))
    except (OSError, pywintypes.error) as exc:
        code = WorkerFailure.NOT_FOUND if getattr(exc, "winerror", None) in (2, 3) else WorkerFailure.DENIED
        raise WorkerError(code) from None
