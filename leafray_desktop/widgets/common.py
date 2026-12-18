"""Liquid Sky shared studio widgets: glass badges, fluid disclosures, drop zones, segmented controls."""

from pathlib import Path
from typing import Callable

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QPainter
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..icons import svg_icon
from ..scene_art import render_atmospheric_blue_panel
from ..theme import COLORS, MOTION, apply_glass_shadow, display_font, mono_font, rounded_display_font, ui_font

ALLOWLISTED_EXTENSIONS = {
    ".mp4", ".mov", ".m4v", ".m4a", ".mkv", ".webm",
    ".wav", ".mp3", ".flac", ".png", ".jpg", ".jpeg",
}
FILE_DIALOG_FILTER = (
    "Supported Media (*.mp4 *.mov *.m4v *.m4a *.mkv *.webm *.wav *.mp3 *.flac *.png *.jpg *.jpeg)"
)


def clear_layout(layout: QLayout) -> None:
    """Detach and schedule deletion of every child widget so no ghost paint remains."""
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()


def format_ms(ms: int | float | None) -> str:
    if ms is None or ms < 0:
        return "00:00.0"
    total_ms = int(round(ms))
    mins, rem_ms = divmod(total_ms, 60_000)
    secs, tenths = divmod(rem_ms, 1000)
    return f"{mins:02d}:{secs:02d}.{tenths // 100}"


def format_us(us: int | None) -> str:
    if us is None or us < 0:
        return "00:00.00"
    total_ms = int(round(us / 1000.0))
    mins, rem_ms = divmod(total_ms, 60_000)
    secs, hundredths = divmod(rem_ms, 1000)
    return f"{mins:02d}:{secs:02d}.{hundredths // 10:02d}"


def format_bytes(size: int | float | None) -> str:
    if size is None:
        return "0 B"
    val = float(size)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if val < 1024.0 or unit == "GiB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{val:.1f} GiB"


