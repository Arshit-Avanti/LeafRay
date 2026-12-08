"""Offscreen volumetric blue atmospheric lighting and perspective-projected 3D creative props."""

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
    QTransform,
)
from PySide6.QtWidgets import QGraphicsBlurEffect, QGraphicsPixmapItem, QGraphicsScene


def _blur_pixmap(src: QPixmap, radius: float) -> QPixmap:
    """Apply smooth Qt C++ Gaussian blur to a QPixmap offscreen."""
    if radius <= 0.1 or src.isNull():
        return src
    scene = QGraphicsScene()
    item = QGraphicsPixmapItem(src)
    eff = QGraphicsBlurEffect()
    eff.setBlurRadius(radius)
    eff.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
    item.setGraphicsEffect(eff)
    scene.addItem(item)

    out = QPixmap(src.size())
    out.fill(Qt.GlobalColor.transparent)
    out.setDevicePixelRatio(src.devicePixelRatio())
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    target = QRectF(0, 0, src.width() / src.devicePixelRatio(), src.height() / src.devicePixelRatio())
    scene.render(painter, target, target)
    painter.end()
    return out


@lru_cache(maxsize=48)
def render_atmospheric_blue_panel(
    width: int,
    height: int,
    *,
    radius: int = 30,
    dpr: int = 2,
    variant: str = "hero",
) -> QPixmap:
    """Render volumetric sky-blue/cyan diagonal-ray atmospheric backdrop matching the Maily hero."""
    w = max(64, int(width))
    h = max(48, int(height))

    raw = QPixmap(w * dpr, h * dpr)
    raw.fill(Qt.GlobalColor.transparent)
    raw.setDevicePixelRatio(dpr)

    p = QPainter(raw)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # 1. Saturated ocean/sky base gradient (left cyan-ice -> center azure -> right ocean blue)
    base = QLinearGradient(0, 0, w, h)
    if variant == "footer":
        base.setColorAt(0.0, QColor("#74D2FF"))
        base.setColorAt(0.45, QColor("#299EF9"))
        base.setColorAt(1.0, QColor("#127BEC"))
    elif variant == "card":
        base.setColorAt(0.0, QColor("#61CAFF"))
        base.setColorAt(0.50, QColor("#2CA0F8"))
        base.setColorAt(1.0, QColor("#1985F0"))
    else:
        base.setColorAt(0.0, QColor("#69D0FF"))
        base.setColorAt(0.35, QColor("#37A6FA"))
        base.setColorAt(0.72, QColor("#1E8AF2"))
        base.setColorAt(1.0, QColor("#57C8FF"))
    p.fillRect(QRectF(0, 0, w, h), base)

    # 2. Saturated cobalt depth pockets for contrast against white rays
    p.setPen(Qt.PenStyle.NoPen)
    cobalt = QRadialGradient(w * 0.68, h * 0.44, max(w, h) * 0.48)
    cobalt.setColorAt(0.0, QColor(9, 104, 224, 170))
    cobalt.setColorAt(0.58, QColor(20, 128, 240, 80))
    cobalt.setColorAt(1.0, QColor(20, 128, 240, 0))
    p.fillRect(QRectF(0, 0, w, h), QBrush(cobalt))

    cobalt_tr = QRadialGradient(w * 0.28, h * 0.14, max(w, h) * 0.42)
    cobalt_tr.setColorAt(0.0, QColor(14, 118, 232, 130))
    cobalt_tr.setColorAt(1.0, QColor(14, 118, 232, 0))
    p.fillRect(QRectF(0, 0, w, h), QBrush(cobalt_tr))

    # 3. Diagonal volumetric sunlit white/ice shafts (blurred right afterward)
    p.save()
    p.translate(w * 0.5, h * 0.5)
    p.rotate(-25.0)
    beam1 = QLinearGradient(-w * 0.5, -h * 0.8, w * 0.1, h * 0.8)
    beam1.setColorAt(0.0, QColor(255, 255, 255, 165))
    beam1.setColorAt(0.55, QColor(224, 246, 255, 145))
    beam1.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.setBrush(beam1)
    p.drawRoundedRect(QRectF(-w * 0.46, -h * 0.85, w * 0.28, h * 1.75), 60, 60)

    beam2 = QRadialGradient(-w * 0.02, -h * 0.04, max(w, h) * 0.42)
    beam2.setColorAt(0.0, QColor(255, 255, 255, 160))
    beam2.setColorAt(0.48, QColor(196, 239, 255, 125))
    beam2.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.setBrush(beam2)
    p.drawEllipse(QRectF(-w * 0.28, -h * 0.44, w * 0.58, h * 0.92))

    beam3 = QLinearGradient(w * 0.15, -h * 0.8, w * 0.45, h * 0.8)
    beam3.setColorAt(0.0, QColor(235, 249, 255, 135))
    beam3.setColorAt(1.0, QColor(235, 249, 255, 0))
    p.setBrush(beam3)
    p.drawRoundedRect(QRectF(w * 0.14, -h * 0.8, w * 0.22, h * 1.6), 50, 50)
    p.restore()
    p.end()

    # Smooth atmospheric diffusion via Qt Gaussian blur
    blur_rad = max(24.0, min(72.0, min(w, h) * 0.16)) * dpr
    diffused = _blur_pixmap(raw, blur_rad)

    # Clip strictly to rounded silhouette with crisp inner top specular rim
    out = QPixmap(w * dpr, h * dpr)
    out.fill(Qt.GlobalColor.transparent)
    out.setDevicePixelRatio(dpr)
    cp = QPainter(out)
    cp.setRenderHint(QPainter.RenderHint.Antialiasing)
    cp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    rect = QRectF(0.0, 0.0, w, h)
    clip = QPainterPath()
    if variant == "footer":
        clip.addRoundedRect(QRectF(0, 0, w, h + radius), radius, radius)
    else:
        clip.addRoundedRect(rect, radius, radius)
    cp.setClipPath(clip)
    cp.drawPixmap(0, 0, diffused)

    # Soft bottom & top luminous veil
    if variant == "hero":
        top_rim = QLinearGradient(0, 0, 0, 22)
        top_rim.setColorAt(0.0, QColor(255, 255, 255, 70))
        top_rim.setColorAt(1.0, QColor(255, 255, 255, 0))
        cp.fillRect(QRectF(0, 0, w, 22), top_rim)

    cp.setClipping(False)
    if variant != "footer":
        cp.setPen(QPen(QColor(255, 255, 255, 115), 1.0))
        cp.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    cp.end()
    return out


