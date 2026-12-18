"""LEAFRAY Pro Studio — Zero-Key Public Meme Fetcher, Built-In Safe Pack & User Vault Scanner.

Integrates:
1. Imgflip Public Catalog (``GET https://api.imgflip.com/get_memes`` & ``?type=gif,image``)
2. Memegen.link (``GET https://api.memegen.link/templates/`` + stateless caption rendering)
3. Built-In Offline Safe Pack (``D:\\LeafRayData\\assets\\builtin_memes\\``, COMMERCIAL_SAFE)
4. User Meme Vault Scanner (``D:\\LeafRayData\\assets\\user_memes\\``, CREATOR_MEME)

All caches and media live strictly under ``D:\\LeafRayData\\assets\\`` with SHA-256
deduplication, strict timeouts, rate-limit politeness, and clean offline fallback.
"""

from __future__ import annotations

import array
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import time
from typing import Any
import urllib.parse
import urllib.request
import wave
import zlib

from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg
from leafray_stack.runtime_paths import resolve_data_root
from .sfx_library import load_asset_catalog, resolve_assets_root, save_asset_catalog, sha256_file

IMGFLIP_URL = "https://api.imgflip.com/get_memes"
IMGFLIP_GIF_URL = "https://api.imgflip.com/get_memes?type=gif,image"
MEMEGEN_TEMPLATES_URL = "https://api.memegen.link/templates/"
MEMEGEN_BASE_URL = "https://api.memegen.link"

USER_MEME_VISUAL_EXTS = frozenset({".mp4", ".mov", ".webm", ".gif", ".png", ".jpg", ".jpeg", ".webp"})
USER_MEME_AUDIO_EXTS = frozenset({".wav", ".mp3", ".ogg", ".flac"})
USER_MEME_EXTS = USER_MEME_VISUAL_EXTS | USER_MEME_AUDIO_EXTS

TAG_KEYWORDS: dict[str, tuple[str, ...]] = {
    "shock": ("pikachu", "shock", "brain", "panik", "panic", "wtf", "wait", "disaster", "confused", "distracted", "what"),
    "win": ("success", "stonks", "chad", "win", "drake", "approved", "big brain", "smart", "leonardo", "cheers", "goat"),
    "fail": ("disaster", "fine", "clown", "sad", "pain", "harold", "oof", "bruh", "facepalm", "fail", "skeptical"),
    "comparison": ("drake", "button", "two buttons", "distracted", "vs", "uno", "same picture", "change my mind", "tuxedo", "pooh"),
    "hype": ("stonks", "sigma", "fire", "galaxy", "expanding", "lets go", "epic", "handshake", "buff", "gigachad"),
    "reaction": ("cat", "doge", "kermit", "elmo", "monkey", "spider", "think", "nod", "blinking", "woman yelling"),
}

STYLE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "indian_desi": ("desi", "indian", "cricket", "chai", "paise", "paisa", "bhai", "jugaad", "bollywood", "hera pheri"),
    "gaming_sports": ("clutch", "gg", "win", "lose", "boss", "level", "rank", "goal", "match", "chad", "uno", "sweating"),
}

BUILTIN_SAFE_PRESETS: tuple[dict[str, Any], ...] = (
    {
        "asset_id": "builtin_wait_for_it",
        "caption": "WAIT FOR IT...",
        "subtitle": "Hold right there",
        "tags": ["reaction", "shock", "hype"],
        "styles": ["global", "reaction_only", "indian_desi", "gaming_sports"],
        "accent": "#38BDF8",
        "bg": "#0F172A",
        "preferred_mode": "top_bar_caption",
    },
    {
        "asset_id": "builtin_plot_twist",
        "caption": "PLOT TWIST",
        "subtitle": "Did not see that coming",
        "tags": ["shock", "reaction"],
        "styles": ["global", "reaction_only", "gaming_sports"],
        "accent": "#F43F5E",
        "bg": "#18181B",
        "preferred_mode": "freeze_zoom",
    },
    {
        "asset_id": "builtin_no_way",
        "caption": "NO WAY?!",
        "subtitle": "Wait what just happened",
        "tags": ["shock", "reaction"],
        "styles": ["global", "reaction_only"],
        "accent": "#F59E0B",
        "bg": "#1E293B",
        "preferred_mode": "freeze_zoom",
    },
    {
        "asset_id": "builtin_worth_it",
        "caption": "100% WORTH IT",
        "subtitle": "Instant upgrade",
        "tags": ["win", "hype"],
        "styles": ["global", "reaction_only"],
        "accent": "#10B981",
        "bg": "#064E3B",
        "preferred_mode": "top_bar_caption",
    },
    {
        "asset_id": "builtin_exactly_this",
        "caption": "EXACTLY THIS",
        "subtitle": "Zero notes",
        "tags": ["win", "reaction", "comparison"],
        "styles": ["global", "reaction_only"],
        "accent": "#2DD4BF",
        "bg": "#0F172A",
        "preferred_mode": "top_bar_caption",
    },
    {
        "asset_id": "builtin_meanwhile",
        "caption": "MEANWHILE...",
        "subtitle": "Two seconds earlier",
        "tags": ["comparison", "fail", "reaction"],
        "styles": ["global", "reaction_only"],
        "accent": "#A78BFA",
        "bg": "#1E1B4B",
        "preferred_mode": "cutaway",
    },
    {
        "asset_id": "builtin_clutch_moment",
        "caption": "CLUTCH MOMENT",
        "subtitle": "Locked in at 100%",
        "tags": ["win", "hype"],
        "styles": ["gaming_sports", "global"],
        "accent": "#22D3EE",
        "bg": "#090D16",
        "preferred_mode": "freeze_zoom",
    },
    {
        "asset_id": "builtin_gg_reset",
        "caption": "EXPECTATION VS REALITY",
        "subtitle": "Look closely",
        "tags": ["comparison", "fail"],
        "styles": ["global", "gaming_sports", "reaction_only"],
        "accent": "#FB7185",
        "bg": "#1F2937",
        "preferred_mode": "cutaway",
    },
    {
        "asset_id": "builtin_paisa_vasool",
        "caption": "FULL PAISA VASOOL",
        "subtitle": "Ekdam next level",
        "tags": ["win", "hype", "reaction"],
        "styles": ["indian_desi", "global"],
        "accent": "#FBBF24",
        "bg": "#1E1B4B",
        "preferred_mode": "top_bar_caption",
    },
    {
        "asset_id": "builtin_bhai_kya_scene",
        "caption": "ARRE BHAI BHAI",
        "subtitle": "Real twist incoming",
        "tags": ["shock", "reaction", "hype"],
        "styles": ["indian_desi", "reaction_only"],
        "accent": "#F97316",
        "bg": "#18181B",
        "preferred_mode": "freeze_zoom",
    },
)


