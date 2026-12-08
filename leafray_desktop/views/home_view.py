"""Maily reference-matched Opening Experience: volumetric blue hero, 3D creative props & dual studios."""

import re
import secrets
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QResizeEvent
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..scene_art import render_3d_prop_pixmap, render_atmospheric_blue_panel
from ..theme import COLORS, apply_glass_shadow, display_font, rounded_display_font, ui_font
from ..widgets.common import EmptyStateView, SegmentedControl, StatusBadge, clear_layout


class NewProjectDialog(QDialog):
    """Clean modal dialog to create a new LeafRay creative project."""

    def __init__(self, default_aspect: str = "16:9", parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("New Project")
        self.setMinimumWidth(420)
        self.setStyleSheet("QDialog { background-color: #FFFFFF; }")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 24, 26, 22)
        lay.setSpacing(14)

        title = QLabel("Start a New Creation")
        title.setFont(rounded_display_font(17))
        lay.addWidget(title)

        sub = QLabel(
            f"Organize footage, creative direction, sequences, and exports cleanly "
            f"(default format: {'Vertical 9:16' if default_aspect == '9:16' else 'Landscape 16:9'})."
        )
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        form = QFormLayout()
        form.setSpacing(10)
        self._name = QLineEdit()
        self._name.setPlaceholderText("e.g., Summer Espresso Launch")
        self._slug = QLineEdit()
        self._slug.setPlaceholderText("auto-generated-project-id")
        self._name.textChanged.connect(self._auto_slug)
        form.addRow("Project Title", self._name)
        form.addRow("Project ID", self._slug)
        lay.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _auto_slug(self, text: str) -> None:
        cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40]
        self._slug.setText(cleaned)

    def values(self) -> tuple[str, str]:
        name = self._name.text().strip() or "Untitled Video"
        slug = re.sub(r"[^a-z0-9._-]+", "-", self._slug.text().strip().lower()).strip("-")
        if not slug:
            slug = f"project-{secrets.token_hex(3)}"
        return slug, name


