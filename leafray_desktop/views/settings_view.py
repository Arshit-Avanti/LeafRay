"""Settings: Operating Modes, Preferences & RSI Hooks, AI providers, Engine Diagnostics."""

import os
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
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
    """Preferences, Operating Modes, AI providers, and Engine Diagnostics."""

    reduced_motion_changed = Signal(bool)
    operating_mode_changed = Signal(str)  # "autonomous" | "assisted" | "manual"
    llm_backend_changed = Signal(str)  # "llama_cpp" | "openvino_genai"
    open_manual_tools_requested = Signal()
    sync_public_memes_requested = Signal()
    sync_bollywood_memes_requested = Signal()
    download_bollywood_sound_requested = Signal(str)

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
            ("providers", "AI Providers"),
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
        l1.addWidget(StatusBadge("Local Production by Default", "ready"), alignment=Qt.AlignmentFlag.AlignLeft)
        p1 = QLabel(
            "Original media, proxies, and exports stay local. If a production is explicitly approved for OpenRouter, "
            "its brief and bounded image previews may be sent to that provider. "
            "Use the approval only for synthetic or approved public footage."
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
        l3.addWidget(QLabel("Pro Engines & Inference Backend"))
        llm_row = QHBoxLayout()
        llm_row.addWidget(QLabel("Local LLM Backend:"))
        self._llm_combo = QComboBox()
        self._llm_combo.addItem("Qwen3.5-4B (llama.cpp CPU · Default)", "llama_cpp")
        self._llm_combo.addItem("OpenVINO GenAI (Core Ultra NPU/GPU · Experimental)", "openvino_genai")
        self._llm_combo.currentIndexChanged.connect(self._on_llm_backend)
        llm_row.addWidget(self._llm_combo, 1)
        l3.addLayout(llm_row)
        self._pro_engines_lbl = QLabel("Loading local Pro Studio engines (Kokoro TTS, BiRefNet, Depth-Anything-V2, Faster-Whisper, RapidOCR)...")
        self._pro_engines_lbl.setObjectName("MutedText")
        self._pro_engines_lbl.setWordWrap(True)
        l3.addWidget(self._pro_engines_lbl)

        l3.addWidget(QLabel("Project & Media Safety Limits"))
        self._policy_lbl = QLabel("Loading safety limits...")
        self._policy_lbl.setObjectName("MutedText")
        self._policy_lbl.setWordWrap(True)
        l3.addWidget(self._policy_lbl)
        pl.addWidget(c3)

        # Audio & Meme Vault Manager Card
        c_vault = QFrame()
        c_vault.setObjectName("GlassCard")
        apply_glass_shadow(c_vault, blur=18, y_offset=5, alpha=14)
        lv = QVBoxLayout(c_vault)
        lv.setContentsMargins(20, 18, 20, 18)
        lv.setSpacing(10)
        v_hdr = QHBoxLayout()
        v_title = QLabel("Audio & Meme Vault (D:\\LeafRayData\\assets)")
        v_title.setFont(ui_font(11.5, weight=ui_font().Weight.DemiBold))
        self._vault_badge = StatusBadge("Offline Ready", "ready")
        v_hdr.addWidget(v_title, 1)
        v_hdr.addWidget(self._vault_badge)
        lv.addLayout(v_hdr)

        self._vault_counts_lbl = QLabel("Loading asset vault counts...")
        self._vault_counts_lbl.setObjectName("MutedText")
        self._vault_counts_lbl.setWordWrap(True)
        lv.addWidget(self._vault_counts_lbl)

        self._vault_paths: dict[str, str] = {}
        v_btns = QHBoxLayout()
        v_btns.setSpacing(10)
        self._sync_memes_btn = QPushButton("Sync Public Memes Now")
        self._sync_memes_btn.setObjectName("PrimaryPill")
        self._sync_memes_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._sync_memes_btn.clicked.connect(self._on_sync_public_memes_clicked)

        self._sync_bollywood_btn = QPushButton("Sync Bollywood Meme Pack")
        self._sync_bollywood_btn.setObjectName("PearlPill")
        self._sync_bollywood_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._sync_bollywood_btn.clicked.connect(self._on_sync_bollywood_clicked)

        self._open_meme_vault_btn = QPushButton("Open My Meme Vault")
        self._open_meme_vault_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_meme_vault_btn.clicked.connect(lambda: self._open_vault_folder("user_memes"))

        self._open_music_vault_btn = QPushButton("Open My Music / SFX Folder")
        self._open_music_vault_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_music_vault_btn.clicked.connect(lambda: self._open_vault_folder("user_music"))

        v_btns.addWidget(self._sync_memes_btn)
        v_btns.addWidget(self._sync_bollywood_btn)
        v_btns.addWidget(self._open_meme_vault_btn)
        v_btns.addWidget(self._open_music_vault_btn)
        v_btns.addStretch(1)
        lv.addLayout(v_btns)

        bolly_row = QHBoxLayout()
        bolly_row.setSpacing(8)
        self._bollywood_query_edit = QLineEdit()
        self._bollywood_query_edit.setPlaceholderText("Search e.g. paisa hi paisa hoga, baburao, control uday...")
        self._bollywood_dl_btn = QPushButton("Search & Download Bollywood Sound")
        self._bollywood_dl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._bollywood_dl_btn.clicked.connect(self._on_download_bollywood_clicked)
        bolly_row.addWidget(self._bollywood_query_edit, 1)
        bolly_row.addWidget(self._bollywood_dl_btn)
        lv.addLayout(bolly_row)

        pl.addWidget(c_vault)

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
                "Local Worker and FFmpeg",
                "Default",
                "ready",
                "Analyzes footage, builds the timeline, reviews the render, and exports with Intel Quick Sync or CPU encoding.",
            ),
            (
                "OpenRouter",
                "Available per production",
                "ready",
                "Use the existing LeafRay/OpenRouter entry in Windows Credential Manager. "
                "Select the approval checkbox in Create for approved material. LeafRay verifies free-tier eligibility and price before sending requests.",
            ),
            (
                "Gemini, Groq, NVIDIA, and SambaNova",
                "Not enabled for production",
                "planned",
                "Existing Windows credential entries are preserved. Enablement requires both verified free access and successful inference. "
                "Gemini verification is limited to gemini-3.8-flash.",
            ),
        ]
        for pname, status_txt, badge_var, desc in providers:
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

    def _on_llm_backend(self, _idx: int) -> None:
        self.llm_backend_changed.emit(str(self._llm_combo.currentData() or "llama_cpp"))

    def set_llm_backend(self, backend: str) -> None:
        self._llm_combo.blockSignals(True)
        idx = self._llm_combo.findData(backend)
        if idx >= 0:
            self._llm_combo.setCurrentIndex(idx)
        self._llm_combo.blockSignals(False)

    def set_reduced_motion(self, enabled: bool) -> None:
        self._reduced_chk.blockSignals(True)
        self._reduced_chk.setChecked(enabled)
        self._reduced_chk.blockSignals(False)

    def _on_sync_public_memes_clicked(self) -> None:
        self._sync_memes_btn.setEnabled(False)
        self._vault_badge.set_status("Syncing...", "running")
        self.sync_public_memes_requested.emit()

    def _on_sync_bollywood_clicked(self) -> None:
        self._sync_bollywood_btn.setEnabled(False)
        self._vault_badge.set_status("Syncing Bollywood...", "running")
        self.sync_bollywood_memes_requested.emit()

    def _on_download_bollywood_clicked(self) -> None:
        q = self._bollywood_query_edit.text().strip()
        if not q:
            return
        self._bollywood_dl_btn.setEnabled(False)
        self._vault_badge.set_status("Downloading...", "running")
        self.download_bollywood_sound_requested.emit(q)

    def _open_vault_folder(self, key: str) -> None:
        from leafray_stack.runtime_paths import resolve_data_root

        default_map = {
            "user_memes": resolve_data_root() / "assets" / "user_memes",
            "user_music": resolve_data_root() / "assets" / "user_music",
        }
        target = Path(self._vault_paths.get(key) or default_map[key])
        target.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            try:
                os.startfile(str(target))
                return
            except Exception:
                pass
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def update_vault_status(self, vault: dict[str, Any] | None) -> None:
        self._sync_memes_btn.setEnabled(True)
        self._sync_bollywood_btn.setEnabled(True)
        self._bollywood_dl_btn.setEnabled(True)
        if not vault:
            return
        self._vault_paths = dict(vault.get("paths") or {})
        self._vault_counts_lbl.setText(
            f"CC0 SFX: {vault.get('cc0_sfx_count', 0)}  ·  "
            f"Synthesized SFX: {vault.get('synth_sfx_count', 0)}  ·  "
            f"Music Beds: {vault.get('music_beds_count', 0)}  ·  "
            f"Built-in Safe Memes: {vault.get('builtin_memes_count', 0)}\n"
            f"Cached Public Memes: {vault.get('public_memes_cached_count', 0)}  ·  "
            f"Bollywood Meme Sounds: {vault.get('bollywood_sounds_count', 0)}  ·  "
            f"Bollywood Visual Templates: {vault.get('bollywood_visuals_count', 0)}\n"
            f"User Meme Vault Items: {vault.get('user_memes_count', 0)}  ·  "
            f"Custom Music Tracks: {vault.get('user_music_count', 0)}"
        )
        self._vault_badge.set_status("Cached on D:", "ready")

    def update_health(self, health: dict[str, Any] | None, worker_pid: int | None) -> None:
        self.engine_view.update_health(health, worker_pid)
        if not health:
            return
        pe = health.get("pro_engines") or {}
        if pe:
            active_n = sum(1 for v in pe.values() if v.get("status") == "active")
            partial_n = sum(1 for v in pe.values() if v.get("status") == "partial")
            blocked_n = sum(1 for v in pe.values() if v.get("status") == "blocked")
            self._pro_engines_lbl.setText(
                f"Local Pro Studio Engines: {active_n} Active · {partial_n} Partial · {blocked_n} Blocked "
                "(See Engine Diagnostics tab for live breakdown)."
            )
        mp = health.get("media_policy", {})
        rp = health.get("resource_policy", {})
        self._policy_lbl.setText(
            f"Max clip size: {format_bytes(mp.get('max_media_bytes'))}  ·  "
            f"Max project size: {format_bytes(mp.get('max_project_bytes'))}  ·  "
            f"Max export size: {format_bytes(mp.get('max_output_bytes'))}\n"
            f"Free disk guard: {format_bytes(rp.get('min_free_disk_bytes'))}  ·  "
            f"Free RAM guard: {format_bytes(rp.get('min_available_ram_bytes'))}"
        )