class _RateLimiter:
    def __init__(self, min_interval_s: float = 0.25) -> None:
        self.min_interval_s = float(min_interval_s)
        self._last_ts = 0.0

    def wait(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_ts
        if elapsed < self.min_interval_s:
            time.sleep(self.min_interval_s - elapsed)
        self._last_ts = time.monotonic()


_LIMITER = _RateLimiter(0.20)


def infer_meme_tags(text: str) -> tuple[list[str], list[str]]:
    low = (text or "").lower()
    tags = [tag for tag, kws in TAG_KEYWORDS.items() if any(kw in low for kw in kws)]
    if not tags:
        tags = ["reaction"]
    styles = [st for st, kws in STYLE_KEYWORDS.items() if any(kw in low for kw in kws)]
    if "global" not in styles:
        styles.append("global")
    if "reaction" in tags and "reaction_only" not in styles:
        styles.append("reaction_only")
    return sorted(set(tags)), sorted(set(styles))


def memegen_escape(text: str) -> str:
    """Escape caption text per Memegen.link stateless URL specification."""
    s = (text or "_").strip() or "_"
    replacements = (
        ("_", "__"),
        ("-", "--"),
        (" ", "_"),
        ("?", "~q"),
        ("&", "~a"),
        ("%", "~p"),
        ("#", "~h"),
        ("/", "~s"),
        ("\\", "~b"),
        ("<", "~l"),
        (">", "~g"),
        ('"', "''"),
    )
    for src, dst in replacements:
        s = s.replace(src, dst)
    return urllib.parse.quote(s, safe="_-~.'!")


def _http_get_bytes(url: str, *, timeout_s: float = 10.0) -> bytes:
    _LIMITER.wait()
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "LeafRayStudio/1.0 (+local-desktop)",
            "Accept": "application/json, image/*;q=0.9",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return resp.read()


def _http_get_json(url: str, *, timeout_s: float = 10.0) -> Any:
    raw = _http_get_bytes(url, timeout_s=timeout_s)
    return json.loads(raw.decode("utf-8"))


def parse_imgflip_memes(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse Imgflip `/get_memes` JSON payload into normalized catalog items."""
    if not isinstance(payload, dict) or not payload.get("success"):
        return []
    memes = ((payload.get("data") or {}).get("memes")) or []
    out: list[dict[str, Any]] = []
    for item in memes:
        if not isinstance(item, dict) or not item.get("url"):
            continue
        mid = str(item.get("id") or "")
        name = str(item.get("name") or f"meme_{mid}")
        url = str(item["url"])
        ext = Path(urllib.parse.urlparse(url).path).suffix.lower() or ".jpg"
        tags, styles = infer_meme_tags(name)
        out.append({
            "asset_id": f"imgflip_{mid}",
            "provider": "imgflip",
            "template_id": mid,
            "name": name,
            "url": url,
            "ext": ext if ext in (".jpg", ".jpeg", ".png", ".gif", ".webp") else ".jpg",
            "is_animated": ext == ".gif",
            "width": int(item.get("width") or 0),
            "height": int(item.get("height") or 0),
            "box_count": int(item.get("box_count") or 2),
            "captions": int(item.get("captions") or 0),
            "tags": tags,
            "styles": styles,
            "license_tier": "CREATOR_MEME",
        })
    return out


def parse_memegen_templates(payload: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Parse Memegen `/templates/` JSON payload into normalized catalog items."""
    if not isinstance(payload, list):
        return []
    out: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        tid = str(item["id"])
        name = str(item.get("name") or tid)
        blank = str(item.get("blank") or f"{MEMEGEN_BASE_URL}/images/{tid}.png")
        example_url = ""
        ex = item.get("example")
        if isinstance(ex, dict):
            example_url = str(ex.get("url") or "")
        ext = Path(urllib.parse.urlparse(blank).path).suffix.lower() or ".png"
        tags, styles = infer_meme_tags(f"{name} {' '.join(item.get('keywords') or [])}")
        out.append({
            "asset_id": f"memegen_{tid}",
            "provider": "memegen",
            "template_id": tid,
            "name": name,
            "url": blank,
            "example_url": example_url,
            "ext": ext if ext in (".jpg", ".jpeg", ".png", ".gif", ".webp") else ".png",
            "is_animated": ext == ".gif",
            "lines": int(item.get("lines") or 2),
            "tags": tags,
            "styles": styles,
            "license_tier": "CREATOR_MEME",
        })
    return out


def _write_pure_png_fallback(path: Path, width: int, height: int, rgb: tuple[int, int, int]) -> None:
    """Write a minimal valid RGBA PNG without Pillow (used only if PIL unavailable)."""
    r, g, b = rgb
    raw_rows = bytearray()
    row = bytes((r, g, b, 235)) * width
    for _ in range(height):
        raw_rows.append(0)
        raw_rows.extend(row)

    def _chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), 6)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    path.write_bytes(png)


