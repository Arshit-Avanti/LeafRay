"""Crisp Liquid Sky SVG vector iconography and luminous glass-prism LeafRay emblem."""

from functools import lru_cache

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_ICON_PATHS: dict[str, str] = {
    "home": '<path d="M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5.5v-6h-5v6H4a1 1 0 0 1-1-1z"/>',
    "vertical": '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M10.5 10l4 2-4 2z" fill="currentColor" stroke="none"/>',
    "landscape": '<rect x="2.5" y="5.5" width="19" height="13" rx="2.5"/><path d="M10.5 10l4 2-4 2z" fill="currentColor" stroke="none"/>',
    "sparkles": '<path d="M12 3l2 4.6L18.5 9.5 14 11.4 12 16l-2-4.6L5.5 9.5 10 7.6z"/><path d="M19 3v3M20.5 4.5h-3M5 17v3M6.5 18.5h-3"/>',
    "media": '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M10 9.5l5 2.5-5 2.5z" fill="currentColor" stroke="none"/>',
    "analysis": '<path d="M3 12h3l2.5-6 3.5 12 2.5-6h6.5"/>',
    "timeline": '<rect x="3" y="5" width="10" height="4" rx="1.5"/><rect x="8" y="11" width="13" height="4" rx="1.5"/><rect x="3" y="17" width="8" height="3" rx="1.5"/><path d="M13 3v18"/>',
    "styles": '<rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="8" rx="2"/><rect x="3" y="13" width="8" height="8" rx="2"/><circle cx="17" cy="17" r="4"/>',
    "activity": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-1.8-.3 1.6 1.6 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.2a1.6 1.6 0 0 0-1-1.5 1.6 1.6 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.6 1.6 0 0 0 .3-1.8 1.6 1.6 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.2a1.6 1.6 0 0 0 1.5-1 1.6 1.6 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.6 1.6 0 0 0 1.8.3h.1a1.6 1.6 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.2a1.6 1.6 0 0 0 1 1.5 1.6 1.6 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0-.3 1.8v.1a1.6 1.6 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.2a1.6 1.6 0 0 0-1.4 1z"/>',
    "engine": '<rect x="6" y="6" width="12" height="12" rx="2.5"/><rect x="9.5" y="9.5" width="5" height="5" rx="0.8"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    "play": '<path d="M7 5.5v13l11-6.5z" fill="currentColor" stroke="none"/>',
    "pause": '<rect x="6.5" y="5" width="4" height="14" rx="1.2" fill="currentColor" stroke="none"/><rect x="13.5" y="5" width="4" height="14" rx="1.2" fill="currentColor" stroke="none"/>',
    "volume": '<path d="M11 5L6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 6a9 9 0 0 1 0 12"/>',
    "mute": '<path d="M11 5L6 9H3v6h3l5 4z"/><path d="M16 9l5 6M21 9l-5 6"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "upload": '<path d="M12 16V4"/><path d="M7.5 8.5L12 4l4.5 4.5"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>',
    "outputs": '<path d="M12 3v11"/><path d="M8 10l4 4 4-4"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>',
    "shield": '<path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6z"/><path d="M9.5 12l2 2 3.5-3.5"/>',
    "refresh": '<path d="M20 6v5h-5"/><path d="M4 18v-5h5"/><path d="M5.5 9A7.5 7.5 0 0 1 19 8M18.5 15A7.5 7.5 0 0 1 5 16"/>',
    "arrow_right": '<path d="M5 12h14"/><path d="M13 6l6 6-6 6"/>',
}

BRAND_MARK_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 36 36">
  <defs>
    <linearGradient id="obsidianTile" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#2E3746"/>
      <stop offset="45%" stop-color="#151B24"/>
      <stop offset="100%" stop-color="#090D13"/>
    </linearGradient>
    <radialGradient id="skyCore" cx="52%" cy="48%" r="52%">
      <stop offset="0%" stop-color="#38BDF8" stop-opacity="0.92"/>
      <stop offset="60%" stop-color="#0284C7" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#0284C7" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="leafInner" x1="15%" y1="15%" x2="90%" y2="90%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.98"/>
      <stop offset="100%" stop-color="#93D9FF" stop-opacity="0.92"/>
    </linearGradient>
  </defs>
  <rect x="1.5" y="1.5" width="33" height="33" rx="10" fill="url(#obsidianTile)"/>
  <circle cx="18" cy="18" r="14" fill="url(#skyCore)"/>
  <rect x="2.2" y="2.2" width="31.6" height="31.6" rx="9.3" fill="none" stroke="#FFFFFF" stroke-opacity="0.34" stroke-width="1"/>
  <path d="M11 24.5 C11 14.5, 16.5 10, 25 10 C25 18.5, 20.5 24.5, 11 24.5 Z" fill="url(#leafInner)"/>
  <path d="M11 24.5 L21 14" stroke="#0EA5E9" stroke-width="1.8" stroke-linecap="round"/>
</svg>"""


@lru_cache(maxsize=128)
def render_svg_pixmap(svg_markup: str, size: int = 20, dpr: int = 2) -> QPixmap:
    px = QPixmap(size * dpr, size * dpr)
    px.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg_markup.encode("utf-8")))
    painter = QPainter(px)
    renderer.render(painter)
    painter.end()
    px.setDevicePixelRatio(dpr)
    return px


@lru_cache(maxsize=128)
def svg_icon(name: str, color: str = "#475569", size: int = 18) -> QIcon:
    body = _ICON_PATHS.get(name, _ICON_PATHS["sparkles"])
    markup = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.85" '
        f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    )
    return QIcon(render_svg_pixmap(markup, size=size, dpr=2))


def brand_pixmap(size: int = 30) -> QPixmap:
    return render_svg_pixmap(BRAND_MARK_SVG, size=size, dpr=2)
