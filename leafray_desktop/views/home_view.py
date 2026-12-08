"""Liquid Sky Opening Experience: Vertical Studio (9:16), Landscape Studio (16:9), and Recent Creations."""

import re
import secrets
from typing import Any

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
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

from ..icons import svg_icon
from ..theme import COLORS, MOTION, apply_glass_shadow, display_font, ui_font
from ..widgets.common import EmptyStateView, StatusBadge, clear_layout


class NewProjectDialog(QDialog):
    """Clean frosted modal dialog to create a new LeafRay creative project."""

    def __init__(self, default_aspect: str = "16:9", parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("New Project")
        self.setMinimumWidth(420)
        self.setModal(True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(14)

        title = QLabel("Start a New Project")
        title.setFont(ui_font(14, weight=ui_font().Weight.DemiBold))
        sub = QLabel("Give your creation a title. Everything stays stored privately on your device.")
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        lay.addWidget(title)
        lay.addWidget(sub)

        form = QFormLayout()
        form.setSpacing(10)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g., Summer Espresso Reel")
        self.id_edit = QLineEdit()
        self.id_edit.setPlaceholderText("auto-generated-slug")
        self._id_touched = False
        self._default_aspect = default_aspect

        self.name_edit.textChanged.connect(self._auto_slug)
        self.id_edit.textEdited.connect(self._mark_touched)

        form.addRow("Title", self.name_edit)
        form.addRow("Slug", self.id_edit)
        lay.addLayout(form)

        self._err_lbl = QLabel("")
        self._err_lbl.setStyleSheet(f"color: {COLORS['danger']}; font-size: 11.5px;")
        self._err_lbl.setVisible(False)
        lay.addWidget(self._err_lbl)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok)
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok_btn.setText("Create Project")
        ok_btn.setObjectName("PrimaryPill")
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _mark_touched(self) -> None:
        self._id_touched = True

    def _auto_slug(self, text: str) -> None:
        if self._id_touched:
            return
        slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
        if not slug or not slug[0].isalpha():
            slug = f"proj-{slug or secrets.token_hex(3)}"
        self.id_edit.setText(slug[:32])

    def _validate_and_accept(self) -> None:
        name = self.name_edit.text().strip()
        pid = self.id_edit.text().strip()
        if not name:
            self._err_lbl.setText("Please enter a project title.")
            self._err_lbl.setVisible(True)
            return
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", pid):
            self._err_lbl.setText("Slug must start with a letter and use lowercase letters, numbers, or hyphens.")
            self._err_lbl.setVisible(True)
            return
        self.accept()

    def values(self) -> tuple[str, str]:
        return self.id_edit.text().strip(), self.name_edit.text().strip()


class CanvasPreviewArt(QWidget):
    """Original 3D layered translucent glass canvas illustration for 9:16 vs 16:9 studios."""

    def __init__(self, ratio: str, parent: QWidget | None = None):
        super().__init__(parent)
        self._ratio = ratio
        self.setFixedHeight(196)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        # Soft ambient sky halo behind floating canvas
        halo = QLinearGradient(0, 0, w, h)
        if self._ratio == "9:16":
            halo.setColorAt(0.0, QColor(186, 230, 253, 120))
            halo.setColorAt(1.0, QColor(224, 242, 254, 55))
        else:
            halo.setColorAt(0.0, QColor(224, 242, 254, 110))
            halo.setColorAt(1.0, QColor(186, 230, 253, 115))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawRoundedRect(6, 6, w - 12, h - 12, 20, 20)

        cx, cy = w / 2.0, h / 2.0

        if self._ratio == "9:16":
            # Back tilted glass layer for subtle 3D depth
            p.save()
            p.translate(cx - 26, cy + 4)
            p.rotate(-7.0)
            p.setBrush(QColor(255, 255, 255, 145))
            p.setPen(QPen(QColor(148, 179, 214, 110), 1.0))
            p.drawRoundedRect(QRectF(-44, -76, 88, 152), 16, 16)
            p.restore()

            # Front crisp 9:16 glass portrait frame
            fw, fh = 96.0, 166.0
            rx, ry = cx - fw / 2.0 + 10.0, cy - fh / 2.0
            p.setBrush(QColor(15, 23, 42, 16))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(rx + 4, ry + 8, fw, fh), 18, 18)

            frame_grad = QLinearGradient(rx, ry, rx + fw, ry + fh)
            frame_grad.setColorAt(0.0, QColor("#E0F2FE"))
            frame_grad.setColorAt(0.55, QColor("#7DD3FC"))
            frame_grad.setColorAt(1.0, QColor("#0284C7"))
            p.setBrush(frame_grad)
            p.setPen(QPen(QColor(255, 255, 255, 235), 2.0))
            p.drawRoundedRect(QRectF(rx, ry, fw, fh), 18, 18)

            # Floating frosted caption & beat pills inside portrait canvas
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 210))
            p.drawRoundedRect(QRectF(rx + 12, ry + fh - 38, fw - 24, 12), 6, 6)
            p.setBrush(QColor(255, 255, 255, 150))
            p.drawRoundedRect(QRectF(rx + 20, ry + fh - 21, fw - 40, 8), 4, 4)

            # Glass play disc
            p.setBrush(QColor(255, 255, 255, 225))
            p.drawEllipse(QRectF(rx + fw / 2 - 16, ry + fh / 2 - 22, 32, 32))
            tri = QPainterPath()
            px, py = rx + fw / 2 - 4, ry + fh / 2 - 13
            tri.moveTo(px, py)
            tri.lineTo(px + 12, py + 7)
            tri.lineTo(px, py + 14)
            tri.closeSubpath()
            p.setBrush(QColor("#0F172A"))
            p.drawPath(tri)

            # Floating visionOS-style mini chip
            p.setBrush(QColor(255, 255, 255, 235))
            p.setPen(QPen(QColor(186, 210, 236, 150), 1.0))
            p.drawRoundedRect(QRectF(rx + fw - 26, ry + 14, 54, 24), 12, 12)
            p.setPen(QColor("#0284C7"))
            p.setFont(ui_font(8.5, weight=ui_font().Weight.Bold))
            p.drawText(QRectF(rx + fw - 26, ry + 14, 54, 24), Qt.AlignmentFlag.AlignCenter, "9:16")
        else:
            # Back tilted widescreen glass card
            p.save()
            p.translate(cx - 8, cy - 8)
            p.rotate(-3.5)
            p.setBrush(QColor(255, 255, 255, 150))
            p.setPen(QPen(QColor(148, 179, 214, 110), 1.0))
            p.drawRoundedRect(QRectF(-106, -58, 212, 116), 16, 16)
            p.restore()

            # Front 16:9 widescreen glass frame
            fw, fh = 220.0, 124.0
            rx, ry = cx - fw / 2.0 + 6.0, cy - fh / 2.0 - 4.0
            p.setBrush(QColor(15, 23, 42, 16))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(rx + 4, ry + 8, fw, fh), 18, 18)

            frame_grad = QLinearGradient(rx, ry, rx + fw, ry + fh)
            frame_grad.setColorAt(0.0, QColor("#F0F9FF"))
            frame_grad.setColorAt(0.45, QColor("#BAE6FD"))
            frame_grad.setColorAt(1.0, QColor("#0EA5E9"))
            p.setBrush(frame_grad)
            p.setPen(QPen(QColor(255, 255, 255, 235), 2.0))
            p.drawRoundedRect(QRectF(rx, ry, fw, fh), 18, 18)

            # Floating timeline glass pill along bottom
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 228))
            p.drawRoundedRect(QRectF(rx + 18, ry + fh - 16, fw - 36, 28), 14, 14)
            p.setBrush(QColor("#0284C7"))
            p.drawRoundedRect(QRectF(rx + 28, ry + fh - 6, 74, 8), 4, 4)
            p.setBrush(QColor("#93C5FD"))
            p.drawRoundedRect(QRectF(rx + 108, ry + fh - 6, 54, 8), 4, 4)

            # Play disc
            p.setBrush(QColor(255, 255, 255, 232))
            p.drawEllipse(QRectF(rx + fw / 2 - 18, ry + fh / 2 - 22, 36, 36))
            tri = QPainterPath()
            px, py = rx + fw / 2 - 5, ry + fh / 2 - 11
            tri.moveTo(px, py)
            tri.lineTo(px + 13, py + 7.5)
            tri.lineTo(px, py + 15)
            tri.closeSubpath()
            p.setBrush(QColor("#0F172A"))
            p.drawPath(tri)

            # Floating 16:9 badge
            p.setBrush(QColor(255, 255, 255, 238))
            p.setPen(QPen(QColor(186, 210, 236, 150), 1.0))
            p.drawRoundedRect(QRectF(rx + fw - 44, ry + 10, 56, 24), 12, 12)
            p.setPen(QColor("#0284C7"))
            p.setFont(ui_font(8.5, weight=ui_font().Weight.Bold))
            p.drawText(QRectF(rx + fw - 44, ry + 10, 56, 24), Qt.AlignmentFlag.AlignCenter, "16:9")

        p.end()