def _render_builtin_card_png(path: Path, preset: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image, ImageDraw, ImageFont

        w, h = 720, 180
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        bg = preset["bg"].lstrip("#")
        bg_rgb = tuple(int(bg[i : i + 2], 16) for i in (0, 2, 4))
        ac = preset["accent"].lstrip("#")
        ac_rgb = tuple(int(ac[i : i + 2], 16) for i in (0, 2, 4))

        draw.rounded_rectangle([(8, 8), (w - 8, h - 8)], radius=28, fill=(*bg_rgb, 232), outline=(*ac_rgb, 255), width=4)
        draw.rounded_rectangle([(24, 28), (34, h - 28)], radius=5, fill=(*ac_rgb, 255))

        try:
            font_lg = ImageFont.truetype("arialbd.ttf", 44)
            font_sm = ImageFont.truetype("arial.ttf", 24)
        except Exception:
            font_lg = ImageFont.load_default()
            font_sm = ImageFont.load_default()

        draw.text((54, 34), preset["caption"], font=font_lg, fill=(255, 255, 255, 255))
        draw.text((56, 98), preset["subtitle"], font=font_sm, fill=(*ac_rgb, 255))
        img.save(path, format="PNG")
    except Exception:
        bg = preset["bg"].lstrip("#")
        rgb = tuple(int(bg[i : i + 2], 16) for i in (0, 2, 4))
        _write_pure_png_fallback(path, 480, 120, rgb)


def ensure_builtin_memes(assets_root: Path | str | None = None, *, force_regen: bool = False) -> list[dict[str, Any]]:
    """Create the offline COMMERCIAL_SAFE built-in reaction meme pack on D:\\."""
    root = resolve_assets_root(assets_root)
    bdir = root / "builtin_memes"
    items: list[dict[str, Any]] = []
    for preset in BUILTIN_SAFE_PRESETS:
        png_path = bdir / f"{preset['asset_id']}.png"
        if force_regen or not png_path.is_file():
            _render_builtin_card_png(png_path, preset)
        items.append({
            "asset_id": preset["asset_id"],
            "name": preset["caption"],
            "caption_text": preset["caption"],
            "subtitle": preset["subtitle"],
            "path": str(png_path),
            "tags": list(preset["tags"]),
            "styles": list(preset["styles"]),
            "preferred_mode": preset["preferred_mode"],
            "sha256": sha256_file(png_path),
            "size_bytes": png_path.stat().st_size,
            "license_tier": "COMMERCIAL_SAFE",
            "source": "builtin_safe",
        })
    cat = load_asset_catalog(root)
    cat["builtin_memes"] = items
    save_asset_catalog(cat, root)
    return items


def scan_user_meme_vault(assets_root: Path | str | None = None) -> list[dict[str, Any]]:
    """Scan ``D:\\LeafRayData\\assets\\user_memes\\`` for user-supplied memes & SFX."""
    root = resolve_assets_root(assets_root)
    vdir = root / "user_memes"
    items: list[dict[str, Any]] = []
    for p in sorted(vdir.rglob("*")):
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        if ext not in USER_MEME_EXTS:
            continue
        rel = p.relative_to(vdir)
        parts_low = {part.lower() for part in rel.parts[:-1]}
        is_audio = ext in USER_MEME_AUDIO_EXTS or "sfx" in parts_low
        format_hint = "sfx" if is_audio else (
            "green_screen" if "green_screen" in parts_low or "greenscreen" in p.stem.lower()
            else ("cutaway" if "cutaways" in parts_low else "top_bar_caption")
        )
        tags, styles = infer_meme_tags(f"{p.stem} {' '.join(parts_low)}")
        if "indian_desi" in parts_low and "indian_desi" not in styles:
            styles.append("indian_desi")
        if "gaming_sports" in parts_low and "gaming_sports" not in styles:
            styles.append("gaming_sports")
        items.append({
            "asset_id": f"user_{re.sub(r'[^a-zA-Z0-9_]+', '_', p.stem).strip('_')}_{sha256_file(p)[:8]}",
            "name": p.stem.replace("_", " ").strip(),
            "path": str(p),
            "ext": ext,
            "is_audio": is_audio,
            "is_video": ext in {".mp4", ".mov", ".webm"},
            "is_animated": ext == ".gif",
            "format_hint": format_hint,
            "tags": sorted(set(tags)),
            "styles": sorted(set(styles)),
            "sha256": sha256_file(p),
            "size_bytes": p.stat().st_size,
            "license_tier": "CREATOR_MEME",
            "source": "user_vault",
        })
    cat = load_asset_catalog(root)
    cat["user_memes"] = items
    save_asset_catalog(cat, root)
    return items


def _cache_media_bytes(media_dir: Path, stem_hint: str, ext: str, data: bytes) -> tuple[Path, str]:
    digest = hashlib.sha256(data).hexdigest()
    safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", stem_hint).strip("_")[:40] or "meme"
    dst = media_dir / f"{safe_stem}_{digest[:16]}{ext}"
    if not dst.is_file():
        tmp = media_dir / f".{safe_stem}.{os.getpid()}.part"
        tmp.write_bytes(data)
        tmp.replace(dst)
    return dst, digest


def sync_public_memes(
    assets_root: Path | str | None = None,
    *,
    max_download: int = 24,
    include_gifs: bool = True,
    timeout_s: float = 10.0,
) -> dict[str, Any]:
    """Fetch Imgflip & Memegen catalogs (zero key), SHA-256 cache media on D:, offline-safe."""
    root = resolve_assets_root(assets_root)
    cache_dir = root / "public_memes_cache"
    media_dir = cache_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    cat_json = cache_dir / "public_catalog.json"

    existing: list[dict[str, Any]] = []
    if cat_json.is_file():
        try:
            existing = list(json.loads(cat_json.read_text(encoding="utf-8")).get("items") or [])
        except Exception:
            existing = []

    fetched_items: list[dict[str, Any]] = []
    errors: list[str] = []

    # 1. Imgflip Public Catalog
    for url in ([IMGFLIP_URL, IMGFLIP_GIF_URL] if include_gifs else [IMGFLIP_URL]):
        try:
            raw = _http_get_json(url, timeout_s=timeout_s)
            fetched_items.extend(parse_imgflip_memes(raw))
        except Exception as exc:
            errors.append(f"imgflip:{type(exc).__name__}")

    # 2. Memegen.link Templates
    try:
        m_raw = _http_get_json(MEMEGEN_TEMPLATES_URL, timeout_s=timeout_s)
        fetched_items.extend(parse_memegen_templates(m_raw))
    except Exception as exc:
        errors.append(f"memegen:{type(exc).__name__}")

    # Merge with existing cache by asset_id
    by_id: dict[str, dict[str, Any]] = {it["asset_id"]: it for it in existing if isinstance(it, dict) and it.get("asset_id")}
    for it in fetched_items:
        prev = by_id.get(it["asset_id"], {})
        merged = {**prev, **it}
        if prev.get("local_path") and Path(str(prev["local_path"])).is_file():
            merged["local_path"] = prev["local_path"]
            merged["sha256"] = prev.get("sha256", "")
        by_id[it["asset_id"]] = merged

    # Download diverse top items to D:\LeafRayData\assets\public_memes_cache\media\
    all_items = list(by_id.values())
    # Prioritize animated GIFs + high-caption Imgflip + Memegen items
    all_items.sort(
        key=lambda x: (
            0 if (x.get("local_path") and Path(str(x["local_path"])).is_file()) else 1,
            0 if x.get("is_animated") else 1,
            -int(x.get("captions") or 0),
        )
    )
    downloaded_now = 0
    for item in all_items:
        local_p = item.get("local_path")
        if local_p and Path(str(local_p)).is_file():
            continue
        if downloaded_now >= max_download:
            continue
        dl_url = item.get("example_url") or item.get("url")
        if not dl_url:
            continue
        try:
            blob = _http_get_bytes(dl_url, timeout_s=timeout_s)
            if len(blob) < 256:
                continue
            dst, digest = _cache_media_bytes(media_dir, item["asset_id"], item.get("ext", ".jpg"), blob)
            item["local_path"] = str(dst)
            item["sha256"] = digest
            item["size_bytes"] = len(blob)
            downloaded_now += 1
        except Exception:
            continue

    cached_media_count = sum(1 for it in all_items if it.get("local_path") and Path(str(it["local_path"])).is_file())
    payload = {
        "schema_version": 1,
        "updated_at_epoch": int(time.time()),
        "total_catalog_items": len(all_items),
        "cached_media_count": cached_media_count,
        "offline_fallback": bool(errors) and not fetched_items,
        "errors": errors,
        "items": all_items,
    }
    tmp = cache_dir / f".public_catalog.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(cat_json)

    cat = load_asset_catalog(root)
    cat["public_memes"] = [
        {
            "asset_id": it["asset_id"],
            "provider": it.get("provider", "public"),
            "name": it.get("name", ""),
            "path": it.get("local_path", ""),
            "tags": it.get("tags", []),
            "styles": it.get("styles", ["global"]),
            "is_animated": bool(it.get("is_animated")),
            "sha256": it.get("sha256", ""),
            "license_tier": "CREATOR_MEME",
            "source": "public_memes",
        }
        for it in all_items
        if it.get("local_path") and Path(str(it["local_path"])).is_file()
    ]
    save_asset_catalog(cat, root)

    return {
        "total_catalog_items": len(all_items),
        "cached_media_count": cached_media_count,
        "downloaded_now": downloaded_now,
        "offline_fallback": payload["offline_fallback"],
        "errors": errors,
        "cache_dir": str(cache_dir),
    }


def render_memegen_caption(
    template_id: str,
    top_text: str,
    bottom_text: str = "_",
    *,
    ext: str = "png",
    assets_root: Path | str | None = None,
    timeout_s: float = 10.0,
) -> dict[str, Any] | None:
    """Statelessly render & SHA-256 cache a captioned Memegen image/GIF/WebP under D:\\."""
    root = resolve_assets_root(assets_root)
    media_dir = root / "public_memes_cache" / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    clean_ext = ext.lstrip(".").lower()
    if clean_ext not in ("png", "jpg", "gif", "webp"):
        clean_ext = "png"
    key = hashlib.sha256(f"{template_id}|{top_text}|{bottom_text}|{clean_ext}".encode("utf-8")).hexdigest()[:16]
    cached_cand = list(media_dir.glob(f"memegen_{template_id}_{key}_*.{clean_ext}"))
    if cached_cand:
        p = cached_cand[0]
        return {
            "asset_id": f"memegen_cap_{template_id}_{key}",
            "path": str(p),
            "sha256": sha256_file(p),
            "cached": True,
            "license_tier": "CREATOR_MEME",
        }
    url = f"{MEMEGEN_BASE_URL}/images/{urllib.parse.quote(template_id)}/{memegen_escape(top_text)}/{memegen_escape(bottom_text)}.{clean_ext}"
    try:
        blob = _http_get_bytes(url, timeout_s=timeout_s)
        if len(blob) < 256:
            return None
        dst, digest = _cache_media_bytes(media_dir, f"memegen_{template_id}_{key}", f".{clean_ext}", blob)
        return {
            "asset_id": f"memegen_cap_{template_id}_{key}",
            "path": str(dst),
            "sha256": digest,
            "cached": False,
            "license_tier": "CREATOR_MEME",
        }
    except Exception:
        return None


def load_cached_public_memes(assets_root: Path | str | None = None) -> list[dict[str, Any]]:
    """Load locally cached public meme assets (strictly offline-safe)."""
    root = resolve_assets_root(assets_root)
    cat_json = root / "public_memes_cache" / "public_catalog.json"
    items: list[dict[str, Any]] = []
    if cat_json.is_file():
        try:
            raw_items = json.loads(cat_json.read_text(encoding="utf-8")).get("items") or []
            for it in raw_items:
                lp = it.get("local_path") or it.get("path") or ""
                if lp and Path(str(lp)).is_file():
                    items.append({
                        **it,
                        "path": str(lp),
                        "license_tier": "CREATOR_MEME",
                        "source": "public_memes",
                    })
        except Exception:
            pass
    if not items:
        cat = load_asset_catalog(root)
        for it in cat.get("public_memes") or []:
            if it.get("path") and Path(str(it["path"])).is_file():
                items.append({**it, "license_tier": "CREATOR_MEME", "source": "public_memes"})
    return items


# =====================================================================
# Bollywood & Indian Meme Soundboard + Visual Templates (Lock 2.1)
# =====================================================================

MYINSTANTS_BASE_URL = "https://www.myinstants.com"
MYINSTANTS_SEARCH_URL = "https://www.myinstants.com/en/search/?name="
MYINSTANTS_INDIA_URL = "https://www.myinstants.com/en/index/in/"
INDIAN_TEMPLATES_INDEX_URL = "https://raw.githubusercontent.com/rising-entropy/Indian-Meme-Templates/main/Index.json"

CURATED_BOLLYWOOD_PACK: tuple[dict[str, Any], ...] = (
    {"query": "paisa hi paisa hoga", "mood_tag": "money_win", "keywords": ["paisa", "money", "price", "profit", "offer", "discount", "sale", "rich", "cash", "business"]},
    {"query": "phir hera pheri", "mood_tag": "money_win", "keywords": ["scheme", "double", "deal", "hera pheri"]},
    {"query": "baburao", "mood_tag": "swag_comedy", "keywords": ["baburao", "comedy", "funny", "laugh"]},
    {"query": "ye baburao ka style hai", "mood_tag": "swag_comedy", "keywords": ["style", "swag", "cool", "drip"]},
    {"query": "maza aaya", "mood_tag": "swag_comedy", "keywords": ["enjoy", "maza", "tasty", "awesome", "love"]},
    {"query": "ruko jara", "mood_tag": "patience_setup", "keywords": ["wait", "hold", "patience", "setup", "pause", "secret"]},
    {"query": "kuchh to gadbad hai", "mood_tag": "shock_twist", "keywords": ["sus", "suspicious", "mystery", "twist", "wrong", "problem", "cid"]},
    {"query": "aayein", "mood_tag": "shock_twist", "keywords": ["what", "confused", "shock", "wait", "huh", "wtf"]},
    {"query": "are baap re", "mood_tag": "shock_twist", "keywords": ["omg", "crazy", "insane", "wow", "massive"]},
    {"query": "khatam tata bye bye", "mood_tag": "roast_fail", "keywords": ["over", "end", "bye", "fail", "finished", "gone"]},
    {"query": "iss sajjan ko kya takleef hai", "mood_tag": "roast_fail", "keywords": ["problem", "complaint", "angry", "annoyed", "roast"]},
    {"query": "abe sale", "mood_tag": "roast_fail", "keywords": ["roast", "bro", "mistake", "oof"]},
    {"query": "control uday", "mood_tag": "hype_anger", "keywords": ["control", "calm", "anger", "intense", "uday"]},
    {"query": "kgf", "mood_tag": "hype_anger", "keywords": ["boss", "entry", "hype", "sigma", "action", "power"]},
)


class _MyInstantsParser(HTMLParser):
    """Parse MyInstants sound cards cleanly from public HTML pages."""

    def __init__(self, base_url: str = MYINSTANTS_BASE_URL) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url.rstrip("/")
        self.items: list[dict[str, Any]] = []
        self._in_instant = False
        self._div_depth = 0
        self._in_link = False
        self._cur: dict[str, Any] = {}
        self._link_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        cls = attr_map.get("class", "")
        if tag == "div":
            classes = set(cls.split())
            if not self._in_instant and "instant" in classes:
                self._in_instant = True
                self._div_depth = 1
                self._cur = {"title": "", "slug": "", "mp3_url": "", "page_url": ""}
                return
            if self._in_instant:
                self._div_depth += 1

        if not self._in_instant:
            return

        if tag == "button":
            onclick = attr_map.get("onclick", "")
            m = re.search(r"play\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"][^'\"]*['\"]\s*,\s*['\"]([^'\"]*)['\"]\s*\)", onclick)
            if m:
                mp3_rel = m.group(1).strip()
                slug = m.group(2).strip()
                self._cur["mp3_url"] = urllib.parse.urljoin(self.base_url + "/", mp3_rel)
                if slug:
                    self._cur["slug"] = slug
        elif tag == "a" and "instant-link" in cls.split():
            self._in_link = True
            self._link_buf = []
            href = attr_map.get("href", "").strip()
            if href:
                self._cur["page_url"] = urllib.parse.urljoin(self.base_url + "/", href)
                if not self._cur.get("slug"):
                    slug_part = href.strip("/").split("/")[-1]
                    self._cur["slug"] = slug_part

    def handle_data(self, data: str) -> None:
        if self._in_instant and self._in_link:
            self._link_buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if not self._in_instant:
            return
        if tag == "a" and self._in_link:
            self._in_link = False
            title = " ".join("".join(self._link_buf).split())
            if title:
                self._cur["title"] = title
        elif tag == "div":
            self._div_depth -= 1
            if self._div_depth <= 0:
                self._in_instant = False
                if self._cur.get("mp3_url"):
                    if not self._cur.get("slug"):
                        self._cur["slug"] = Path(urllib.parse.urlparse(self._cur["mp3_url"]).path).stem
                    if not self._cur.get("title"):
                        self._cur["title"] = self._cur["slug"].replace("-", " ").title()
                    self.items.append(dict(self._cur))
                self._cur = {}


def parse_myinstants_html(html_text: str, *, base_url: str = MYINSTANTS_BASE_URL) -> list[dict[str, Any]]:
    """Extract normalized MyInstants sound entries (title, slug, mp3_url, page_url) from HTML."""
    parser = _MyInstantsParser(base_url=base_url)
    parser.feed(html_text or "")
    parser.close()
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for it in parser.items:
        mp3 = str(it.get("mp3_url") or "")
        if not mp3 or mp3 in seen:
            continue
        seen.add(mp3)
        out.append(it)
    return out


def search_myinstants_sounds(query: str, limit: int = 12, *, timeout_s: float = 10.0) -> list[dict[str, Any]]:
    """Search MyInstants public soundboard without API keys (returns [] offline)."""
    q = (query or "").strip()
    if not q:
        return []
    url = MYINSTANTS_SEARCH_URL + urllib.parse.quote_plus(q)
    try:
        html = _http_get_bytes(url, timeout_s=timeout_s).decode("utf-8", "ignore")
        return parse_myinstants_html(html)[: max(1, int(limit))]
    except Exception:
        return []


def fetch_myinstants_india_trending(limit: int = 25, *, timeout_s: float = 10.0) -> list[dict[str, Any]]:
    """Fetch trending Indian sounds from MyInstants India index (returns [] offline)."""
    try:
        html = _http_get_bytes(MYINSTANTS_INDIA_URL, timeout_s=timeout_s).decode("utf-8", "ignore")
        return parse_myinstants_html(html)[: max(1, int(limit))]
    except Exception:
        return []


def _wav_stats(wav_path: Path) -> tuple[float, float]:
    """Return (duration_s, normalized_peak_0_to_1) using pure stdlib wave."""
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate() or 48000
        raw = wf.readframes(frames)
    dur = frames / float(rate)
    if not raw:
        return 0.0, 0.0
    samples = array.array("h")
    samples.frombytes(raw)
    peak = max(abs(min(samples)), abs(max(samples))) / 32768.0 if samples else 0.0
    return round(dur, 4), float(peak)


def _download_and_normalize_bollywood_audio(
    mp3_url: str,
    dst_wav: Path,
    *,
    max_duration_s: float = 4.5,
    target_peak_db: float = -3.0,
    timeout_s: float = 12.0,
) -> dict[str, Any] | None:
    """Download MP3 to D:\\LeafRayData\\temp, silence-trim, cap at 4.5s, peak-normalize -3 dBFS."""
    blob = _http_get_bytes(mp3_url, timeout_s=timeout_s)
    if len(blob) < 512:
        return None
    ffmpeg = resolve_ffmpeg()
    temp_root = resolve_data_root() / "temp"
    temp_root.mkdir(parents=True, exist_ok=True)
    dst_wav.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="lr_bolly_", dir=str(temp_root)) as td:
        td_p = Path(td)
        src_mp3 = td_p / "src.mp3"
        trimmed_wav = td_p / "trimmed.wav"
        src_mp3.write_bytes(blob)

        # Pass 1: silenceremove + 4.5s cap + 48kHz PCM16 stereo
        af_trim = (
            "silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB:"
            "stop_periods=-1:stop_duration=0.05:stop_threshold=-45dB"
        )
        subprocess.run(
            [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(src_mp3), "-vn",
                "-af", af_trim,
                "-t", f"{float(max_duration_s):.2f}",
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                str(trimmed_wav),
            ],
            check=True,
            **SAFE_SUBPROCESS_KWARGS,
        )
        if not trimmed_wav.is_file() or trimmed_wav.stat().st_size < 16000:
            return None

        dur_s, raw_peak = _wav_stats(trimmed_wav)
        if dur_s < 0.30 or raw_peak < 0.005:
            return None

        # Detect max_volume via FFmpeg volumedetect & normalize cleanly to -3 dBFS
        vol_proc = subprocess.run(
            [
                ffmpeg, "-hide_banner", "-i", str(trimmed_wav),
                "-af", "volumedetect", "-f", "null", "NUL" if os.name == "nt" else "/dev/null",
            ],
            capture_output=True, text=True, **SAFE_SUBPROCESS_KWARGS,
        )
        m_vol = re.search(r"max_volume:\s*([-+]?\d+(?:\.\d+)?)\s*dB", vol_proc.stderr or "")
        max_db = float(m_vol.group(1)) if m_vol else -6.0
        gain_db = max(-24.0, min(28.0, float(target_peak_db) - max_db))
        fade_out_st = max(0.05, dur_s - 0.025)

        tmp_out = dst_wav.parent / f".{dst_wav.stem}.{os.getpid()}.wav"
        subprocess.run(
            [
                ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                "-i", str(trimmed_wav),
                "-af", f"volume={gain_db:.2f}dB,afade=t=in:st=0:d=0.005,afade=t=out:st={fade_out_st:.3f}:d=0.025",
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                str(tmp_out),
            ],
            check=True,
            **SAFE_SUBPROCESS_KWARGS,
        )
        tmp_out.replace(dst_wav)

    final_dur, final_peak = _wav_stats(dst_wav)
    if final_dur < 0.30 or final_peak < 0.05:
        try:
            dst_wav.unlink(missing_ok=True)
        except Exception:
            pass
        return None
    return {
        "duration_s": final_dur,
        "peak": round(final_peak, 4),
        "sha256": sha256_file(dst_wav),
        "size_bytes": dst_wav.stat().st_size,
    }


