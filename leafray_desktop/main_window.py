"""Main LeafRay autonomous desktop shell with 5-item Maily floating capsule & contextual tools."""

import json
from pathlib import Path
import secrets
from typing import Any

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSettings, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QIcon, QKeySequence, QResizeEvent, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .bridge import WorkerBridge
from .icons import brand_pixmap, svg_icon
from .orchestrator import AutonomousRunCoordinator
from .theme import (
    COLORS,
    MOTION,
    LiquidSkyBackdrop,
    apply_glass_shadow,
    apply_windows_light_titlebar,
    ui_font,
)
from .views.activity_view import ActivityView
from .views.advanced_workspace_view import AdvancedWorkspaceView
from .views.brands_view import BrandsView
from .views.home_view import NewProjectDialog
from .views.projects_view import ProjectsView
from .views.settings_view import SettingsView
from .views.studio_view import UnifiedStudioView
from .widgets.common import CollapsibleSection
from .widgets.thumbnail_cache import ThumbnailCache


class MainWindow(QMainWindow):
    """Autonomous-first LeafRay desktop application preserving authoritative worker boundaries."""

    CAPSULE_LINKS: tuple[tuple[str, str], ...] = (
        ("studio", "Studio"),
        ("projects", "Projects"),
        ("brands", "Brands"),
        ("settings", "Settings"),
    )

    def __init__(self, data_root: Path | None = None):
        super().__init__()
        self.setWindowTitle("LEAFRAY")
        self.resize(1360, 860)
        self.setMinimumSize(1024, 680)
        apply_windows_light_titlebar(self)

        self._settings = QSettings("LeafRay", "LeafRayStudio")
        self._reduced_motion = bool(self._settings.value("reduced_motion", False, type=bool))
        CollapsibleSection.reduced_motion = self._reduced_motion

        self._bridge = WorkerBridge(data_root=data_root, parent=self)
        self._thumb_cache = ThumbnailCache(self._bridge, max_entries=64)
        self._coordinator = AutonomousRunCoordinator(self._bridge, parent=self)

        self._health: dict[str, Any] | None = None
        self._catalog: dict[str, Any] = {"templates": [], "niches": {}}
        self._projects: list[dict[str, Any]] = []
        self._active_project_id: str | None = None
        self._active_intent: dict[str, Any] | None = None
        self._assets: list[dict[str, Any]] = []
        self._receipts: list[dict[str, Any]] = []
        self._timelines: list[dict[str, Any]] = []
        self._current_timeline: dict[str, Any] | None = None
        self._revisions: list[dict[str, Any]] = []
        self._jobs: list[dict[str, Any]] = []
        self._artifacts: list[dict[str, Any]] = []
        self._tracked_active_jobs: set[str] = set()
        self._current_nav_key = "studio"
        self._compact_header = False
        self._active_pct_text: str | None = None
        self._last_create_intent: dict[str, Any] | None = None
        self._last_create_mode: str = "edit"
        self._fade_anim: QPropertyAnimation | None = None

        self._build_ui()
        self._bind_signals()
        self._setup_shortcuts()

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(650)
        self._poll_timer.timeout.connect(self._poll_jobs_tick)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(lambda: self._toast_bar.setVisible(False))

        self._boot_worker()

    def _build_ui(self) -> None:
        backdrop = LiquidSkyBackdrop()
        self.setCentralWidget(backdrop)
        outer = QVBoxLayout(backdrop)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Floating Maily White Capsule Header (5 primary global items)
        header_wrap = QWidget()
        header_wrap.setFixedHeight(78)
        self._header_layout = QHBoxLayout(header_wrap)
        self._header_layout.setContentsMargins(24, 14, 24, 12)
        self._header_layout.setSpacing(12)

        # Quiet left Project Pill + New Project trigger
        brand_row = QHBoxLayout()
        brand_row.setSpacing(6)
        self._proj_combo = QComboBox()
        self._proj_combo.setFixedWidth(164)
        self._proj_combo.setToolTip("Active project")
        self._proj_combo.currentIndexChanged.connect(self._on_project_combo_changed)
        brand_row.addWidget(self._proj_combo)

        self._new_proj_btn = QPushButton()
        self._new_proj_btn.setIcon(svg_icon("plus", COLORS["ink_primary"], 14))
        self._new_proj_btn.setFixedSize(34, 34)
        self._new_proj_btn.setToolTip("New Project")
        self._new_proj_btn.setAccessibleName("New Project")
        self._new_proj_btn.setStyleSheet("border-radius: 17px; padding: 0px;")
        self._new_proj_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._new_proj_btn.clicked.connect(self._open_new_project_dialog)
        brand_row.addWidget(self._new_proj_btn)
        self._header_layout.addLayout(brand_row)

        self._header_layout.addStretch(1)

        # Center Floating White Capsule Navigation Bar: Studio | Projects | Brands | Settings | [Activity]
        pill_bar = QFrame()
        pill_bar.setObjectName("FloatingNavPill")
        pill_bar.setFixedHeight(52)
        pill_bar.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        apply_glass_shadow(pill_bar, blur=28, y_offset=8, alpha=26)
        pb_lay = QHBoxLayout(pill_bar)
        pb_lay.setContentsMargins(8, 6, 8, 6)
        pb_lay.setSpacing(4)

        logo_btn = QPushButton()
        logo_btn.setIcon(QIcon(brand_pixmap(34)))
        logo_btn.setIconSize(brand_pixmap(34).size() / 2)
        logo_btn.setFixedSize(38, 38)
        logo_btn.setStyleSheet("background: transparent; border: none; padding: 0px; border-radius: 11px;")
        logo_btn.setToolTip("LeafRay Studio")
        logo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        logo_btn.clicked.connect(lambda: self.navigate_to("studio"))
        pb_lay.addWidget(logo_btn)
        pb_lay.addSpacing(8)

        self._nav_buttons: dict[str, QPushButton] = {}
        for key, label in self.CAPSULE_LINKS:
            btn = QPushButton(label)
            btn.setObjectName("NavPill")
            btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self.navigate_to(k))
            pb_lay.addWidget(btn)
            self._nav_buttons[key] = btn

        pb_lay.addSpacing(10)
        act_btn = QPushButton("Activity")
        act_btn.setObjectName("CapsuleCta")
        act_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        act_btn.setToolTip("Render Queue & Output History")
        act_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        act_btn.clicked.connect(lambda: self.navigate_to("activity"))
        pb_lay.addWidget(act_btn)
        self._nav_buttons["activity"] = act_btn

        self._header_layout.addWidget(pill_bar)
        self._header_layout.addStretch(1)

        # Quiet contextual trigger for Optional Manual Advanced Workspace
        adv_pill = QPushButton("Manual Editor")
        adv_pill.setObjectName("IconPill")
        adv_pill.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        adv_pill.setToolTip("Optional Advanced Editing Workspace (Library, Analysis, Timeline, Styles)")
        adv_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        adv_pill.clicked.connect(lambda: self.navigate_to("advanced"))
        apply_glass_shadow(adv_pill, blur=16, y_offset=4, alpha=14)
        self._nav_buttons["advanced"] = adv_pill
        self._header_layout.addWidget(adv_pill)

        outer.addWidget(header_wrap)

        # Floating non-blocking notification pill
        self._toast_wrap = QWidget()
        tw_lay = QHBoxLayout(self._toast_wrap)
        tw_lay.setContentsMargins(24, 2, 24, 4)
        self._toast_bar = QFrame()
        self._toast_bar.setVisible(False)
        apply_glass_shadow(self._toast_bar, blur=18, y_offset=4, alpha=16)
        tb_lay = QHBoxLayout(self._toast_bar)
        tb_lay.setContentsMargins(16, 7, 12, 7)
        self._toast_lbl = QLabel("")
        self._toast_lbl.setFont(ui_font(10, weight=ui_font().Weight.Medium))
        tb_lay.addWidget(self._toast_lbl, 1)
        close_t = QPushButton("Dismiss")
        close_t.setObjectName("GhostButton")
        close_t.clicked.connect(lambda: self._toast_bar.setVisible(False))
        tb_lay.addWidget(close_t)
        tw_lay.addStretch(1)
        tw_lay.addWidget(self._toast_bar)
        tw_lay.addStretch(1)
        outer.addWidget(self._toast_wrap)

        # Views Stack
        self._stack = QStackedWidget()
        self._studio_view = UnifiedStudioView(self._thumb_cache)
        saved_llm = str(self._settings.value("llm_backend", "llama_cpp") or "llama_cpp")
        self._studio_view.set_llm_backend(saved_llm)
        saved_choices_raw = str(self._settings.value("creative_choices_json", "") or "")
        if saved_choices_raw:
            try:
                self._studio_view.set_creative_choices(json.loads(saved_choices_raw))
            except Exception:
                pass
        self._projects_view = ProjectsView()
        self._brands_view = BrandsView()
        self._activity_view = ActivityView()
        self._settings_view = SettingsView()
        self._settings_view.set_reduced_motion(self._reduced_motion)
        self._settings_view.set_llm_backend(saved_llm)
        self._advanced_view = AdvancedWorkspaceView(self._thumb_cache)

        # Contextual & backward-compatible attribute aliases preserving every workspace hook
        self._home_view = self._studio_view
        self._create_view = self._studio_view
        self._media_view = self._advanced_view.media_view
        self._analysis_view = self._advanced_view.analysis_view
        self._timeline_view = self._advanced_view.timeline_view
        self._styles_view = self._advanced_view.styles_view
        self._queue_view = self._activity_view.queue_view
        self._outputs_view = self._activity_view.outputs_view
        self._engine_view = self._settings_view.engine_view

        self._studio_view.set_brands(self._brands_view.brands())

        self._view_map: dict[str, QWidget] = {
            "studio": self._studio_view,
            "projects": self._projects_view,
            "brands": self._brands_view,
            "activity": self._activity_view,
            "settings": self._settings_view,
            "advanced": self._advanced_view,
        }
        for w in self._view_map.values():
            self._stack.addWidget(w)

        outer.addWidget(self._stack, 1)
        self.navigate_to("studio", animate=False)
        self.setFocus()

    def _bind_signals(self) -> None:
        self._bridge.worker_error.connect(lambda code, msg: self.show_toast(f"{code}: {msg}", "error"))

        # Unified Autonomous Studio
        self._studio_view.import_files_requested.connect(self._import_files)
        self._studio_view.create_video_requested.connect(self._start_autonomous_production)
        self._studio_view.cancel_production_requested.connect(self._coordinator.cancel_production)
        self._studio_view.retry_production_requested.connect(self._retry_last_production)
        self._studio_view.new_creation_requested.connect(self._coordinator.reset_to_idle)
        self._studio_view.export_artifact_requested.connect(self._export_artifact)
        self._studio_view.export_nle_requested.connect(self._export_nle_timeline)
        self._studio_view.request_improvements_requested.connect(self._request_creative_improvements)
        self._studio_view.prepare_delivery_requested.connect(self._prepare_delivery)
        self._studio_view.open_advanced_requested.connect(self._open_advanced_tab)
        self._studio_view.open_projects_requested.connect(lambda: self.navigate_to("projects"))
        self._studio_view.creative_choices_changed.connect(self._on_creative_choices_changed)

        # Coordinator state updates
        self._coordinator.state_changed.connect(self._studio_view.apply_run_state)
        self._coordinator.project_data_dirty.connect(
            lambda pid: self._refresh_active_project_data() if pid == self._active_project_id else None
        )

        # Projects & Brands
        self._projects_view.open_project_requested.connect(self._open_project_and_enter_studio)
        self._projects_view.new_project_requested.connect(self._open_new_project_dialog)
        self._projects_view.enter_studio_requested.connect(self._enter_studio)

        self._brands_view.brands_updated.connect(self._studio_view.set_brands)
        self._brands_view.use_brand_in_studio_requested.connect(self._apply_brand_in_studio)

        # Optional Contextual Advanced Editor
        self._advanced_view.back_to_studio_requested.connect(lambda: self.navigate_to("studio"))
        self._media_view.import_files_requested.connect(self._import_files)
        self._media_view.generate_proxy_requested.connect(self._generate_proxy)
        self._media_view.analyze_asset_requested.connect(lambda aid: self._run_analysis(aid, "standard"))
        self._media_view.preview_asset_requested.connect(self._preview_asset)

        self._analysis_view.run_analysis_requested.connect(self._run_analysis)
        self._analysis_view.select_receipt_requested.connect(self._load_analysis_report)

        self._timeline_view.create_timeline_requested.connect(self._create_timeline)
        self._timeline_view.select_timeline_requested.connect(self._load_timeline)
        self._timeline_view.add_clip_requested.connect(self._timeline_op("timeline_add_clip"))
        self._timeline_view.trim_clip_requested.connect(self._timeline_op("timeline_trim_clip"))
        self._timeline_view.split_clip_requested.connect(self._timeline_op("timeline_split_clip"))
        self._timeline_view.reorder_clips_requested.connect(self._timeline_op("timeline_reorder"))
        self._timeline_view.set_transition_requested.connect(self._timeline_op("timeline_set_transition"))
        self._timeline_view.render_timeline_requested.connect(self._submit_timeline_render)

        self._styles_view.apply_template_requested.connect(self._apply_template_choice)

        # Activity & Settings
        self._queue_view.refresh_requested.connect(self._refresh_jobs)
        self._queue_view.cancel_job_requested.connect(self._cancel_job)
        self._outputs_view.preview_artifact_requested.connect(self._preview_artifact)
        self._outputs_view.export_artifact_requested.connect(self._export_artifact)
        self._outputs_view.export_nle_requested.connect(self._export_nle_timeline)

        self._settings_view.reduced_motion_changed.connect(self._set_reduced_motion)
        self._settings_view.operating_mode_changed.connect(self._studio_view.set_operating_mode)
        self._settings_view.llm_backend_changed.connect(self._set_llm_backend)
        self._settings_view.open_manual_tools_requested.connect(lambda: self.navigate_to("advanced"))
        self._settings_view.sync_public_memes_requested.connect(self._sync_public_memes)
        self._settings_view.sync_bollywood_memes_requested.connect(self._sync_bollywood_memes)
        self._settings_view.download_bollywood_sound_requested.connect(self._download_bollywood_sound)

    def _setup_shortcuts(self) -> None:
        keys = ("studio", "projects", "brands", "activity", "settings", "advanced")
        for idx, key in enumerate(keys):
            sc = QShortcut(QKeySequence(f"Ctrl+{idx + 1}"), self)
            sc.activated.connect(lambda k=key: self.navigate_to(k))

    def _set_reduced_motion(self, enabled: bool) -> None:
        self._reduced_motion = enabled
        self._settings.setValue("reduced_motion", enabled)
        CollapsibleSection.reduced_motion = enabled

    def _set_llm_backend(self, backend: str) -> None:
        clean = "openvino_genai" if backend == "openvino_genai" else "llama_cpp"
        self._settings.setValue("llm_backend", clean)
        self._studio_view.set_llm_backend(clean)

    def _on_creative_choices_changed(self, choices: dict[str, Any]) -> None:
        try:
            self._settings.setValue("creative_choices_json", json.dumps(choices))
        except Exception:
            pass

    def _sync_public_memes(self) -> None:
        self.show_toast("Syncing public memes to D:\\LeafRayData\\assets\\public_memes_cache...", "info")

        def _done(res: dict[str, Any]) -> None:
            self._settings_view.update_vault_status(res.get("vault"))
            sync = res.get("sync") or {}
            self.show_toast(
                f"Public memes synced: {sync.get('cached_media_count', 0)} cached locally on D:.",
                "success",
            )

        def _err(code: str, msg: str) -> None:
            self._settings_view._sync_memes_btn.setEnabled(True)
            self._settings_view._vault_badge.set_status("Offline Fallback", "planned")
            self.show_toast(f"Sync failed ({code}): {msg}", "warning")

        self._bridge.call_async("public_memes_sync", {"max_download": 24, "include_gifs": True}, _done, _err)

    def _sync_bollywood_memes(self) -> None:
        self.show_toast("Syncing Bollywood meme sounds & templates to D:\\LeafRayData\\assets\\bollywood_memes_cache...", "info")

        def _done(res: dict[str, Any]) -> None:
            self._settings_view.update_vault_status(res.get("vault"))
            sync = res.get("sync") or {}
            self.show_toast(
                f"Bollywood pack synced: {sync.get('sounds_count', 0)} sounds, {sync.get('visuals_count', 0)} visuals on D:.",
                "success",
            )

        def _err(code: str, msg: str) -> None:
            self._settings_view._sync_bollywood_btn.setEnabled(True)
            self._settings_view._vault_badge.set_status("Offline Fallback", "planned")
            self.show_toast(f"Bollywood sync failed ({code}): {msg}", "warning")

        self._bridge.call_async("bollywood_memes_sync", {"include_visuals": True, "max_visuals": 10}, _done, _err)

    def _download_bollywood_sound(self, query: str) -> None:
        self.show_toast(f"Searching & downloading Bollywood sound: '{query}'...", "info")

        def _done(res: dict[str, Any]) -> None:
            self._settings_view.update_vault_status(res.get("vault"))
            sound = res.get("sound") or {}
            if res.get("downloaded") and sound:
                self._settings_view._bollywood_query_edit.clear()
                self.show_toast(
                    f"Cached '{sound.get('title', query)}' ({sound.get('duration_s', 0)}s) on D:.",
                    "success",
                )
            else:
                self.show_toast(f"No clean MyInstants match found for '{query}'.", "warning")

        def _err(code: str, msg: str) -> None:
            self._settings_view._bollywood_dl_btn.setEnabled(True)
            self._settings_view._vault_badge.set_status("Cached on D:", "ready")
            self.show_toast(f"Bollywood download failed ({code}): {msg}", "warning")

        self._bridge.call_async("bollywood_sound_download", {"query": query, "mood_tag": "general"}, _done, _err)

    def show_toast(self, message: str, kind: str = "info") -> None:
        bg, fg, border = {
            "success": ("rgba(236, 253, 245, 242)", COLORS["success"], "rgba(5, 150, 105, 95)"),
            "error": ("rgba(254, 242, 242, 245)", COLORS["danger"], "rgba(220, 38, 38, 95)"),
            "warning": ("rgba(255, 251, 235, 242)", COLORS["warning"], "rgba(217, 119, 6, 95)"),
            "info": ("rgba(240, 249, 255, 242)", COLORS["sky_accent"], "rgba(2, 132, 199, 95)"),
        }.get(kind, ("rgba(255, 255, 255, 240)", COLORS["ink_primary"], "rgba(148, 179, 214, 120)"))
        self._toast_bar.setStyleSheet(
            f"background-color: {bg}; border: 1px solid {border}; border-radius: 999px;"
        )
        self._toast_lbl.setStyleSheet(f"color: {fg};")
        self._toast_lbl.setText(message)
        self._toast_bar.setVisible(True)
        self._toast_timer.start(4400)

    def navigate_to(self, key: str, *, animate: bool = True) -> None:
        # Seamless routing for studio aspect / contextual editor aliases
        if key == "home":
            key = "studio"
        elif key in ("vertical", "landscape"):
            self._studio_view.set_studio_format("9:16" if key == "vertical" else "16:9")
            key = "studio"
        elif key in ("media", "analysis", "timeline", "styles"):
            self._advanced_view.show_tab(key)
            key = "advanced"

        if key not in self._view_map:
            return
        self._current_nav_key = key
        target = self._view_map[key]
        self._stack.setCurrentWidget(target)

        for k, btn in self._nav_buttons.items():
            active = k == key
            btn.setProperty("active", active)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        if animate and not self._reduced_motion:
            eff = QGraphicsOpacityEffect(target)
            target.setGraphicsEffect(eff)
            anim = QPropertyAnimation(eff, b"opacity", self)
            anim.setDuration(MOTION["page"])
            anim.setStartValue(0.35)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.finished.connect(lambda w=target: w.setGraphicsEffect(None))
            self._fade_anim = anim
            anim.start()

    def _open_advanced_tab(self, tab: str) -> None:
        self._advanced_view.show_tab(tab)
        self.navigate_to("advanced")

    def _enter_studio(self, ratio: str, mode: str) -> None:
        self._studio_view._on_hero_select_studio(ratio, mode)
        self.navigate_to("studio")

    def _open_project_and_enter_studio(self, project_id: str) -> None:
        self.open_project(project_id)
        self.navigate_to("studio")

    def _apply_brand_in_studio(self, brand: dict[str, Any]) -> None:
        self._studio_view.apply_brand_profile(brand)
        self.navigate_to("studio")
        self.show_toast(f"Applied brand '{brand['name']}'.", "info")

    # --- Autonomous Production Flow ---

    def _start_autonomous_production(self, intent: dict[str, Any], mode: str) -> None:
        pid = self._ensure_active_project(intent.get("aspect_ratio", "16:9"))
        if not pid:
            return
        self._last_create_intent = dict(intent)
        self._last_create_mode = mode
        self._coordinator.start_production(
            project_id=pid,
            intent=intent,
            mode=mode,
            assets=self._assets,
            approved_external_review=self._studio_view.take_external_review_approval(),
        )

    def _retry_last_production(self) -> None:
        intent = self._last_create_intent or self._studio_view.collect_intent()
        self._start_autonomous_production(intent, self._last_create_mode)

    def _request_creative_improvements(self, notes: str) -> None:
        intent = dict(self._last_create_intent or self._studio_view.collect_intent())
        intent["improvement_notes"] = (notes or "Refine pacing, visual polish, and typography clarity.").strip()[:600]
        self.show_toast("Starting AI-directed creative improvement pass...", "info")
        self._start_autonomous_production(intent, "edit")

    # --- Startup & Project Lifecycle ---

    def _boot_worker(self) -> None:
        try:
            self._health = self._bridge.start()
            self._catalog = self._bridge.call_sync("templates_catalog")
            self._studio_view.set_catalog(self._catalog)
            self._styles_view.set_catalog(self._catalog)
            self._settings_view.update_health(self._health, self._bridge.worker_pid)
            self._bridge.call_async(
                "asset_vault_status",
                {},
                lambda res: self._settings_view.update_vault_status(res.get("vault")),
                lambda _c, _m: None,
            )
            self._refresh_projects(restore_last=True)
            self._refresh_jobs()
        except Exception as exc:
            self.show_toast(f"Could not initialize local engine: {exc}", "error")

    def _ensure_active_project(self, aspect_hint: str = "16:9") -> str | None:
        if self._active_project_id:
            return self._active_project_id
        slug = f"studio-{secrets.token_hex(3)}"
        title = "Vertical Reel" if aspect_hint == "9:16" else "Landscape Video"
        try:
            self._bridge.call_sync("project_create", {"project_id": slug, "name": title})
            self._active_project_id = slug
            self._refresh_projects()
            return slug
        except Exception as exc:
            self.show_toast(f"Could not create project: {exc}", "error")
            return None

    def _refresh_projects(self, *, restore_last: bool = False) -> None:
        res = self._bridge.call_sync("project_list", {"limit": 100})
        self._projects = res.get("projects", [])
        self._proj_combo.blockSignals(True)
        self._proj_combo.clear()
        if not self._projects:
            self._proj_combo.addItem("No Active Project", "")
        else:
            for p in self._projects:
                self._proj_combo.addItem(p["name"], p["project_id"])
        self._proj_combo.blockSignals(False)

        target_pid = self._active_project_id
        if restore_last:
            saved = str(self._settings.value("last_project_id", "") or "")
            if saved and any(p["project_id"] == saved for p in self._projects):
                target_pid = saved
            elif self._projects:
                target_pid = self._projects[0]["project_id"]

        if target_pid and any(p["project_id"] == target_pid for p in self._projects):
            idx = self._proj_combo.findData(target_pid)
            if idx >= 0:
                self._proj_combo.setCurrentIndex(idx)
            self.open_project(target_pid)
        else:
            self._active_project_id = None
            self._coordinator.show_project(None)
            self._sync_views()

    def _on_project_combo_changed(self, _idx: int) -> None:
        pid = self._proj_combo.currentData()
        if pid and pid != self._active_project_id:
            self.open_project(pid)

    def _open_new_project_dialog(self) -> None:
        dlg = NewProjectDialog(self._studio_view._aspect, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        pid, name = dlg.values()
        try:
            self._bridge.call_sync("project_create", {"project_id": pid, "name": name})
            self.show_toast(f"Created project '{name}'.", "success")
            self._active_project_id = pid
            self._coordinator.reset_to_idle()
            self._refresh_projects()
            self.navigate_to("studio")
        except Exception as exc:
            self.show_toast(f"Project creation failed: {exc}", "error")

    def open_project(self, project_id: str) -> None:
        if self._active_project_id != project_id:
            self._last_create_intent = None
            self._last_create_mode = "edit"
        self._active_project_id = project_id
        self._settings.setValue("last_project_id", project_id)
        idx = self._proj_combo.findData(project_id)
        if idx >= 0 and self._proj_combo.currentIndex() != idx:
            self._proj_combo.blockSignals(True)
            self._proj_combo.setCurrentIndex(idx)
            self._proj_combo.blockSignals(False)
        self._refresh_active_project_data()
        self._coordinator.show_project(project_id)

    def _refresh_active_project_data(self) -> None:
        pid = self._active_project_id
        if not pid:
            return
        try:
            pinfo = self._bridge.call_sync("project_get", {"project_id": pid})
            self._active_intent = pinfo.get("creative_intent")
            self._assets = self._bridge.call_sync("media_list", {"project_id": pid}).get("assets", [])
            self._receipts = self._bridge.call_sync("analysis_list", {"project_id": pid}).get("analyses", [])
            self._timelines = self._bridge.call_sync("timeline_list", {"project_id": pid}).get("timelines", [])
            if self._timelines:
                cur_id = self._current_timeline["timeline_id"] if self._current_timeline else None
                match = next((t for t in self._timelines if t["timeline_id"] == cur_id), self._timelines[0])
                tl_res = self._bridge.call_sync("timeline_get", {"project_id": pid, "timeline_id": match["timeline_id"]})
                self._current_timeline = tl_res["timeline"]
                self._revisions = tl_res["revisions"]
            else:
                self._current_timeline = None
                self._revisions = []
            self._artifacts = self._bridge.call_sync("artifact_list", {"project_id": pid}).get("artifacts", [])
            self._refresh_jobs()
            self._sync_views()
        except Exception as exc:
            self.show_toast(f"Failed loading project state: {exc}", "error")

    def _sync_views(self) -> None:
        self._projects_view.set_projects(self._projects, self._active_project_id)
        pname = next((p["name"] for p in self._projects if p["project_id"] == self._active_project_id), "LeafRay Project")
        self._studio_view.load_project_state(self._active_project_id, pname, self._active_intent, self._assets)
        self._media_view.set_assets(self._active_project_id, self._assets)
        self._analysis_view.set_assets_and_receipts(self._assets, self._receipts)
        default_aspect = (self._active_intent or {}).get("aspect_ratio", "16:9")
        self._timeline_view.set_state(
            self._active_project_id, self._assets, self._timelines,
            self._current_timeline, self._revisions, default_aspect=default_aspect,
        )
        tpl_id = (self._active_intent or {}).get("template_id", "ai-auto-director")
        self._styles_view.set_catalog(self._catalog, active_template_id=tpl_id)
        self._outputs_view.set_artifacts(self._artifacts)

    # --- Contextual / Manual Operations ---

    def _import_files(self, paths: list[str]) -> None:
        pid = self._ensure_active_project(self._studio_view._aspect)
        if not pid:
            return
        queue = list(paths)
        imported = 0

        def _next() -> None:
            nonlocal imported
            if not queue:
                self.show_toast(f"Added {imported} file(s) to project.", "success")
                self._refresh_active_project_data()
                return
            path = queue.pop(0)
            self._bridge.call_async(
                "media_import",
                {"project_id": pid, "source_path": path},
                lambda _res: (_inc(), _next()),
                lambda code, msg: (self.show_toast(f"Could not import ({code}): {msg}", "error"), _next()),
            )

        def _inc() -> None:
            nonlocal imported
            imported += 1

        self.show_toast(f"Importing {len(paths)} file(s)...", "info")
        _next()

    def _generate_proxy(self, asset_id: str) -> None:
        pid = self._active_project_id
        if not pid:
            return
        self.show_toast("Preparing 540p edit proxy...", "info")

        def _ok(res: dict[str, Any]) -> None:
            p = res["proxy"]
            self.show_toast(f"540p proxy ready ({p['width']}×{p['height']}).", "success")
            self._refresh_active_project_data()

        self._bridge.call_async("media_generate_proxy", {"project_id": pid, "asset_id": asset_id}, _ok)

    def _preview_asset(self, asset_id: str) -> None:
        pid = self._active_project_id
        if not pid:
            return
        self._bridge.call_async(
            "media_preview_source",
            {"project_id": pid, "asset_id": asset_id},
            self._media_view.load_preview_source,
        )

    def _apply_template_choice(self, template_id: str, aspect: str) -> None:
        self._studio_view.set_studio_format(aspect)
        self._studio_view.select_template(template_id)
        self.navigate_to("studio")
        self.show_toast(f"Selected style '{template_id.replace('-', ' ').title()}'.", "info")

    def _run_analysis(self, asset_id: str, sampling: str) -> None:
        pid = self._active_project_id
        if not pid:
            return
        try:
            res = self._bridge.call_sync("analysis_submit", {
                "project_id": pid,
                "asset_id": asset_id,
                "sampling": sampling,
            })
            job = res["job"]
            self._tracked_active_jobs.add(job["job_id"])
            self._poll_timer.start()
            self._refresh_jobs()
            self._open_advanced_tab("analysis")
            self.show_toast("Analyzing footage shots and audio rhythm...", "info")
        except Exception as exc:
            self.show_toast(f"Analysis failed to start: {exc}", "error")

    def _load_analysis_report(self, analysis_id: str) -> None:
        pid = self._active_project_id
        if not pid:
            return
        self._bridge.call_async(
            "analysis_get",
            {"project_id": pid, "analysis_id": analysis_id},
            lambda res: self._analysis_view.load_report(res["report"]),
        )

    def _create_timeline(self, cfg: dict[str, Any]) -> None:
        pid = self._active_project_id
        if not pid:
            return
        try:
            res = self._bridge.call_sync("timeline_create", {"project_id": pid, **cfg})
            self._current_timeline = res["timeline"]
            self._revisions = res["revisions"]
            self._refresh_active_project_data()
            self.show_toast(f"Created sequence '{self._current_timeline['name']}'.", "success")
        except Exception as exc:
            self.show_toast(f"Could not create sequence: {exc}", "error")

    def _load_timeline(self, timeline_id: str, revision: int | None) -> None:
        pid = self._active_project_id
        if not pid:
            return
        params: dict[str, Any] = {"project_id": pid, "timeline_id": timeline_id}
        if revision is not None:
            params["revision"] = revision
        try:
            res = self._bridge.call_sync("timeline_get", params)
            self._current_timeline = res["timeline"]
            self._revisions = res["revisions"]
            self._sync_views()
        except Exception as exc:
            self.show_toast(f"Could not load sequence version: {exc}", "error")

    def _timeline_op(self, method: str):
        def _handler(params: dict[str, Any]) -> None:
            try:
                res = self._bridge.call_sync(method, params)
                self._current_timeline = res["timeline"]
                self._revisions = res["revisions"]
                self._refresh_active_project_data()
            except Exception as exc:
                self.show_toast(f"Sequence edit failed: {exc}", "error")
        return _handler

    def _submit_timeline_render(self, timeline_id: str, mode: str, revision: int | None) -> None:
        pid = self._active_project_id
        if not pid:
            return
        try:
            res = self._bridge.call_sync("timeline_render", {
                "project_id": pid,
                "timeline_id": timeline_id,
                "mode": mode,
                "revision": revision,
            })
            job = res["job"]
            self._tracked_active_jobs.add(job["job_id"])
            self._poll_timer.start()
            self._refresh_jobs()
            self.show_toast(f"Rendering {mode}...", "info")
        except Exception as exc:
            self.show_toast(f"Could not start render: {exc}", "error")

    def _cancel_job(self, project_id: str, job_id: str) -> None:
        try:
            self._bridge.call_sync("job_cancel", {"project_id": project_id, "job_id": job_id})
            self.show_toast("Cancelling task...", "warning")
            self._refresh_jobs()
        except Exception as exc:
            self.show_toast(f"Cancel failed: {exc}", "error")

    def _preview_artifact(self, project_id: str, artifact_id: str) -> None:
        self._bridge.call_async(
            "artifact_preview_path",
            {"project_id": project_id, "artifact_id": artifact_id},
            lambda res: self._outputs_view.load_artifact_preview(
                res["path"],
                "Preview" if res["artifact"]["kind"] == "timeline_preview" else "Final Master",
            ),
        )

    def _prepare_delivery(self, project_id: str, artifact_id: str) -> None:
        from .views.delivery_draft import show_delivery_draft

        self.show_toast("Preparing the thumbnail and metadata draft", "info")
        self._bridge.call_async(
            "final_delivery_prepare", {"project_id": project_id, "artifact_id": artifact_id},
            lambda draft: show_delivery_draft(self, draft) if self._active_project_id == project_id else None,
            lambda _code, message: self.show_toast(message, "error"),
        )

    def _export_artifact(self, project_id: str, artifact_id: str, dest_path: str) -> None:
        def _exported(res: dict[str, Any]) -> None:
            exported = res["exported_path"]
            self._studio_view.mark_exported_path(exported)
            self.show_toast(f"Saved video to {exported}", "success")

        self._bridge.call_async(
            "artifact_export_copy",
            {"project_id": project_id, "artifact_id": artifact_id, "dest_path": dest_path},
            _exported,
            lambda code, message: self.show_toast(
                "Choose a new filename or output location." if code == "DENIED" else message, "error"
            ),
        )

    def _export_nle_timeline(self, project_id: str, artifact_id: str, dest_path: str, fmt: str) -> None:
        self._bridge.call_async(
            "artifact_export_nle",
            {"project_id": project_id, "artifact_id": artifact_id, "dest_path": dest_path, "fmt": fmt},
            lambda res: self.show_toast(f"Exported NLE timeline ({res['fmt'].upper()}) to {res['exported_path']}", "success"),
            lambda code, message: self.show_toast(
                "Choose a new filename or output location." if code == "DENIED" else message, "error"
            ),
        )

    # --- Job Polling ---

    def _refresh_jobs(self) -> None:
        if not self._bridge.is_connected:
            return
        res = self._bridge.call_sync("job_list", {"limit": 80})
        self._jobs = res.get("jobs", [])
        self._queue_view.set_jobs(self._jobs)

        active = [j for j in self._jobs if j["status"] in ("queued", "running", "blocked", "cancellation_requested")]
        for j in active:
            self._tracked_active_jobs.add(j["job_id"])

        if active:
            pct = int(round(active[0].get("progress", 0.0) * 100))
            self._active_pct_text = f"{pct}%"
            if not self._poll_timer.isActive():
                self._poll_timer.start()
        else:
            self._active_pct_text = None
            if self._poll_timer.isActive():
                self._poll_timer.stop()
        self._update_utility_labels()

    def _update_utility_labels(self) -> None:
        compact = self._compact_header
        self._header_layout.setContentsMargins(14 if compact else 24, 14, 14 if compact else 24, 12)
        self._header_layout.setSpacing(6 if compact else 12)
        self._proj_combo.setFixedWidth(120 if compact else 164)
        act_btn = self._nav_buttons["activity"]
        act_btn.setText(f"Activity {self._active_pct_text}" if self._active_pct_text else "Activity")
        self._nav_buttons["advanced"].setText("Manual" if compact else "Manual Editor")
        for key, _ in self.CAPSULE_LINKS:
            btn = self._nav_buttons[key]
            btn.setStyleSheet("padding: 6px 8px;" if compact else "")

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        should_compact = event.size().width() < 1150
        if should_compact != self._compact_header:
            self._compact_header = should_compact
            self._update_utility_labels()

    def _poll_jobs_tick(self) -> None:
        if not self._bridge.is_connected:
            self._poll_timer.stop()
            return
        try:
            self._refresh_jobs()
            finished_now = [
                j for j in self._jobs
                if j["job_id"] in self._tracked_active_jobs and j["status"] in ("succeeded", "failed", "cancelled", "interrupted")
            ]
            if finished_now:
                for j in finished_now:
                    self._tracked_active_jobs.discard(j["job_id"])
                    if j["status"] == "succeeded":
                        if j["task_type"] == "timeline_render" and j.get("result"):
                            art_id = j["result"].get("artifact_id")
                            if art_id and j["project_id"] == self._active_project_id:
                                self._bridge.call_async(
                                    "artifact_preview_path",
                                    {"project_id": j["project_id"], "artifact_id": art_id},
                                    lambda res, jmode=j["result"].get("mode", "render"): self._timeline_view.load_render_preview(
                                        res["path"], f"{jmode.capitalize()} Ready"
                                    ),
                                )
                        elif j["task_type"] == "footage_analysis" and j.get("result"):
                            aid = j["result"].get("analysis_id")
                            if aid and j["project_id"] == self._active_project_id:
                                self._load_analysis_report(aid)
                self._refresh_active_project_data()
            if self._health:
                self._health = self._bridge.call_sync("worker_health")
                self._settings_view.update_health(self._health, self._bridge.worker_pid)
        except Exception:
            pass

    def closeEvent(self, event: QCloseEvent) -> None:
        self._poll_timer.stop()
        self._coordinator._poll_timer.stop()
        # Stop the bridge before releasing players. Qt may dispatch queued callbacks
        # while detaching the sinks, and those callbacks must not reopen a source.
        self._bridge.stop()
        for player in (
            self._studio_view._del_player,
            self._media_view._player,
            self._timeline_view._player,
            self._outputs_view._player,
        ):
            player.release_handles()
        super().closeEvent(event)