class StudioEntryCard(QFrame):
    """Hero Vertical or Landscape Studio entry card with AI Editing / Generation modes."""

    launch_studio = Signal(str, str)  # aspect_ratio ("9:16"|"16:9"), mode ("edit"|"generate")

    def __init__(
        self,
        *,
        title: str,
        ratio: str,
        subtitle: str,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("ElevatedGlassCard")
        apply_glass_shadow(self, blur=30, y_offset=10, alpha=22)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 24)
        lay.setSpacing(14)

        art = CanvasPreviewArt(ratio)
        lay.addWidget(art)

        top = QHBoxLayout()
        t_lbl = QLabel(title)
        t_lbl.setFont(ui_font(16, weight=ui_font().Weight.DemiBold))
        top.addWidget(t_lbl, 1)
        top.addWidget(StatusBadge(ratio, "sky"))
        lay.addLayout(top)

        sub = QLabel(subtitle)
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        modes = QHBoxLayout()
        modes.setSpacing(8)
        edit_btn = QPushButton("AI Video Editing")
        edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_btn.clicked.connect(lambda: self.launch_studio.emit(ratio, "edit"))

        gen_btn = QPushButton("AI Video Generation")
        gen_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        gen_btn.clicked.connect(lambda: self.launch_studio.emit(ratio, "generate"))
        modes.addWidget(edit_btn, 1)
        modes.addWidget(gen_btn, 1)
        lay.addLayout(modes)

        cta = QPushButton(f"Open {title}")
        cta.setObjectName("PrimaryPill")
        cta.setIcon(svg_icon("arrow_right", "#FFFFFF", 15))
        cta.setCursor(Qt.CursorShape.PointingHandCursor)
        cta.clicked.connect(lambda: self.launch_studio.emit(ratio, "edit"))
        lay.addWidget(cta)


