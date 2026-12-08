"""Liquid Sky Settings & Preferences + Advanced Engine Diagnostics container."""

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..theme import apply_glass_shadow, rounded_display_font
from ..widgets.common import SegmentedControl, StatusBadge, format_bytes
from .engine_view import EngineStatusView


class SettingsView(QWidget):
    """Preferences, privacy controls, accessibility (reduced motion), and Engine Diagnostics."""

    reduced_motion_changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(36, 14, 36, 24)
        root.setSpacing(18)

        hdr = QHBoxLayout()
        t_col = QVBoxLayout()
        t_col.setSpacing(2)
        title = QLabel("Settings & Diagnostics")
        title.setFont(rounded_display_font(23))
        sub = QLabel("Privacy defaults, accessibility preferences, and local engine diagnostics.")
        sub.setObjectName("MutedText")
        t_col.addWidget(title)
        t_col.addWidget(sub)
        hdr.addLayout(t_col, 1)

        self._seg = SegmentedControl([
            ("prefs", "Preferences && Privacy"),
            ("diag", "Engine Diagnostics"),
        ])
        self._seg.changed.connect(self._on_tab)
        hdr.addWidget(self._seg, alignment=Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(hdr)

        self._stack = QStackedWidget()
        root.addWidget(self._stack, 1)

        # Tab 1: Preferences & Privacy
        prefs_scroll = QScrollArea()
        prefs_scroll.setWidgetResizable(True)
        prefs_body = QWidget()
        prefs_scroll.setWidget(prefs_body)
        pl = QVBoxLayout(prefs_body)
        pl.setContentsMargins(4, 8, 4, 24)
        pl.setSpacing(16)

        c1 = QFrame()
        c1.setObjectName("GlassCard")
        apply_glass_shadow(c1, blur=18, y_offset=5, alpha=14)
        l1 = QVBoxLayout(c1)
        l1.setContentsMargins(20, 18, 20, 18)
        l1.setSpacing(8)
        l1.addWidget(QLabel("Privacy & Local Processing"))
        l1.addWidget(StatusBadge("100% Local Processing Active  ·  Zero Spend", "ready"), alignment=Qt.AlignmentFlag.AlignLeft)
        p1 = QLabel(
            "• Your raw clips, thumbnails, analyses, and exports stay on this machine.\n"
            "• No automatic cloud uploads, remote scripts, or paid API dependencies.\n"
            "• Publishing integrations remain off until you explicitly configure and approve them."
        )
        p1.setObjectName("MutedText")
        p1.setWordWrap(True)
        l1.addWidget(p1)
        pl.addWidget(c1)

        c2 = QFrame()
        c2.setObjectName("GlassCard")
        apply_glass_shadow(c2, blur=18, y_offset=5, alpha=14)
        l2 = QVBoxLayout(c2)
        l2.setContentsMargins(20, 18, 20, 18)
        l2.setSpacing(10)
        l2.addWidget(QLabel("Accessibility & Motion"))
        self._reduced_chk = QCheckBox("Reduce interface animations and page transitions")
        self._reduced_chk.toggled.connect(self.reduced_motion_changed.emit)
        l2.addWidget(self._reduced_chk)
        kb = QLabel(
            "Keyboard shortcuts: Ctrl+1..8 switch views · Space plays/pauses preview · "
            "Left/Right arrows nudge 250 ms · M toggles mute."
        )
        kb.setObjectName("CaptionText")
        kb.setWordWrap(True)
        l2.addWidget(kb)
        pl.addWidget(c2)

        c3 = QFrame()
        c3.setObjectName("GlassCard")
        apply_glass_shadow(c3, blur=18, y_offset=5, alpha=14)
        l3 = QVBoxLayout(c3)
        l3.setContentsMargins(20, 18, 20, 18)
        l3.setSpacing(8)
        l3.addWidget(QLabel("Project & Media Safety Limits"))
        self._policy_lbl = QLabel("Loading safety limits...")
        self._policy_lbl.setObjectName("MutedText")
        self._policy_lbl.setWordWrap(True)
        l3.addWidget(self._policy_lbl)
        pl.addWidget(c3)
        pl.addStretch(1)

        self.engine_view = EngineStatusView()
        self._stack.addWidget(prefs_scroll)
        self._stack.addWidget(self.engine_view)

    def _on_tab(self, key: str) -> None:
        self._stack.setCurrentIndex(0 if key == "prefs" else 1)

    def set_reduced_motion(self, enabled: bool) -> None:
        self._reduced_chk.blockSignals(True)
        self._reduced_chk.setChecked(enabled)
        self._reduced_chk.blockSignals(False)

    def update_health(self, health: dict[str, Any] | None, worker_pid: int | None) -> None:
        self.engine_view.update_health(health, worker_pid)
        if not health:
            return
        mp = health.get("media_policy", {})
        rp = health.get("resource_policy", {})
        self._policy_lbl.setText(
            f"Max clip size: {format_bytes(mp.get('max_media_bytes'))}  ·  "
            f"Max project size: {format_bytes(mp.get('max_project_bytes'))}  ·  "
            f"Max export size: {format_bytes(mp.get('max_output_bytes'))}\n"
            f"Free disk guard: {format_bytes(rp.get('min_free_disk_bytes'))}  ·  "
            f"Free RAM guard: {format_bytes(rp.get('min_available_ram_bytes'))}"
        )