class _HeroPropsOverlay(QWidget):
    """Transparent overlay rendering 5 perspective-projected 3D props across hero corners."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)

    def paintEvent(self, _event) -> None:
        w, h = self.width(), self.height()
        if w < 300 or h < 200:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        # Scaled dimensions proportional to hero canvas width
        scale = max(0.76, min(1.08, w / 1140.0))

        # 1. Top-left large foreground cinema frame overlapping top-left corner onto white canvas
        tl = render_3d_prop_pixmap(
            "tl_frame",
            int(166 * scale),
            int(116 * scale),
            quad_skew=((0.06, 0.00), (0.98, 0.14), (0.92, 0.96), (0.00, 0.84)),
            shadow_blur=24.0,
            dof_blur=2.2,
        )
        p.drawPixmap(int(-4 * scale), int(18 * scale), tl)

        # 2. Top-right sharp mid-ground 9:16 vertical reel prop overlapping top-right corner
        tr = render_3d_prop_pixmap(
            "tr_vertical",
            int(98 * scale),
            int(138 * scale),
            quad_skew=((0.14, 0.04), (1.00, 0.00), (0.86, 0.96), (0.00, 0.90)),
            shadow_blur=20.0,
            dof_blur=0.0,
        )
        p.drawPixmap(w - int(tr.width() / 2) + int(6 * scale), int(8 * scale), tr)

        # 3. Mid-right small distant play prism inside hero
        mr = render_3d_prop_pixmap(
            "mr_mini",
            int(64 * scale),
            int(46 * scale),
            quad_skew=((0.00, 0.14), (0.94, 0.00), (1.00, 0.88), (0.08, 1.00)),
            shadow_blur=14.0,
            dof_blur=1.2,
        )
        p.drawPixmap(w - int(mr.width() / 2) - int(146 * scale), int(h * 0.44), mr)

        # 4. Bottom-left mid-ground layered waveform & timeline card straddling bottom-left corner
        bl = render_3d_prop_pixmap(
            "bl_wave",
            int(146 * scale),
            int(104 * scale),
            quad_skew=((0.14, 0.00), (1.00, 0.18), (0.86, 0.98), (0.00, 0.80)),
            shadow_blur=22.0,
            dof_blur=0.0,
        )
        p.drawPixmap(int(18 * scale), h - int(bl.height() / 2) - int(4 * scale), bl)

        # 5. Bottom-right large foreground widescreen 16:9 cinema slate straddling bottom-right corner
        br = render_3d_prop_pixmap(
            "br_cinema",
            int(180 * scale),
            int(124 * scale),
            quad_skew=((0.00, 0.12), (0.92, 0.00), (1.00, 0.88), (0.10, 1.00)),
            shadow_blur=26.0,
            dof_blur=1.6,
        )
        p.drawPixmap(w - int(br.width() / 2) + int(10 * scale), h - int(br.height() / 2) + int(4 * scale), br)
        p.end()


class _HeadlineSparkleLabel(QLabel):
    """Oversized rounded display line with crisp reference sparkle accent ticks."""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(255, 255, 255, 215), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        # Signature 3-ray sparkle ticks at top-left shoulder of second line (just like Maily hero)
        fm = self.fontMetrics()
        tw = fm.horizontalAdvance(self.text())
        sx = max(8, (self.width() - tw) / 2.0 - 16)
        sy = self.height() * 0.30
        p.drawLine(QPointF(sx - 6, sy + 2), QPointF(sx - 13, sy - 4))
        p.drawLine(QPointF(sx - 1, sy - 4), QPointF(sx - 4, sy - 13))
        p.drawLine(QPointF(sx - 8, sy + 9), QPointF(sx - 16, sy + 9))
        p.end()


class MailyHeroStage(QWidget):
    """Volumetric blue atmospheric rounded hero stage on pure white with overlapping 3D props."""

    launch_studio = Signal(str, str)  # aspect_ratio, mode

    _HERO_PAD_X = 72
    _HERO_PAD_TOP = 16
    _HERO_PAD_BOT = 36

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._mode = "edit"
        self.setMinimumHeight(520)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(self._HERO_PAD_X, self._HERO_PAD_TOP, self._HERO_PAD_X, self._HERO_PAD_BOT)
        outer.setSpacing(0)

        self._blue_card = QFrame()
        self._blue_card.setMinimumHeight(466)
        apply_glass_shadow(self._blue_card, blur=40, y_offset=16, alpha=34)

        cl = QVBoxLayout(self._blue_card)
        cl.setContentsMargins(72, 32, 72, 34)
        cl.setSpacing(12)
        cl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # White top context pill matching Maily social proof badge
        pill = QFrame()
        pill.setObjectName("HeroContextPill")
        pill.setFixedHeight(36)
        apply_glass_shadow(pill, blur=18, y_offset=5, alpha=24)
        pl = QHBoxLayout(pill)
        pl.setContentsMargins(8, 5, 16, 5)
        pl.setSpacing(10)

        dots_lbl = QLabel()
        dots_lbl.setFixedSize(46, 22)
        dots_lbl.paintEvent = lambda _ev, lbl=dots_lbl: self._paint_avatar_dots(lbl)
        pl.addWidget(dots_lbl)

        self._ctx_text = QLabel("100% Local QSV Rendering  ·  11 Adaptive Styles")
        self._ctx_text.setFont(ui_font(9.5, weight=ui_font().Weight.Medium))
        self._ctx_text.setStyleSheet("color: #1F2937;")
        pl.addWidget(self._ctx_text)
        cl.addWidget(pill, alignment=Qt.AlignmentFlag.AlignCenter)
        cl.addSpacing(6)

        # Oversized rounded white two-line hero display headline
        h_box = QVBoxLayout()
        h_box.setSpacing(2)
        h_box.setAlignment(Qt.AlignmentFlag.AlignCenter)

        h1 = QLabel("The smartest studio,")
        h1.setFont(rounded_display_font(34))
        h1.setMinimumHeight(44)
        h1.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h1.setStyleSheet("color: #FFFFFF; background: transparent;")

        h2 = _HeadlineSparkleLabel("for every frame.")
        h2.setFont(rounded_display_font(34))
        h2.setMinimumHeight(44)
        h2.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h2.setStyleSheet("color: #FFFFFF; background: transparent;")

        h_box.addWidget(h1)
        h_box.addWidget(h2)
        cl.addLayout(h_box)

        # Crisp translucent-white subcopy (avoid unsupported QSS line-height so height never clips)
        sub = QLabel(
            "Choose Vertical or Landscape, add raw footage or describe a concept,\n"
            "and direct locally with zero cloud lock-in."
        )
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setWordWrap(True)
        sub.setMinimumWidth(460)
        sub.setMinimumHeight(46)
        sub.setStyleSheet("color: rgba(255, 255, 255, 240); font-size: 13.5px; font-weight: 500;")
        cl.addWidget(sub, alignment=Qt.AlignmentFlag.AlignCenter)
        cl.addSpacing(8)

        # Dual Dimensional Hero Buttons (Glossy Obsidian Black + Frosted Pearl)
        cta_row = QHBoxLayout()
        cta_row.setSpacing(14)
        cta_row.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._v_btn = QPushButton("Vertical Studio · 9:16")
        self._v_btn.setObjectName("PrimaryPill")
        self._v_btn.setMinimumSize(204, 46)
        self._v_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        apply_glass_shadow(self._v_btn, blur=20, y_offset=7, alpha=45)
        self._v_btn.clicked.connect(lambda: self.launch_studio.emit("9:16", self._mode))

        self._l_btn = QPushButton("Landscape Studio · 16:9")
        self._l_btn.setObjectName("PearlPill")
        self._l_btn.setMinimumSize(214, 46)
        self._l_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        apply_glass_shadow(self._l_btn, blur=18, y_offset=6, alpha=26)
        self._l_btn.clicked.connect(lambda: self.launch_studio.emit("16:9", self._mode))

        cta_row.addWidget(self._v_btn)
        cta_row.addWidget(self._l_btn)
        cl.addLayout(cta_row)
        cl.addSpacing(4)

        # Integrated unobtrusive AI Editing / AI Generation mode pill switch
        self._mode_seg = SegmentedControl(
            [("edit", "AI Video Editing"), ("generate", "AI Video Generation")],
            light_on_blue=True,
        )
        self._mode_seg.changed.connect(self._on_mode)
        cl.addWidget(self._mode_seg, alignment=Qt.AlignmentFlag.AlignCenter)

        outer.addWidget(self._blue_card)

        # 3D Props Overlay breaking outside hero corners onto white canvas
        self._props_overlay = _HeroPropsOverlay(self)
        self._props_overlay.raise_()

    def _on_mode(self, mode: str) -> None:
        self._mode = mode

    def _paint_avatar_dots(self, lbl: QLabel) -> None:
        p = QPainter(lbl)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for idx, color in enumerate(("#38BDF8", "#0F172A", "#F97316")):
            p.setPen(QPen(QColor("#FFFFFF"), 1.6))
            p.setBrush(QColor(color))
            p.drawEllipse(idx * 12, 1, 20, 20)
        p.end()

    def set_context_label(self, text: str) -> None:
        self._ctx_text.setText(text)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._props_overlay.setGeometry(self.rect())

    def paintEvent(self, _event) -> None:
        rect = self._blue_card.geometry()
        if rect.width() < 60 or rect.height() < 60:
            return
        pix = render_atmospheric_blue_panel(rect.width(), rect.height(), radius=30, dpr=2, variant="hero")
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(rect.topLeft(), pix)
        p.end()


class _BlueHeaderFeatureCard(QFrame):
    """Maily 'Simple pricing'-style white card with saturated volumetric blue header illustration."""

    clicked = Signal()

    def __init__(
        self,
        *,
        prop_kind: str,
        title: str,
        body: str,
        cta_label: str,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("ElevatedGlassCard")
        self._prop_kind = prop_kind
        apply_glass_shadow(self, blur=26, y_offset=8, alpha=18)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 20)
        lay.setSpacing(14)

        # Saturated blue atmospheric header canvas with centered 3D object
        art = QWidget()
        art.setFixedHeight(148)
        art.paintEvent = lambda _ev, w=art: self._paint_art(w)
        lay.addWidget(art)

        text_box = QVBoxLayout()
        text_box.setContentsMargins(10, 0, 10, 0)
        text_box.setSpacing(6)
        t_lbl = QLabel(title)
        t_lbl.setFont(rounded_display_font(15))
        b_lbl = QLabel(body)
        b_lbl.setObjectName("MutedText")
        b_lbl.setWordWrap(True)
        text_box.addWidget(t_lbl)
        text_box.addWidget(b_lbl)
        lay.addLayout(text_box)

        lay.addStretch(1)

        btn = QPushButton(cta_label)
        btn.setObjectName("PrimaryPill")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(self.clicked.emit)
        btn_wrap = QHBoxLayout()
        btn_wrap.setContentsMargins(10, 4, 10, 0)
        btn_wrap.addWidget(btn)
        lay.addLayout(btn_wrap)

    def _paint_art(self, widget: QWidget) -> None:
        w, h = max(80, widget.width()), max(80, widget.height())
        bg = render_atmospheric_blue_panel(w, h, radius=18, dpr=2, variant="card")
        prop = render_3d_prop_pixmap(
            self._prop_kind,
            98,
            72,
            quad_skew=((0.06, 0.02), (0.96, 0.08), (0.94, 0.96), (0.02, 0.90)),
            shadow_blur=18.0,
            dof_blur=0.0,
        )
        p = QPainter(widget)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(0, 0, bg)
        pw = prop.width() / prop.devicePixelRatio()
        ph = prop.height() / prop.devicePixelRatio()
        p.drawPixmap(int((w - pw) / 2), int((h - ph) / 2), prop)
        p.end()


class _FloatingColorPill(QPushButton):
    """Luminous 3D colored category float with soft colored under-glow matching Maily's 'Work/Team' section."""

    def __init__(self, label: str, bg_top: str, bg_bot: str, text_color: str = "#FFFFFF", parent: QWidget | None = None):
        super().__init__(label, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(148, 44)
        self.setStyleSheet(
            f"QPushButton {{ background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {bg_top}, stop:1 {bg_bot}); "
            f"color: {text_color}; border: 1px solid rgba(255, 255, 255, 130); border-radius: 22px; "
            f"font-size: 13px; font-weight: 700; padding: 10px 22px; }}"
            f"QPushButton:hover {{ border: 2px solid #FFFFFF; }}"
        )
        eff = apply_glass_shadow(self, blur=24, y_offset=9, alpha=90)
        eff.setColor(QColor(bg_bot))


class _MailyBlueFooter(QFrame):
    """Radiant saturated blue footer banner with oversized translucent LEAFRAY display wordmark."""

    def __init__(self, on_open_styles, on_open_projects, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumHeight(185)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 26, 40, 22)
        lay.setSpacing(8)

        top = QHBoxLayout()
        note = QLabel("LeafRay Studio  ·  100% Local Sandbox Execution  ·  Automatic Niche Detection Planned")
        note.setStyleSheet("color: rgba(255, 255, 255, 225); font-size: 12px; font-weight: 500;")
        top.addWidget(note)
        top.addStretch(1)

        b1 = QPushButton("Browse 11 Styles")
        b1.setObjectName("PearlPill")
        b1.setCursor(Qt.CursorShape.PointingHandCursor)
        b1.clicked.connect(on_open_styles)
        b2 = QPushButton("All Projects")
        b2.setObjectName("PearlPill")
        b2.setCursor(Qt.CursorShape.PointingHandCursor)
        b2.clicked.connect(on_open_projects)
        top.addWidget(b1)
        top.addWidget(b2)
        lay.addLayout(top)
        lay.addStretch(1)

    def paintEvent(self, _event) -> None:
        w, h = max(120, self.width()), max(100, self.height())
        bg = render_atmospheric_blue_panel(w, h, radius=28, dpr=2, variant="footer")
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(0, 0, bg)

        # Oversized translucent display watermark matching Maily footer
        p.setFont(rounded_display_font(74))
        p.setPen(QColor(255, 255, 255, 72))
        p.drawText(QRectF(24, h - 106, w - 48, 102), Qt.AlignmentFlag.AlignCenter, "LEAFRAY")
        p.end()


class HomeView(QWidget):
    """Maily reference-matched opening screen on pure white canvas."""

    enter_studio_requested = Signal(str, str)  # aspect_ratio, mode
    open_project_requested = Signal(str)
    new_project_requested = Signal()
    open_all_projects_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._last_mode = "edit"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)

        body = QWidget()
        body.setObjectName("WhiteScrollBody")
        scroll.setWidget(body)
        root = QVBoxLayout(body)
        root.setContentsMargins(20, 6, 20, 32)
        root.setSpacing(34)

        center = QWidget()
        center.setMaximumWidth(1160)
        cl = QVBoxLayout(center)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(36)

        # 1. Signature Maily Blue Atmospheric Hero + Overlapping 3D Props
        self._hero = MailyHeroStage()
        self._hero.launch_studio.connect(self._on_hero_launch)
        cl.addWidget(self._hero)

        # 2. Three-Column Blue-Header Feature Cards (AI Video Editing / Generation / Projects)
        sec2_hdr = QLabel("Everything to direct, preview, and publish locally")
        sec2_hdr.setFont(rounded_display_font(22))
        sec2_hdr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cl.addWidget(sec2_hdr)

        cards_row = QHBoxLayout()
        cards_row.setContentsMargins(24, 0, 24, 0)
        cards_row.setSpacing(20)

        c_edit = _BlueHeaderFeatureCard(
            prop_kind="card_edit",
            title="AI Video Editing",
            body="Import multi-format clips, inspect shot cuts and loudness, and shape sequences with fast local QSV renders.",
            cta_label="Edit Vertical or Landscape",
        )
        c_edit.clicked.connect(lambda: self.enter_studio_requested.emit("16:9", "edit"))

        c_gen = _BlueHeaderFeatureCard(
            prop_kind="card_gen",
            title="AI Video Generation",
            body="Capture a creative concept, target aspect, and pacing brief (generative synthesis in active development).",
            cta_label="Draft Generation Brief",
        )
        c_gen.clicked.connect(lambda: self.enter_studio_requested.emit("9:16", "generate"))

        c_proj = _BlueHeaderFeatureCard(
            prop_kind="card_projects",
            title="Project Library",
            body="Return instantly to saved projects, timelines, cached 540p proxies, and SHA-256 verified exports.",
            cta_label="Browse All Projects",
        )
        c_proj.clicked.connect(self.open_all_projects_requested.emit)

        cards_row.addWidget(c_edit, 1)
        cards_row.addWidget(c_gen, 1)
        cards_row.addWidget(c_proj, 1)
        cl.addLayout(cards_row)

        # 3. Categorization-style Luminous Colored Niche / Template Showcase
        halo = QFrame()
        halo.setStyleSheet("background-color: #F7FAFE; border-radius: 28px; border: none;")
        hl = QVBoxLayout(halo)
        hl.setContentsMargins(42, 34, 42, 34)
        hl.setSpacing(20)

        top_pills = QHBoxLayout()
        top_pills.setSpacing(40)
        top_pills.addStretch(1)
        p_green = _FloatingColorPill("Podcast", "#4ADE80", "#16A34A")
        p_green.clicked.connect(lambda: self.enter_studio_requested.emit("16:9", "edit"))
        p_gold = _FloatingColorPill("Food && Cafe", "#FACC15", "#EA580C", text_color="#FFFFFF")
        p_gold.clicked.connect(lambda: self.enter_studio_requested.emit("9:16", "edit"))
        top_pills.addWidget(p_green)
        top_pills.addStretch(2)
        top_pills.addWidget(p_gold)
        top_pills.addStretch(1)
        hl.addLayout(top_pills)

        mid_copy = QVBoxLayout()
        mid_copy.setSpacing(10)
        n_title = QLabel("Niche & creative templates?\nDesigned to stay independent.")
        n_title.setFont(rounded_display_font(22))
        n_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        n_title.setMinimumHeight(68)
        n_sub = QLabel(
            "All 11 adaptive styles work cleanly across 9:16 and 16:9 workflows —\n"
            "with automatic semantic niche detection in active development."
        )
        n_sub.setObjectName("MutedText")
        n_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        n_sub.setWordWrap(True)
        n_sub.setMinimumWidth(480)
        n_sub.setMinimumHeight(44)
        mid_copy.addWidget(n_title)
        mid_copy.addWidget(n_sub, alignment=Qt.AlignmentFlag.AlignCenter)
        hl.addLayout(mid_copy)

        bot_pills = QHBoxLayout()
        bot_pills.setSpacing(40)
        bot_pills.addStretch(1)
        p_orange = _FloatingColorPill("Viral Shorts", "#FB7138", "#EA4C18")
        p_orange.clicked.connect(lambda: self.enter_studio_requested.emit("9:16", "edit"))
        p_blue = _FloatingColorPill("Cinematic", "#38BDF8", "#0284C7")
        p_blue.clicked.connect(lambda: self.enter_studio_requested.emit("16:9", "edit"))
        bot_pills.addWidget(p_orange)
        bot_pills.addStretch(2)
        bot_pills.addWidget(p_blue)
        bot_pills.addStretch(1)
        hl.addLayout(bot_pills)
        cl.addWidget(halo)

        # 4. Recent Creations Clean Editorial Strip
        rec_wrap = QWidget()
        rec_l = QVBoxLayout(rec_wrap)
        rec_l.setContentsMargins(24, 0, 24, 0)
        rec_l.setSpacing(14)

        rec_hdr = QHBoxLayout()
        rec_title = QLabel("Recent Creations")
        rec_title.setFont(rounded_display_font(17))
        rec_hdr.addWidget(rec_title)
        rec_hdr.addStretch(1)

        all_btn = QPushButton("All Projects")
        all_btn.setObjectName("GhostButton")
        all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        all_btn.clicked.connect(self.open_all_projects_requested.emit)

        new_btn = QPushButton("+ New Project")
        new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_btn.clicked.connect(self.new_project_requested.emit)

        rec_hdr.addWidget(all_btn)
        rec_hdr.addWidget(new_btn)
        rec_l.addLayout(rec_hdr)

        self._recent_host = QWidget()
        self._recent_grid = QGridLayout(self._recent_host)
        self._recent_grid.setContentsMargins(0, 0, 0, 0)
        self._recent_grid.setSpacing(16)
        rec_l.addWidget(self._recent_host)
        cl.addWidget(rec_wrap)

        # 5. Saturated Blue Maily Footer
        footer = _MailyBlueFooter(
            lambda: self.enter_studio_requested.emit("16:9", "edit"),
            self.open_all_projects_requested.emit,
        )
        cl.addWidget(footer)

        root.addWidget(center, alignment=Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        root.addStretch(1)

    def _on_hero_launch(self, aspect: str, mode: str) -> None:
        self._last_mode = mode
        self.enter_studio_requested.emit(aspect, mode)

    def update_projects(self, projects: list[dict[str, Any]], active_project_id: str | None) -> None:
        clear_layout(self._recent_grid)

        active = next((p for p in projects if p["project_id"] == active_project_id), None)
        if active:
            self._hero.set_context_label(
                f"Active: {active['name']}  ·  {active.get('asset_count', 0)} clips  ·  Local QSV"
            )
        else:
            self._hero.set_context_label("100% Local QSV Rendering  ·  11 Adaptive Styles")

        if not projects:
            empty = EmptyStateView(
                "Ready for Your First Video",
                "Open Vertical Studio or Landscape Studio above, or create a named project to organize your clips.",
                "Create a Project",
                self.new_project_requested.emit,
            )
            self._recent_grid.addWidget(empty, 0, 0, 1, 3)
            return

        for idx, proj in enumerate(projects[:6]):
            is_active = proj["project_id"] == active_project_id
            card = QFrame()
            card.setObjectName("SelectedGlassCard" if is_active else "GlassCard")
            apply_glass_shadow(card, blur=22, y_offset=6, alpha=14)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(20, 18, 20, 18)
            cl.setSpacing(8)

            top = QHBoxLayout()
            name = QLabel(proj["name"])
            name.setFont(ui_font(12, weight=ui_font().Weight.DemiBold))
            top.addWidget(name, 1)
            top.addWidget(StatusBadge(proj.get("aspect_ratio", "16:9"), "sky" if is_active else "planned"))
            cl.addLayout(top)

            prompt = (proj.get("prompt") or "").strip()
            snippet = QLabel(prompt[:86] + ("..." if len(prompt) > 86 else "") if prompt else "Ready for footage and creative direction")
            snippet.setObjectName("MutedText")
            snippet.setWordWrap(True)
            cl.addWidget(snippet)

            foot = QHBoxLayout()
            counts = QLabel(f"{proj.get('asset_count', 0)} clips  ·  {proj.get('artifact_count', 0)} exports")
            counts.setObjectName("CaptionText")
            foot.addWidget(counts, 1)

            btn = QPushButton("Continue" if is_active else "Open")
            btn.setObjectName("PrimaryPill" if is_active else "")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            pid = proj["project_id"]
            aspect = proj.get("aspect_ratio", "16:9")
            if is_active:
                btn.clicked.connect(lambda _=False, a=aspect: self.enter_studio_requested.emit(a, "edit"))
            else:
                btn.clicked.connect(lambda _=False, p=pid: self.open_project_requested.emit(p))
            foot.addWidget(btn)
            cl.addLayout(foot)

            self._recent_grid.addWidget(card, idx // 3, idx % 3)