class AtmosphericBanner(QFrame):
    """Maily-inspired volumetric sky-blue rounded showcase banner for studio headers."""

    def __init__(
        self,
        eyebrow: str,
        title: str,
        subtitle: str,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setMinimumHeight(138)
        apply_glass_shadow(self, blur=32, y_offset=10, alpha=26)

        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(32, 26, 32, 26)
        self._lay.setSpacing(18)

        t_col = QVBoxLayout()
        t_col.setSpacing(6)
        if eyebrow:
            eb = QLabel(eyebrow)
            eb.setStyleSheet("color: rgba(255, 255, 255, 215); font-size: 11px; font-weight: 700; letter-spacing: 1.5px;")
            t_col.addWidget(eb)
        t = QLabel(title)
        t.setFont(rounded_display_font(25))
        t.setStyleSheet("color: #FFFFFF;")
        sub = QLabel(subtitle)
        sub.setStyleSheet("color: rgba(255, 255, 255, 232); font-size: 13px;")
        sub.setWordWrap(True)
        t_col.addWidget(t)
        t_col.addWidget(sub)
        self._lay.addLayout(t_col, 1)

    @property
    def right_layout(self) -> QHBoxLayout:
        return self._lay

    def paintEvent(self, _event) -> None:
        w, h = max(64, self.width()), max(48, self.height())
        pix = render_atmospheric_blue_panel(w, h, radius=26, dpr=2, variant="hero")
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(0, 0, pix)
        p.end()


class StatusBadge(QLabel):
    """Restrained luminous pill badge for studio states."""

    _STYLES = {
        "succeeded": ("#059669", "rgba(5, 150, 105, 22)", "rgba(5, 150, 105, 72)"),
        "ready": ("#059669", "rgba(5, 150, 105, 22)", "rgba(5, 150, 105, 72)"),
        "active": ("#0284C7", "rgba(14, 165, 233, 24)", "rgba(14, 165, 233, 82)"),
        "sky": ("#0284C7", "rgba(14, 165, 233, 24)", "rgba(14, 165, 233, 82)"),
        "running": ("#0284C7", "rgba(56, 189, 248, 32)", "rgba(14, 165, 233, 95)"),
        "queued": ("#B45309", "rgba(245, 158, 11, 24)", "rgba(217, 119, 6, 75)"),
        "blocked": ("#B45309", "rgba(245, 158, 11, 24)", "rgba(217, 119, 6, 75)"),
        "cancellation_requested": ("#B45309", "rgba(245, 158, 11, 24)", "rgba(217, 119, 6, 75)"),
        "failed": ("#DC2626", "rgba(220, 38, 38, 20)", "rgba(220, 38, 38, 72)"),
        "cancelled": ("#DC2626", "rgba(220, 38, 38, 20)", "rgba(220, 38, 38, 72)"),
        "interrupted": ("#B45309", "rgba(245, 158, 11, 24)", "rgba(217, 119, 6, 75)"),
        "planned": ("#475569", "rgba(148, 163, 184, 24)", "rgba(148, 163, 184, 70)"),
    }

    def __init__(self, text: str, variant: str = "planned", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_status(text, variant)

    def set_status(self, text: str, variant: str) -> None:
        self.setText(text)
        fg, bg, border = self._STYLES.get(variant.lower(), self._STYLES["planned"])
        self.setStyleSheet(
            f"color: {fg}; background-color: {bg}; border: 1px solid {border}; "
            "border-radius: 999px; padding: 3px 11px; font-size: 11px; font-weight: 600;"
        )


class SegmentedControl(QFrame):
    """Floating frosted segmented switch (e.g., AI Editing / AI Generation)."""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], parent: QWidget | None = None, *, light_on_blue: bool = False):
        super().__init__(parent)
        if light_on_blue:
            self.setStyleSheet(
                "QFrame { background-color: rgba(255, 255, 255, 68); "
                "border: 1px solid rgba(255, 255, 255, 145); border-radius: 17px; } "
                "QPushButton#SegmentBtn { color: rgba(255, 255, 255, 240); font-weight: 600; } "
                "QPushButton#SegmentBtn[active=\"true\"] { background-color: #FFFFFF; color: #111827; }"
            )
        else:
            self.setStyleSheet(
                "background-color: #EDF2FA; border: none; border-radius: 17px;"
            )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(4)
        self._buttons: dict[str, QPushButton] = {}
        self._current = options[0][0] if options else ""

        for key, label in options:
            btn = QPushButton(label)
            btn.setObjectName("SegmentBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self.set_current(k, emit=True))
            lay.addWidget(btn)
            self._buttons[key] = btn
        self.set_current(self._current, emit=False)

    def current(self) -> str:
        return self._current

    def set_current(self, key: str, *, emit: bool = False) -> None:
        if key not in self._buttons:
            return
        self._current = key
        for k, btn in self._buttons.items():
            btn.setProperty("active", k == key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if emit:
            self.changed.emit(key)


class MetricTile(QFrame):
    """Airy glass telemetry tile used cleanly inside diagnostics/analysis."""

    def __init__(self, label: str, value: str = "-", subtitle: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("SoftInsetCard")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(3)

        self._label = QLabel(label)
        self._label.setObjectName("CaptionText")
        self._value = QLabel(value)
        self._value.setFont(ui_font(16, weight=ui_font().Weight.DemiBold))
        self._sub = QLabel(subtitle)
        self._sub.setFont(ui_font(9.5))
        self._sub.setStyleSheet(f"color: {COLORS['ink_secondary']};")
        self._sub.setVisible(bool(subtitle))

        lay.addWidget(self._label)
        lay.addWidget(self._value)
        lay.addWidget(self._sub)

    def set_value(self, value: str, subtitle: str = "") -> None:
        self._value.setText(value)
        self._sub.setText(subtitle)
        self._sub.setVisible(bool(subtitle))


class CollapsibleSection(QFrame):
    """Fluid progressive-disclosure glass drawer for optional creative/brand controls."""

    reduced_motion: bool = False

    def __init__(self, title: str, subtitle: str = "", expanded: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("GlassCard")
        self._expanded = expanded
        self._title = title

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 14)
        root.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(10)
        self._toggle_btn = QPushButton()
        self._toggle_btn.setObjectName("GhostButton")
        self._toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_btn.clicked.connect(self.toggle)
        header.addWidget(self._toggle_btn)

        if subtitle:
            sub = QLabel(subtitle)
            sub.setObjectName("CaptionText")
            header.addWidget(sub)
        header.addStretch(1)
        root.addLayout(header)

        self._body = QWidget()
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(4, 4, 4, 4)
        self._body_layout.setSpacing(10)
        root.addWidget(self._body)

        self._anim = QPropertyAnimation(self._body, b"maximumHeight", self)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.setDuration(MOTION["expand"])
        self._sync_state(animate=False)

    @property
    def content_layout(self) -> QVBoxLayout:
        return self._body_layout

    def toggle(self) -> None:
        self._expanded = not self._expanded
        self._sync_state(animate=not self.reduced_motion)

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        self._sync_state(animate=False)

    def _sync_state(self, *, animate: bool) -> None:
        arrow = "▾" if self._expanded else "▸"
        self._toggle_btn.setText(f"{arrow}  {self._title}")
        target = self._body.sizeHint().height() + 24 if self._expanded else 0
        if animate:
            self._body.setVisible(True)
            self._anim.stop()
            self._anim.setStartValue(self._body.height() if self._body.isVisible() else 0)
            self._anim.setEndValue(max(240, target) if self._expanded else 0)
            try:
                self._anim.finished.disconnect()
            except RuntimeError:
                pass
            if not self._expanded:
                self._anim.finished.connect(lambda: self._body.setVisible(False))
            else:
                self._anim.finished.connect(lambda: self._body.setMaximumHeight(16777215))
            self._anim.start()
        else:
            self._body.setMaximumHeight(16777215 if self._expanded else 0)
            self._body.setVisible(self._expanded)


class DropMediaZone(QFrame):
    """Luminous glass drag-and-drop & file picker surface for raw footage."""

    files_selected = Signal(list)

    def __init__(self, aspect_hint: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(118)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(18)

        icon_wrap = QFrame()
        icon_wrap.setFixedSize(46, 46)
        icon_wrap.setStyleSheet(
            "background-color: rgba(224, 242, 254, 220); "
            "border: 1px solid rgba(125, 211, 252, 140); border-radius: 14px;"
        )
        iw = QVBoxLayout(icon_wrap)
        iw.setContentsMargins(0, 0, 0, 0)
        iw.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl = QLabel()
        icon_lbl.setPixmap(svg_icon("upload", COLORS["sky_accent"], 22).pixmap(22, 22))
        iw.addWidget(icon_lbl)
        lay.addWidget(icon_wrap)

        text_col = QVBoxLayout()
        text_col.setSpacing(3)
        title_txt = f"Drop {aspect_hint} footage, audio, or graphics here".strip()
        title = QLabel(title_txt.replace("  ", " "))
        title.setFont(ui_font(11.5, weight=ui_font().Weight.DemiBold))
        hint = QLabel("Video (MP4, MOV, MKV, WebM) · Audio (WAV, MP3, FLAC) · Images (PNG, JPEG)")
        hint.setObjectName("CaptionText")
        text_col.addWidget(title)
        text_col.addWidget(hint)
        lay.addLayout(text_col, 1)

        self._pick_btn = QPushButton("Choose Files")
        self._pick_btn.setObjectName("PrimaryPill")
        self._pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pick_btn.clicked.connect(self._browse)
        lay.addWidget(self._pick_btn)

    def _browse(self) -> None:
        from leafray_stack.runtime_paths import resolve_data_root

        paths, _ = QFileDialog.getOpenFileNames(
            self, "Add Footage to Project", str(resolve_data_root()), FILE_DIALOG_FILTER,
        )
        valid = [p for p in paths if Path(p).suffix.lower() in ALLOWLISTED_EXTENSIONS]
        if valid:
            self.files_selected.emit(valid)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            urls = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            if any(Path(p).suffix.lower() in ALLOWLISTED_EXTENSIONS for p in urls):
                self.setProperty("dragActive", True)
                self.style().polish(self)
                event.acceptProposedAction()
                return
        event.ignore()

    def dragLeaveEvent(self, event) -> None:
        self.setProperty("dragActive", False)
        self.style().polish(self)

    def dropEvent(self, event: QDropEvent) -> None:
        self.setProperty("dragActive", False)
        self.style().polish(self)
        urls = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        valid = [p for p in urls if Path(p).suffix.lower() in ALLOWLISTED_EXTENSIONS]
        if valid:
            self.files_selected.emit(valid)
            event.acceptProposedAction()


class EmptyStateView(QFrame):
    """Serene frosted-glass empty state card."""

    def __init__(
        self,
        title: str,
        body: str,
        action_label: str = "",
        on_action: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("GlassCard")
        apply_glass_shadow(self, blur=22, y_offset=6, alpha=16)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 28, 28, 28)
        lay.setSpacing(10)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        t = QLabel(title)
        t.setFont(ui_font(13, weight=ui_font().Weight.DemiBold))
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        b = QLabel(body)
        b.setObjectName("MutedText")
        b.setWordWrap(True)
        b.setAlignment(Qt.AlignmentFlag.AlignCenter)
        b.setMaximumWidth(460)
        lay.addWidget(t)
        lay.addWidget(b)

        if action_label and on_action is not None:
            btn = QPushButton(action_label)
            btn.setObjectName("PrimaryPill")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(on_action)
            lay.addSpacing(6)
            lay.addWidget(btn, alignment=Qt.AlignmentFlag.AlignCenter)
