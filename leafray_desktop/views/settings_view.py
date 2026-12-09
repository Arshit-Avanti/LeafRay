"""Settings: Operating Modes, Preferences & RSI Hooks, Antigravity & AI Providers, Engine Diagnostics."""

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..theme import apply_glass_shadow, rounded_display_font, ui_font
from ..widgets.common import SegmentedControl, StatusBadge, format_bytes
from .engine_view import EngineStatusView


class SettingsView(QWidget):
    """Preferences, Operating Modes, Antigravity/AI Providers, and Engine Diagnostics."""

    reduced_motion_changed = Signal(bool)
    operating_mode_changed = Signal(str)  # "autonomous" | "assisted" | "manual"
    open_manual_tools_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(36, 14, 36, 24)
        root.setSpacing(18)

        hdr = QHBoxLayout()
        t_col = QVBoxLayout()
        t_col.setSpacing(2)
        title = QLabel("Settings & Integrations")
        title.setFont(rounded_display_font(23))
        sub = QLabel("Operating modes, privacy controls, provider contracts, and local engine diagnostics.")
        sub.setObjectName("MutedText")
        t_col.addWidget(title)
        t_col.addWidget(sub)
        hdr.addLayout(t_col, 1)

        self._seg = SegmentedControl([
            ("prefs", "Modes && Privacy"),
            ("providers", "Antigravity && AI"),
            ("diag", "Engine Diagnostics"),
        ])
        self._seg.changed.connect(self._on_tab)
        hdr.addWidget(self._seg, alignment=Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(hdr)

        self._stack = QStackedWidget()
        root.addWidget(self._stack, 1)

        # ---------------------------------------------------------------------
        # Tab 1: Operating Modes, Privacy, Accessibility & Controlled RSI
        # ---------------------------------------------------------------------
        prefs_scroll = QScrollArea()
        prefs_scroll.setWidgetResizable(True)
        prefs_body = QWidget()
        prefs_body.setObjectName("WhiteScrollBody")
        prefs_scroll.setWidget(prefs_body)
        pl = QVBoxLayout(prefs_body)
        pl.setContentsMargins(4, 8, 4, 24)
        pl.setSpacing(16)

        c_mode = QFrame()
        c_mode.setObjectName("GlassCard")
        apply_glass_shadow(c_mode, blur=18, y_offset=5, alpha=14)
        lm = QVBoxLayout(c_mode)
        lm.setContentsMargins(20, 18, 20, 18)
        lm.setSpacing(10)
        lm.addWidget(QLabel("Operating Mode"))
        self._op_seg = SegmentedControl([
            ("autonomous", "Fully Autonomous (Default)"),
            ("assisted", "AI-Assisted"),
            ("manual", "Professional Manual Editing"),
        ])
        self._op_seg.changed.connect(self._on_op_mode)
        lm.addWidget(self._op_seg, alignment=Qt.AlignmentFlag.AlignLeft)
        m_desc = QLabel(
            "Fully Autonomous completes all supported stages after Create Video. "
            "AI-Assisted opens optional creative/niche controls. Professional Manual opens the contextual timeline workspace."
        )
        m_desc.setObjectName("MutedText")
        m_desc.setWordWrap(True)
        lm.addWidget(m_desc)
        pl.addWidget(c_mode)

        c1 = QFrame()
        c1.setObjectName("GlassCard")
        apply_glass_shadow(c1, blur=18, y_offset=5, alpha=14)
        l1 = QVBoxLayout(c1)
        l1.setContentsMargins(20, 18, 20, 18)
        l1.setSpacing(8)
        l1.addWidget(QLabel("Privacy & Local Execution"))
        l1.addWidget(StatusBadge("100% Local Processing Active  ·  ₹0 Additional Spend", "ready"), alignment=Qt.AlignmentFlag.AlignLeft)
        p1 = QLabel(
            "• Raw footage, proxies, thumbnails, analyses, and exports remain strictly on this machine.\n"
            "• Private footage is never silently transmitted to external providers.\n"
            "• External YouTube publishing remains disabled until explicitly authorized (defaults to Private)."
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
        l2.addWidget(QLabel("Accessibility & Optional Learning Preferences (RSI)"))
        self._reduced_chk = QCheckBox("Reduce interface animations and page transitions")
        self._reduced_chk.toggled.connect(self.reduced_motion_changed.emit)
        self._rsi_chk = QCheckBox("Opt in to non-intrusive preference feedback tracking (future RSI — off by default)")
        self._rsi_chk.setEnabled(False)
        l2.addWidget(self._reduced_chk)
        l2.addWidget(self._rsi_chk)
        kb = QLabel(
            "Keyboard shortcuts: Ctrl+1..5 switch global views · Space plays/pauses video · "
            "Left/Right seek ±250 ms · M toggles mute."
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

        # ---------------------------------------------------------------------
        # Tab 2: Antigravity & AI API Integration Experience (Section 13)
        # ---------------------------------------------------------------------
        prov_scroll = QScrollArea()
        prov_scroll.setWidgetResizable(True)
        prov_body = QWidget()
        prov_body.setObjectName("WhiteScrollBody")
        prov_scroll.setWidget(prov_body)
        pvl = QVBoxLayout(prov_body)
        pvl.setContentsMargins(4, 8, 4, 24)
        pvl.setSpacing(14)

        providers = [
            (
                "Local Deterministic Worker & FFmpeg Sandbox",
                "Connected (Authoritative)",
                "ready",
                "Executes media ingestion, 540p proxies, source-clock shot/audio analysis, revisioned timelines, "
                "Intel QSV hardware encoding, and CPU fallback at ₹0 API cost.",
                False,
            ),
            (
                "Antigravity Runtime Orchestration",
                "Contract Defined · Not Connected",
                "planned",
                "Future Codex integration for multi-step creative planning & niche inference. "
                "Existing subscriptions do not automatically grant external API quota; explicit authorization is required.",
                True,
            ),
            (
                "Authorized External AI APIs",
                "Disconnected · Explicit Opt-In Only",
                "planned",
                "Zero API keys or secrets are stored or logged in the desktop shell. Private clips stay local unless "
                "a user explicitly authorizes a bounded request after Codex backend integration.",
                True,
            ),
            (
                "Local Vision & Speech Models (OpenVINO / Faster-Whisper)",
                "Missing · Planned Codex Dependency",
                "planned",
                "Required for automatic subject/face/object tagging, semantic niche classification, and multilingual captions. "
                "Unavailable models fall back cleanly to local heuristics without blocking rendering.",
                False,
            ),
        ]
        for pname, status_txt, badge_var, desc, can_test in providers:
            card = QFrame()
            card.setObjectName("GlassCard")
            apply_glass_shadow(card, blur=18, y_offset=5, alpha=14)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(20, 16, 20, 16)
            cl.setSpacing(8)
            row = QHBoxLayout()
            nl = QLabel(pname)
            nl.setFont(ui_font(11.5, weight=ui_font().Weight.DemiBold))
            row.addWidget(nl, 1)
            row.addWidget(StatusBadge(status_txt, badge_var))
            cl.addLayout(row)
            dl = QLabel(desc)
            dl.setObjectName("MutedText")
            dl.setWordWrap(True)
            cl.addWidget(dl)
            if can_test:
                foot = QHBoxLayout()
                foot.addWidget(StatusBadge("Fallback: Local Deterministic Execution", "sky"))
                foot.addStretch(1)
                auth_btn = QPushButton("Configure Authorization (Requires Codex Backend)")
                auth_btn.setEnabled(False)
                foot.addWidget(auth_btn)
                cl.addLayout(foot)
            pvl.addWidget(card)
        pvl.addStretch(1)

        self.engine_view = EngineStatusView()
        self._stack.addWidget(prefs_scroll)
        self._stack.addWidget(prov_scroll)
        self._stack.addWidget(self.engine_view)

    def _on_tab(self, key: str) -> None:
        idx = {"prefs": 0, "providers": 1, "diag": 2}.get(key, 0)
        self._stack.setCurrentIndex(idx)

    def _on_op_mode(self, mode: str) -> None:
        self.operating_mode_changed.emit(mode)
        if mode == "manual":
            self.open_manual_tools_requested.emit()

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
