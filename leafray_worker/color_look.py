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

ColorLook = Literal[
    "ag02.restaurant-rec709.v1",
    "ag02.automotive-steel-crisp.v1",
    "ag02.corporate-clean-studio.v1",
    "ag02.documentary-neutral-archive.v1",
    "ag02.educational-legible.v1",
    "ag02.fashion-soft-film.v1",
    "ag02.fitness-kinetic-punch.v1",
    "ag02.high-energy-vivid.v1",
    "ag02.luxury-warm-editorial.v1",
    "ag02.natural-cinematic.v1",
    "ag02.personal-brand-warmth.v1",
    "ag02.product-true-color.v1",
    "ag02.travel-golden-hour.v1",
]
RESTAURANT_LOOK: ColorLook = "ag02.restaurant-rec709.v1"
LUTS_DIR = Path(__file__).resolve().parents[1] / "leafray_stack" / "creative_assets" / "luts"
LUT_CATALOG: dict[str, tuple[str, str]] = {
    "ag02.restaurant-rec709.v1": (
        "restaurant_appetizing_v1.cube",
        "06086bc3370cc391465fe3b1ecba90b11f5b71943aec414aa5284faba5b9801b",
    ),
    "ag02.automotive-steel-crisp.v1": (
        "automotive_steel_crisp_v1.cube",
        "9e3ada6906668dce7799a6012999d0cac896dc1c36e3370f0504a2262919231e",
    ),
    "ag02.corporate-clean-studio.v1": (
        "corporate_clean_studio_v1.cube",
        "15659c55b8ca10c8f16f7429897f3f817f501872027c8cf2a9e83b69b5c2f233",
    ),
    "ag02.documentary-neutral-archive.v1": (
        "documentary_neutral_archive_v1.cube",
        "7ef58f0f486d896a4b5290a120d6808bad5a1694cd9fa0eaa2ff875729b84b0e",
    ),
    "ag02.educational-legible.v1": (
        "educational_legible_v1.cube",
        "68ecda8a7b1992799d6af9bc3804460f03931f727172c1d8eaf5b88cf23c9778",
    ),
    "ag02.fashion-soft-film.v1": (
        "fashion_soft_film_v1.cube",
        "bf9dc8728fbcc284f010f78a69a943b7f12d003fdeb3b434411f0cb097b53a35",
    ),
    "ag02.fitness-kinetic-punch.v1": (
        "fitness_kinetic_punch_v1.cube",
        "0518175e9483be9d523ab9975bb45bb05fe820ec96dab25ce594ee97f1298be6",
    ),
    "ag02.high-energy-vivid.v1": (
        "high_energy_vivid_v1.cube",
        "70e1f17886264b8e3021971fcd832fbdb8718934b3e2cc0c94a58ee6b91e5224",
    ),
    "ag02.luxury-warm-editorial.v1": (
        "luxury_warm_editorial_v1.cube",
        "54d5e90b36f4ab5bf2be2aeae1cdbfa66fa2c3dca90f06f2b4e4aa501cc3f195",
    ),
    "ag02.natural-cinematic.v1": (
        "natural_cinematic_v1.cube",
        "c5810d837ebcb1f2bd79b0d95e3c412b891f614a5a55b1ac0ad6c149e95f2517",
    ),
    "ag02.personal-brand-warmth.v1": (
        "personal_brand_warmth_v1.cube",
        "2538d7a5bbb5213df010c01b1eeaf31d83da53e65d3147ba276067eefe8bdca8",
    ),
    "ag02.product-true-color.v1": (
        "product_true_color_v1.cube",
        "3e5572837d4d8f3aa5276902f145202190e73172e27da212174b571e273f360f",
    ),
    "ag02.travel-golden-hour.v1": (
        "travel_golden_hour_v1.cube",
        "9229ace323c091c87631967c4e5bdf8c75d0ecd73689ad9cb45ac3a20e85288a",
    ),
}
LUT_PATH = LUTS_DIR / "restaurant_appetizing_v1.cube"
LUT_SHA256 = LUT_CATALOG[RESTAURANT_LOOK][1]
CUBE_SIZE = 17
HALD_LEVEL = 5
MAX_LUT_BYTES = 220_000


def look_id_for_cube(lut_filename: str) -> ColorLook:
    """Resolve an AG-02 cube filename to its typed ColorLook identifier."""
    target = Path(lut_filename).name
    for look_id, (fname, _) in LUT_CATALOG.items():
        if fname == target:
            return look_id  # type: ignore[return-value]
    return "ag02.natural-cinematic.v1"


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


def _cube_table(raw: bytes, expected_sha256: str = LUT_SHA256) -> list[tuple[float, float, float]]:
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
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
    entry = LUT_CATALOG.get(look)
    if entry is None:
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    fname, expected_sha = entry
    lut_path = LUTS_DIR / fname
    try:
        with locked_reader(lut_path) as source:
            raw = source.read(MAX_LUT_BYTES + 1)
            if len(raw) > MAX_LUT_BYTES:
                raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
        data = _to_hald(_cube_table(raw, expected_sha256=expected_sha))
        rendered = directory / ("color-" + secrets.token_hex(8) + ".ppm")
        with owned_file(rendered, new=True) as output:
            output.write(data)
            output.flush()
            return rendered, (identity(output), fingerprint(output))
    except (OSError, pywintypes.error) as exc:
        code = WorkerFailure.NOT_FOUND if getattr(exc, "winerror", None) in (2, 3) else WorkerFailure.DENIED
        raise WorkerError(code) from None