def _bollywood_catalog_paths(assets_root: Path | str | None = None) -> tuple[Path, Path, Path, Path]:
    root = resolve_assets_root(assets_root)
    bdir = root / "bollywood_memes_cache"
    adir = bdir / "audio"
    vdir = bdir / "visuals"
    adir.mkdir(parents=True, exist_ok=True)
    vdir.mkdir(parents=True, exist_ok=True)
    return root, bdir, adir, vdir


def _load_bollywood_catalog_json(bdir: Path) -> dict[str, Any]:
    cpath = bdir / "bollywood_catalog.json"
    if cpath.is_file():
        try:
            data = json.loads(cpath.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("sounds", [])
                data.setdefault("visuals", [])
                return data
        except Exception:
            pass
    return {"schema_version": 1, "sounds": [], "visuals": []}


def _save_bollywood_catalog_json(root: Path, bdir: Path, payload: dict[str, Any]) -> None:
    cpath = bdir / "bollywood_catalog.json"
    payload["updated_at_epoch"] = int(time.time())
    tmp = bdir / f".bollywood_catalog.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(cpath)

    cat = load_asset_catalog(root)
    cat["bollywood_sounds"] = [s for s in payload.get("sounds", []) if Path(str(s.get("path", ""))).is_file()]
    cat["bollywood_visuals"] = [v for v in payload.get("visuals", []) if Path(str(v.get("path", ""))).is_file()]
    save_asset_catalog(cat, root)


def download_bollywood_sound_by_query(
    query: str,
    mood_tag: str = "general",
    *,
    keywords: list[str] | None = None,
    assets_root: Path | str | None = None,
    timeout_s: float = 12.0,
) -> dict[str, Any] | None:
    """Search MyInstants for ``query``, normalize to 48 kHz WAV under D:\\, and index."""
    q = (query or "").strip()
    if not q:
        return None
    root, bdir, adir, _ = _bollywood_catalog_paths(assets_root)
    catalog = _load_bollywood_catalog_json(bdir)
    by_id = {s["asset_id"]: s for s in catalog["sounds"] if isinstance(s, dict) and s.get("asset_id")}

    safe_slug = re.sub(r"[^a-z0-9]+", "_", q.lower()).strip("_")[:42] or "sound"
    # Return existing cached match if file already present
    for item in by_id.values():
        if item.get("query", "").lower() == q.lower() and Path(str(item.get("path", ""))).is_file():
            return item

    candidates = search_myinstants_sounds(q, limit=10, timeout_s=timeout_s)
    if not candidates:
        return None

    q_words = {w for w in re.findall(r"[a-z0-9]+", q.lower()) if len(w) > 1}
    bad_words = ("behenchod", "madarchod", "chutiya", "bhosdike", "gaali", "earrape")
    existing_shas = {s.get("sha256") for s in by_id.values() if Path(str(s.get("path", ""))).is_file()}

    def _cand_score(c: dict[str, Any]) -> tuple[int, int, int]:
        t_low = str(c.get("title") or "").lower()
        t_words = set(re.findall(r"[a-z0-9]+", t_low))
        overlap = len(q_words & t_words)
        has_bad = 1 if any(bw in t_low for bw in bad_words) else 0
        exact_sub = 1 if q.lower() in t_low else 0
        return (has_bad, -exact_sub, -overlap)

    candidates.sort(key=_cand_score)

    for cand in candidates:
        slug_id = re.sub(r"[^a-z0-9]+", "_", (cand.get("slug") or safe_slug).lower()).strip("_")[:40]
        asset_id = f"bolly_{safe_slug}_{slug_id[:12]}"
        dst_wav = adir / f"{asset_id}.wav"
        try:
            meta = _download_and_normalize_bollywood_audio(
                cand["mp3_url"], dst_wav, max_duration_s=4.5, target_peak_db=-3.0, timeout_s=timeout_s,
            )
        except Exception:
            meta = None
        if meta is None:
            continue
        if meta["sha256"] in existing_shas and len(candidates) > 1:
            try:
                dst_wav.unlink(missing_ok=True)
            except Exception:
                pass
            continue
        # Deduplicate by SHA-256 against already-cached sounds
        existing_same_sha = next((s for s in by_id.values() if s.get("sha256") == meta["sha256"] and Path(str(s.get("path", ""))).is_file()), None)
        if existing_same_sha is not None and dst_wav != Path(existing_same_sha["path"]):
            try:
                dst_wav.unlink(missing_ok=True)
            except Exception:
                pass
            dst_wav = Path(existing_same_sha["path"])
        entry = {
            "asset_id": asset_id,
            "title": cand.get("title") or q.title(),
            "query": q,
            "slug": cand.get("slug", ""),
            "page_url": cand.get("page_url", ""),
            "mp3_url": cand.get("mp3_url", ""),
            "mood_tag": mood_tag,
            "keywords": list(keywords or [w for w in safe_slug.split("_") if len(w) > 2]),
            "path": str(dst_wav),
            "duration_s": meta["duration_s"],
            "peak": meta["peak"],
            "sha256": meta["sha256"],
            "size_bytes": meta["size_bytes"],
            "sample_rate": 48000,
            "channels": 2,
            "styles": ["indian_desi", "bollywood", "global"],
            "style": "indian_desi",
            "license_tier": "CREATOR_MEME",
            "source": "bollywood_myinstants",
        }
        by_id[asset_id] = entry
        catalog["sounds"] = list(by_id.values())
        _save_bollywood_catalog_json(root, bdir, catalog)
        return entry
    return None


def sync_bollywood_meme_pack(
    data_root: Path | str | None = None,
    *,
    assets_root: Path | str | None = None,
    include_visuals: bool = True,
    max_visuals: int = 10,
    timeout_s: float = 12.0,
) -> dict[str, Any]:
    """Download, silence-trim, and cache starter Bollywood sounds & visual templates onto D:\\."""
    eff_assets = Path(assets_root) if assets_root is not None else (Path(data_root) / "assets" if data_root is not None else None)
    root, bdir, _, vdir = _bollywood_catalog_paths(eff_assets)
    catalog = _load_bollywood_catalog_json(bdir)
    sounds_by_id = {s["asset_id"]: s for s in catalog["sounds"] if isinstance(s, dict) and s.get("asset_id")}
    visuals_by_id = {v["asset_id"]: v for v in catalog["visuals"] if isinstance(v, dict) and v.get("asset_id")}

    downloaded_sounds = 0
    errors: list[str] = []

    for spec in CURATED_BOLLYWOOD_PACK:
        q = str(spec["query"])
        already = any(
            s.get("query", "").lower() == q.lower() and Path(str(s.get("path", ""))).is_file()
            for s in sounds_by_id.values()
        )
        if already:
            continue
        res = download_bollywood_sound_by_query(
            q,
            mood_tag=str(spec["mood_tag"]),
            keywords=list(spec.get("keywords") or []),
            assets_root=root,
            timeout_s=timeout_s,
        )
        if res is not None:
            sounds_by_id[res["asset_id"]] = res
            downloaded_sounds += 1
        else:
            errors.append(f"sound:{q}")

    # Reload catalog after sound downloads
    catalog = _load_bollywood_catalog_json(bdir)
    for s in catalog["sounds"]:
        sounds_by_id[s["asset_id"]] = s

    # Fetch & cache Indian/Bollywood visual meme templates from rising-entropy/Indian-Meme-Templates
    downloaded_visuals = 0
    if include_visuals:
        try:
            raw_templates = _http_get_json(INDIAN_TEMPLATES_INDEX_URL, timeout_s=timeout_s)
            if isinstance(raw_templates, list):
                # Prioritize Bollywood & Hera Pheri / CID entries first
                prioritized = sorted(
                    raw_templates,
                    key=lambda t: (
                        0 if any(k in f"{t.get('name', '')} {t.get('description', '')}".lower()
                                 for k in ("paisa", "hera pheri", "bollywood", "cid", "gadbad", "family man", "shahrukh", "hritik", "aspirant"))
                        else 1,
                        int(t.get("id") or 999),
                    ),
                )
                for tpl in prioritized:
                    tid = str(tpl.get("id") or "")
                    name = str(tpl.get("name") or f"indian_tpl_{tid}")
                    url = str(tpl.get("template") or "")
                    if not url:
                        continue
                    ext = Path(urllib.parse.urlparse(url).path).suffix.lower()
                    if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
                        continue
                    asset_id = f"bolly_vis_{tid}_{re.sub(r'[^a-z0-9]+', '_', name.lower()).strip('_')[:28]}"
                    prev = visuals_by_id.get(asset_id, {})
                    if prev.get("path") and Path(str(prev["path"])).is_file():
                        continue
                    if downloaded_visuals >= max_visuals:
                        continue
                    try:
                        blob = _http_get_bytes(url, timeout_s=timeout_s)
                        if len(blob) < 512:
                            continue
                        dst, digest = _cache_media_bytes(vdir, asset_id, ext, blob)
                        tags, _ = infer_meme_tags(f"{name} {tpl.get('description', '')}")
                        visuals_by_id[asset_id] = {
                            "asset_id": asset_id,
                            "name": name,
                            "description": str(tpl.get("description") or ""),
                            "url": url,
                            "path": str(dst),
                            "sha256": digest,
                            "size_bytes": len(blob),
                            "tags": tags,
                            "styles": ["indian_desi", "bollywood", "global"],
                            "style": "indian_desi",
                            "license_tier": "CREATOR_MEME",
                            "source": "bollywood_visuals",
                        }
                        downloaded_visuals += 1
                    except Exception:
                        continue
        except Exception as exc:
            errors.append(f"indian_templates:{type(exc).__name__}")

    catalog["sounds"] = [s for s in sounds_by_id.values() if Path(str(s.get("path", ""))).is_file()]
    catalog["visuals"] = [v for v in visuals_by_id.values() if Path(str(v.get("path", ""))).is_file()]
    _save_bollywood_catalog_json(root, bdir, catalog)

    return {
        "sounds_count": len(catalog["sounds"]),
        "visuals_count": len(catalog["visuals"]),
        "downloaded_sounds": downloaded_sounds,
        "downloaded_visuals": downloaded_visuals,
        "errors": errors,
        "cache_dir": str(bdir),
    }


def load_bollywood_sounds(assets_root: Path | str | None = None) -> list[dict[str, Any]]:
    _, bdir, _, _ = _bollywood_catalog_paths(assets_root)
    cat = _load_bollywood_catalog_json(bdir)
    return [s for s in cat.get("sounds", []) if Path(str(s.get("path", ""))).is_file()]


def load_bollywood_visuals(assets_root: Path | str | None = None) -> list[dict[str, Any]]:
    _, bdir, _, _ = _bollywood_catalog_paths(assets_root)
    cat = _load_bollywood_catalog_json(bdir)
    return [v for v in cat.get("visuals", []) if Path(str(v.get("path", ""))).is_file()]