def _draw_frosted_3d_card_flat(
    painter: QPainter,
    w: float,
    h: float,
    *,
    kind: str,
) -> None:
    """Paint crisp flat face of a dimensional porcelain/acrylic video prop before 3D quad warp."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(4, 4, w - 8, h - 8)

    # Subtle 3D thickness slab edge offset underneath
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#C6D6E8"))
    painter.drawRoundedRect(rect.translated(0, 5.5), 18, 18)

    # Porcelain-white top shell with directional light falloff
    shell = QLinearGradient(0, 0, w, h)
    shell.setColorAt(0.0, QColor("#FFFFFF"))
    shell.setColorAt(0.55, QColor("#F5F9FF"))
    shell.setColorAt(1.0, QColor("#DCE8F6"))
    painter.setBrush(shell)
    painter.setPen(QPen(QColor(255, 255, 255, 235), 1.6))
    painter.drawRoundedRect(rect, 18, 18)

    # Folded/recessed paper-acrylic seam line or media window
    inner = rect.adjusted(13, 13, -13, -13)
    if kind in ("tl_frame", "br_cinema", "card_edit"):
        win = QLinearGradient(inner.left(), inner.top(), inner.right(), inner.bottom())
        win.setColorAt(0.0, QColor("#E2F2FF"))
        win.setColorAt(0.55, QColor("#8BD4FF"))
        win.setColorAt(1.0, QColor("#299DF8"))
        painter.setBrush(win)
        painter.setPen(QPen(QColor(255, 255, 255, 210), 1.2))
        screen = QRectF(inner.left(), inner.top(), inner.width(), inner.height() * 0.72)
        painter.drawRoundedRect(screen, 11, 11)

        # Diagonal glass reflection inside cinema window
        painter.setPen(Qt.PenStyle.NoPen)
        sheen = QPolygonF([
            QPointF(screen.left() + 8, screen.top()),
            QPointF(screen.left() + screen.width() * 0.45, screen.top()),
            QPointF(screen.left() + 14, screen.bottom()),
            QPointF(screen.left(), screen.bottom()),
        ])
        painter.setBrush(QColor(255, 255, 255, 65))
        painter.drawPolygon(sheen)

        # Elevated glossy Play disc
        cx, cy = screen.center().x(), screen.center().y()
        painter.setBrush(QColor(255, 255, 255, 240))
        painter.drawEllipse(QPointF(cx, cy), 17, 17)
        tri = QPainterPath()
        tri.moveTo(cx - 4.5, cy - 7)
        tri.lineTo(cx + 8, cy)
        tri.lineTo(cx - 4.5, cy + 7)
        tri.closeSubpath()
        painter.setBrush(QColor("#111827"))
        painter.drawPath(tri)

        # Lower timeline scrub bar
        bar_y = screen.bottom() + 9
        painter.setBrush(QColor("#D2E2F4"))
        painter.drawRoundedRect(QRectF(inner.left(), bar_y, inner.width(), 7), 3.5, 3.5)
        painter.setBrush(QColor("#1E8EF5"))
        painter.drawRoundedRect(QRectF(inner.left(), bar_y, inner.width() * 0.56, 7), 3.5, 3.5)

    elif kind in ("tr_vertical", "card_gen"):
        # Portrait reel & story clip planes
        screen = QLinearGradient(inner.left(), inner.top(), inner.right(), inner.bottom())
        screen.setColorAt(0.0, QColor("#BAE6FD"))
        screen.setColorAt(1.0, QColor("#1D90F5"))
        painter.setBrush(screen)
        painter.setPen(QPen(QColor("#FFFFFF"), 1.2))
        painter.drawRoundedRect(inner, 11, 11)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 228))
        cx, cy = inner.center().x(), inner.center().y() - 6
        painter.drawEllipse(QPointF(cx, cy), 14, 14)
        tri = QPainterPath()
        tri.moveTo(cx - 3.5, cy - 5.5)
        tri.lineTo(cx + 6.5, cy)
        tri.lineTo(cx - 3.5, cy + 5.5)
        tri.closeSubpath()
        painter.setBrush(QColor("#0F172A"))
        painter.drawPath(tri)

        painter.setBrush(QColor(255, 255, 255, 200))
        painter.drawRoundedRect(QRectF(inner.left() + 8, inner.bottom() - 24, inner.width() * 0.65, 6), 3, 3)
        painter.setBrush(QColor(255, 255, 255, 130))
        painter.drawRoundedRect(QRectF(inner.left() + 8, inner.bottom() - 14, inner.width() * 0.42, 5), 2.5, 2.5)

    elif kind in ("bl_wave", "card_projects"):
        # Stacked timeline waveform & clip slate
        painter.setPen(Qt.PenStyle.NoPen)
        heights = [16, 28, 40, 22, 46, 32, 18, 38, 24, 14]
        bw = max(5.0, (inner.width() - (len(heights) - 1) * 5) / len(heights))
        cy = inner.top() + inner.height() * 0.42
        for idx, bh in enumerate(heights):
            bx = inner.left() + idx * (bw + 5)
            bar_grad = QLinearGradient(bx, cy - bh / 2, bx, cy + bh / 2)
            bar_grad.setColorAt(0.0, QColor("#38BDF8"))
            bar_grad.setColorAt(1.0, QColor("#0284C7"))
            painter.setBrush(bar_grad)
            painter.drawRoundedRect(QRectF(bx, cy - bh / 2, bw, bh), bw / 2, bw / 2)

        painter.setBrush(QColor("#DCE8F5"))
        painter.drawRoundedRect(QRectF(inner.left(), inner.bottom() - 22, inner.width(), 9), 4.5, 4.5)
        painter.setBrush(QColor("#111827"))
        painter.drawRoundedRect(QRectF(inner.left(), inner.bottom() - 22, inner.width() * 0.48, 9), 4.5, 4.5)

    else:
        # Compact glowing play prism
        painter.setPen(Qt.PenStyle.NoPen)
        cx, cy = rect.center().x(), rect.center().y()
        painter.setBrush(QColor("#1E8EF5"))
        painter.drawEllipse(QPointF(cx, cy), 14, 14)
        tri = QPainterPath()
        tri.moveTo(cx - 3.5, cy - 5.5)
        tri.lineTo(cx + 6.5, cy)
        tri.lineTo(cx - 3.5, cy + 5.5)
        tri.closeSubpath()
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawPath(tri)


@lru_cache(maxsize=32)
def render_3d_prop_pixmap(
    kind: str,
    width: int,
    height: int,
    *,
    quad_skew: tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]],
    shadow_blur: float = 22.0,
    dof_blur: float = 0.0,
    dpr: int = 2,
) -> QPixmap:
    """Render a perspective-warped 3D creative prop with soft contact shadow and optional DOF blur."""
    pad = int(shadow_blur + 18)
    cw, ch = width + pad * 2, height + pad * 2

    flat = QPixmap(width * dpr, height * dpr)
    flat.fill(Qt.GlobalColor.transparent)
    flat.setDevicePixelRatio(dpr)
    fp = QPainter(flat)
    _draw_frosted_3d_card_flat(fp, float(width), float(height), kind=kind)
    fp.end()

    # Perspective quad mapping (src corners -> skewed normalized target coordinates)
    src_poly = QPolygonF([
        QPointF(0, 0),
        QPointF(width, 0),
        QPointF(width, height),
        QPointF(0, height),
    ])
    dst_poly = QPolygonF([
        QPointF(pad + quad_skew[0][0] * width, pad + quad_skew[0][1] * height),
        QPointF(pad + quad_skew[1][0] * width, pad + quad_skew[1][1] * height),
        QPointF(pad + quad_skew[2][0] * width, pad + quad_skew[2][1] * height),
        QPointF(pad + quad_skew[3][0] * width, pad + quad_skew[3][1] * height),
    ])
    xform = QTransform()
    QTransform.quadToQuad(src_poly, dst_poly, xform)

    # Render drop shadow silhouette
    sh_raw = QPixmap(cw * dpr, ch * dpr)
    sh_raw.fill(Qt.GlobalColor.transparent)
    sh_raw.setDevicePixelRatio(dpr)
    sp = QPainter(sh_raw)
    sp.setRenderHint(QPainter.RenderHint.Antialiasing)
    sp.setPen(Qt.PenStyle.NoPen)
    sp.setBrush(QColor(8, 35, 76, 72))
    sp.drawPolygon(dst_poly.translated(0, 11))
    sp.end()
    shadow = _blur_pixmap(sh_raw, shadow_blur * dpr * 0.72)

    # Render perspective-warped prop
    warped = QPixmap(cw * dpr, ch * dpr)
    warped.fill(Qt.GlobalColor.transparent)
    warped.setDevicePixelRatio(dpr)
    wp = QPainter(warped)
    wp.setRenderHint(QPainter.RenderHint.Antialiasing)
    wp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    wp.setTransform(xform)
    wp.drawPixmap(0, 0, flat)
    wp.end()

    if dof_blur > 0.2:
        warped = _blur_pixmap(warped, dof_blur * dpr)

    out = QPixmap(cw * dpr, ch * dpr)
    out.fill(Qt.GlobalColor.transparent)
    out.setDevicePixelRatio(dpr)
    cp = QPainter(out)
    cp.drawPixmap(0, 0, shadow)
    cp.drawPixmap(0, 0, warped)
    cp.end()
    return out