class HomeView(QWidget):
    """Luminous opening screen prioritizing Vertical Studio (9:16) and Landscape Studio (16:9)."""

    enter_studio_requested = Signal(str, str)  # aspect_ratio, mode
    open_project_requested = Signal(str)
    new_project_requested = Signal()
    open_all_projects_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)

        body = QWidget()
        scroll.setWidget(body)
        root = QVBoxLayout(body)
        root.setContentsMargins(40, 26, 40, 36)
        root.setSpacing(28)

        # Centered editorial container (max 1120px wide)
        center = QWidget()
        center.setMaximumWidth(1140)
        cl = QVBoxLayout(center)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(26)

        # Hero typography
        hero_box = QVBoxLayout()
        hero_box.setSpacing(8)
        hero_box.setAlignment(Qt.AlignmentFlag.AlignCenter)

        eyebrow = QLabel("LEAFRAY CREATIVE STUDIO")
        eyebrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
        eyebrow.setStyleSheet(
            f"color: {COLORS['sky_accent']}; font-size: 11px; font-weight: 700; letter-spacing: 1.6px;"
        )
        headline = QLabel("What will you create today?")
        headline.setObjectName("HeroTitle")
        headline.setFont(display_font(28, weight=display_font().Weight.DemiBold))
        headline.setAlignment(Qt.AlignmentFlag.AlignCenter)

        sub = QLabel(
            "Choose Vertical or Landscape to drop raw footage, shape your creative vision, and render locally."
        )
        sub.setObjectName("MutedText")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setWordWrap(True)

        hero_box.addWidget(eyebrow)
        hero_box.addWidget(headline)
        hero_box.addWidget(sub)
        cl.addLayout(hero_box)

        # Two Hero Studios Side-by-Side
        studios_row = QHBoxLayout()
        studios_row.setSpacing(22)

        self._vertical_card = StudioEntryCard(
            title="Vertical Studio",
            ratio="9:16",
            subtitle="Instagram Reels, YouTube Shorts, Stories, and mobile-first vertical ads.",
        )
        self._vertical_card.launch_studio.connect(self.enter_studio_requested.emit)

        self._landscape_card = StudioEntryCard(
            title="Landscape Studio",
            ratio="16:9",
            subtitle="YouTube videos, cinematic edits, commercials, podcasts, and documentaries.",
        )
        self._landscape_card.launch_studio.connect(self.enter_studio_requested.emit)

        studios_row.addWidget(self._vertical_card, 1)
        studios_row.addWidget(self._landscape_card, 1)
        cl.addLayout(studios_row)

        # Recent Creations section
        rec_hdr = QHBoxLayout()
        rec_title = QLabel("Recent Creations")
        rec_title.setFont(ui_font(14, weight=ui_font().Weight.DemiBold))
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
        cl.addLayout(rec_hdr)

        self._recent_host = QWidget()
        self._recent_grid = QGridLayout(self._recent_host)
        self._recent_grid.setContentsMargins(0, 0, 0, 0)
        self._recent_grid.setSpacing(14)
        cl.addWidget(self._recent_host)

        root.addWidget(center, alignment=Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        root.addStretch(1)

    def update_projects(self, projects: list[dict[str, Any]], active_project_id: str | None) -> None:
        clear_layout(self._recent_grid)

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
            apply_glass_shadow(card, blur=18, y_offset=5, alpha=14)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(18, 16, 18, 16)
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
