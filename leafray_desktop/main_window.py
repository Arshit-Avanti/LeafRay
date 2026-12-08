"""Main LeafRay Liquid Sky desktop shell with floating pill navigation and studio orchestration."""

from pathlib import Path
import secrets
from typing import Any

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSettings, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QKeySequence, QResizeEvent, QShortcut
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
from .theme import (
    COLORS,
    MOTION,
    LiquidSkyBackdrop,
    apply_glass_shadow,
    apply_windows_light_titlebar,
    ui_font,
)
from .views.activity_view import ActivityView
from .views.analysis_view import FootageAnalysisView
from .views.create_video_view import StudioCreationView
from .views.home_view import HomeView, NewProjectDialog
from .views.media_view import MediaLibraryView
from .views.projects_view import ProjectsView
from .views.settings_view import SettingsView
from .views.styles_view import CreativeStylesView
from .views.timeline_view import TimelineStudioView
from .widgets.common import CollapsibleSection
from .widgets.thumbnail_cache import ThumbnailCache


class MainWindow(QMainWindow):
    """Liquid Sky desktop application preserving all authoritative worker boundaries."""

    PRIMARY_NAV: tuple[tuple[str, str], ...] = (
        ("home", "Home"),
        ("vertical", "Vertical"),
        ("landscape", "Landscape"),
        ("media", "Library"),
        ("analysis", "Analysis"),
        ("timeline", "Timeline"),
        ("styles", "Styles"),
        ("projects", "Projects"),
    )
    UTILITY_NAV: tuple[tuple[str, str, str], ...] = (
        ("activity", "Activity", "activity"),
        ("settings", "Settings", "settings"),
    )

    def __init__(self, data_root: Path | None = None):
        super().__init__()
        self.setWindowTitle("LeafRay")
        self.resize(1360, 860)
        self.setMinimumSize(1024, 680)
        apply_windows_light_titlebar(self)

        self._settings = QSettings("LeafRay", "LeafRayStudio")
        self._reduced_motion = bool(self._settings.value("reduced_motion", False, type=bool))
        CollapsibleSection.reduced_motion = self._reduced_motion

        self._bridge = WorkerBridge(data_root=data_root, parent=self)
        self._thumb_cache = ThumbnailCache(self._bridge, max_entries=64)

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
        self._production_submitting = False
        self._current_nav_key = "home"
        self._compact_header = False
        self._active_pct_text: str | None = None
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

        # Floating Maily White Capsule Header
        header_wrap = QWidget()
        header_wrap.setFixedHeight(78)
        self._header_layout = QHBoxLayout(header_wrap)
        self._header_layout.setContentsMargins(24, 14, 24, 12)
        self._header_layout.setSpacing(12)

        # Quiet left Project Pill + New Project trigger
        brand_row = QHBoxLayout()
        brand_row.setSpacing(6)
        self._proj_combo = QComboBox()
        self._proj_combo.setFixedWidth(156)
        self._proj_combo.setToolTip("Active project")
        self._proj_combo.currentIndexChanged.connect(self._on_project_combo_changed)
        brand_row.addWidget(self._proj_combo)

        self._new_proj_btn = QPushButton()
        self._new_proj_btn.setIcon(svg_icon("plus", COLORS["ink_primary"], 14))
        self._new_proj_btn.setFixedSize(34, 34)
        self._new_proj_btn.setToolTip("New Project")
        self._new_proj_btn.setStyleSheet("border-radius: 17px; padding: 0px;")
        self._new_proj_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._new_proj_btn.clicked.connect(self._open_new_project_dialog)
        brand_row.addWidget(self._new_proj_btn)
        self._header_layout.addLayout(brand_row)

        self._header_layout.addStretch(1)

        # Center Maily Floating White Capsule Navigation Bar
        pill_bar = QFrame()
        pill_bar.setObjectName("FloatingNavPill")
        pill_bar.setFixedHeight(52)
        pill_bar.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        apply_glass_shadow(pill_bar, blur=28, y_offset=8, alpha=26)
        pb_lay = QHBoxLayout(pill_bar)
        pb_lay.setContentsMargins(8, 6, 8, 6)
        pb_lay.setSpacing(2)

        logo_btn = QPushButton()
        logo_btn.setIcon(svg_icon("home", "#FFFFFF", 0))  # replaced by pixmap icon below
        logo_btn.setIconSize(brand_pixmap(34).size() / 2)
        from PySide6.QtGui import QIcon
        logo_btn.setIcon(QIcon(brand_pixmap(34)))
        logo_btn.setFixedSize(38, 38)
        logo_btn.setStyleSheet("background: transparent; border: none; padding: 0px; border-radius: 11px;")
        logo_btn.setToolTip("LeafRay Home")
        logo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        logo_btn.clicked.connect(lambda: self.navigate_to("home"))
        pb_lay.addWidget(logo_btn)
        pb_lay.addSpacing(6)

        self._nav_buttons: dict[str, QPushButton] = {}
        for key, label in self.PRIMARY_NAV:
            btn = QPushButton(label)
            btn.setObjectName("NavPill")
            btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            btn.setToolTip(f"{label} Studio" if key in ("vertical", "landscape") else label)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self.navigate_to(k))
            pb_lay.addWidget(btn)
            self._nav_buttons[key] = btn

        pb_lay.addSpacing(8)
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

        # Quiet right Settings circle button
        set_btn = QPushButton()
        set_btn.setObjectName("IconPill")
        set_btn.setFixedSize(36, 36)
        set_btn.setStyleSheet("border-radius: 18px; padding: 0px;")
        set_btn.setToolTip("Settings & Engine Diagnostics")
        set_btn.setIcon(svg_icon("settings", COLORS["ink_primary"], 16))
        set_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        set_btn.clicked.connect(lambda: self.navigate_to("settings"))
        apply_glass_shadow(set_btn, blur=16, y_offset=4, alpha=16)
        self._nav_buttons["settings"] = set_btn
        self._header_layout.addWidget(set_btn)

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

        # Views stack
        self._stack = QStackedWidget()
        self._home_view = HomeView()
        self._vertical_view = StudioCreationView(self._thumb_cache, fixed_aspect="9:16")
        self._landscape_view = StudioCreationView(self._thumb_cache, fixed_aspect="16:9")
        self._media_view = MediaLibraryView(self._thumb_cache)
        self._analysis_view = FootageAnalysisView()
        self._timeline_view = TimelineStudioView()
        self._styles_view = CreativeStylesView()
        self._projects_view = ProjectsView()
        self._activity_view = ActivityView()
        self._settings_view = SettingsView()
        self._settings_view.set_reduced_motion(self._reduced_motion)

        # Backward-compatible attribute aliases for media/timeline/outputs inspection
        self._create_view = self._landscape_view
        self._queue_view = self._activity_view.queue_view
        self._outputs_view = self._activity_view.outputs_view
        self._engine_view = self._settings_view.engine_view

        self._view_map: dict[str, QWidget] = {
            "home": self._home_view,
            "vertical": self._vertical_view,
            "landscape": self._landscape_view,
            "media": self._media_view,
            "analysis": self._analysis_view,
            "timeline": self._timeline_view,
            "styles": self._styles_view,
            "projects": self._projects_view,
            "activity": self._activity_view,
            "settings": self._settings_view,
        }
        for key in self._view_map:
            self._stack.addWidget(self._view_map[key])

        outer.addWidget(self._stack, 1)
        self.navigate_to("home", animate=False)
        self.setFocus()

    def _bind_signals(self) -> None:
        self._bridge.worker_error.connect(lambda code, msg: self.show_toast(f"{code}: {msg}", "error"))

        self._home_view.enter_studio_requested.connect(self._enter_studio)
        self._home_view.open_project_requested.connect(self.open_project)
        self._home_view.new_project_requested.connect(self._open_new_project_dialog)
        self._home_view.open_all_projects_requested.connect(lambda: self.navigate_to("projects"))

        self._projects_view.open_project_requested.connect(self.open_project)
        self._projects_view.new_project_requested.connect(self._open_new_project_dialog)
        self._projects_view.enter_studio_requested.connect(self._enter_studio)

        for studio in (self._vertical_view, self._landscape_view):
            studio.import_files_requested.connect(self._import_files)
            studio.save_intent_requested.connect(self._save_intent)
            studio.create_video_requested.connect(self._start_production)
            studio.analyze_asset_requested.connect(lambda aid: self._run_analysis(aid, "standard"))
            studio.open_library_requested.connect(lambda: self.navigate_to("media"))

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

        self._queue_view.refresh_requested.connect(self._refresh_jobs)
        self._queue_view.cancel_job_requested.connect(self._cancel_job)

        self._outputs_view.preview_artifact_requested.connect(self._preview_artifact)
        self._outputs_view.export_artifact_requested.connect(self._export_artifact)

        self._settings_view.reduced_motion_changed.connect(self._set_reduced_motion)

    def _setup_shortcuts(self) -> None:
        all_keys = [k for k, _ in self.PRIMARY_NAV] + [k for k, _, _ in self.UTILITY_NAV]
        for idx, key in enumerate(all_keys):
            num = str((idx + 1) % 10)
            sc = QShortcut(QKeySequence(f"Ctrl+{num}"), self)
            sc.activated.connect(lambda k=key: self.navigate_to(k))

    def _set_reduced_motion(self, enabled: bool) -> None:
        self._reduced_motion = enabled
        self._settings.setValue("reduced_motion", enabled)
        CollapsibleSection.reduced_motion = enabled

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
        if key not in self._view_map:
            return
        self._current_nav_key = key
        target = self._view_map[key]
        self._stack.setCurrentWidget(target)

        for k, btn in self._nav_buttons.items():
            active = k == key
            btn.setProperty("active", active)
            if k == "settings":
                btn.setIcon(svg_icon("settings", COLORS["blue_deep"] if active else COLORS["ink_primary"], 16))
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        # Clean fade-in transition unless reduced motion is active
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

    def _enter_studio(self, ratio: str, mode: str) -> None:
        if ratio == "9:16":
            self._vertical_view.set_mode(mode)
            self.navigate_to("vertical")
        else:
            self._landscape_view.set_mode(mode)
            self.navigate_to("landscape")

    # --- Startup & Project Lifecycle ---

    def _boot_worker(self) -> None:
        try:
            self._health = self._bridge.start()
            self._catalog = self._bridge.call_sync("templates_catalog")
            self._vertical_view.set_catalog(self._catalog)
            self._landscape_view.set_catalog(self._catalog)
            self._styles_view.set_catalog(self._catalog)
            self._settings_view.update_health(self._health, self._bridge.worker_pid)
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
            self._sync_views()

    def _on_project_combo_changed(self, _idx: int) -> None:
        pid = self._proj_combo.currentData()
        if pid and pid != self._active_project_id:
            self.open_project(pid)

    def _open_new_project_dialog(self) -> None:
        default_aspect = "9:16" if self._current_nav_key == "vertical" else "16:9"
        dlg = NewProjectDialog(default_aspect, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        pid, name = dlg.values()
        try:
            self._bridge.call_sync("project_create", {"project_id": pid, "name": name})
            self.show_toast(f"Created project '{name}'.", "success")
            self._active_project_id = pid
            self._refresh_projects()
            self.navigate_to("vertical" if default_aspect == "9:16" else "landscape")
        except Exception as exc:
            self.show_toast(f"Project creation failed: {exc}", "error")

    def open_project(self, project_id: str) -> None:
        self._active_project_id = project_id
        self._settings.setValue("last_project_id", project_id)
        idx = self._proj_combo.findData(project_id)
        if idx >= 0 and self._proj_combo.currentIndex() != idx:
            self._proj_combo.blockSignals(True)
            self._proj_combo.setCurrentIndex(idx)
            self._proj_combo.blockSignals(False)
        self._refresh_active_project_data()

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
        self._home_view.update_projects(self._projects, self._active_project_id)
        self._projects_view.set_projects(self._projects, self._active_project_id)
        self._vertical_view.load_project_state(self._active_project_id, self._active_intent, self._assets)
        self._landscape_view.load_project_state(self._active_project_id, self._active_intent, self._assets)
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

    # --- Actions ---

    def _import_files(self, paths: list[str]) -> None:
        aspect_hint = "9:16" if self._current_nav_key == "vertical" else "16:9"
        pid = self._ensure_active_project(aspect_hint)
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

        self.show_toast(f"Importing {len(paths)} clip(s)...", "info")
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

    def _save_intent(self, intent: dict[str, Any]) -> None:
        pid = self._ensure_active_project(intent.get("aspect_ratio", "16:9"))
        if not pid:
            return
        try:
            res = self._bridge.call_sync("project_save_brief", {"project_id": pid, "intent": intent})
            self._active_intent = res["creative_intent"]
            self._refresh_projects()
            self._sync_views()
            self.show_toast("Creative brief saved.", "success")
        except Exception as exc:
            self.show_toast(f"Could not save creative brief: {exc}", "error")

    def _show_production_status(self, message: str, *, busy: bool = False) -> None:
        for studio in (self._vertical_view, self._landscape_view):
            studio.show_production_status(message, busy=busy)

    def _start_production(self, intent: dict[str, Any]) -> None:
        if self._production_submitting:
            return
        pid = self._ensure_active_project(intent.get("aspect_ratio", "16:9"))
        if not pid:
            return
        if not any(asset["has_video"] for asset in self._assets):
            self.show_toast("Upload a video or image to get started.", "warning")
            return
        if len(self._assets) > 8 or sum(a["asset_kind"] == "audio" for a in self._assets) > 1:
            self.show_toast("Use up to eight assets including one separate audio track.", "warning")
            return

        self._production_submitting = True
        self._show_production_status("Submitting production…", busy=True)

        def submitted(res: dict[str, Any]) -> None:
            self._production_submitting = False
            self._tracked_active_jobs.add(res["job"]["job_id"])
            self._poll_timer.start()
            self._refresh_jobs()
            self._bridge.call_async("project_save_brief", {"project_id": pid, "intent": intent}, lambda _: None)

        def failed(_code: str, message: str) -> None:
            self._production_submitting = False
            self._show_production_status("")
            self.show_toast(message, "error")

        self._bridge.call_async(
            "production_submit",
            {
                "project_id": pid, "request_id": secrets.token_hex(16), "intent": intent,
                "asset_ids": [a["asset_id"] for a in reversed(self._assets)],
            },
            submitted, failed,
        )

    def _show_worker_production(self, run: dict[str, Any]) -> None:
        job = run["job"]
        if job["project_id"] != self._active_project_id or job["status"] not in (
            "queued", "running", "blocked", "cancellation_requested",
        ):
            return
        labels = {
            "footage_analysis": "Analyzing footage",
            "waiting_for_render": "Waiting for renderer",
            "creative_direction": "Building timeline",
            "rendering": "Rendering video",
            "rendering_preview": "Rendering and checking preview",
            "refining_preview": "Retrying preview with simpler edits",
            "checking_export": "Validating export",
        }
        stage = "Cancelling" if job["status"] == "cancellation_requested" else labels.get(run["stage"], "Queued")
        if job["status"] == "blocked" and job["error_message"]:
            stage = job["error_message"]
        self._show_production_status(f"{stage} · {round(run['progress'] * 100)}%", busy=True)

    def _apply_template_choice(self, template_id: str, aspect: str) -> None:
        if aspect == "9:16":
            self._vertical_view.select_template(template_id)
            self.navigate_to("vertical")
        else:
            self._landscape_view.select_template(template_id)
            self.navigate_to("landscape")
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
            self.navigate_to("analysis")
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

    def _export_artifact(self, project_id: str, artifact_id: str, dest_path: str) -> None:
        self._bridge.call_async(
            "artifact_export_copy",
            {"project_id": project_id, "artifact_id": artifact_id, "dest_path": dest_path},
            lambda res: self.show_toast(f"Saved video to {res['exported_path']}", "success"),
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

        production = next(
            (j for j in active if j["task_type"] == "production_render" and j["project_id"] == self._active_project_id),
            None,
        )
        if production:
            self._bridge.call_async(
                "production_get", {"project_id": production["project_id"], "job_id": production["job_id"]},
                self._show_worker_production,
            )
        elif not self._production_submitting:
            self._show_production_status("")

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
        self._proj_combo.setFixedWidth(114 if compact else 156)
        act_btn = self._nav_buttons["activity"]
        act_btn.setText(f"Activity {self._active_pct_text}" if self._active_pct_text else "Activity")
        for key, _ in self.PRIMARY_NAV:
            btn = self._nav_buttons[key]
            btn.setStyleSheet("padding: 6px 7px;" if compact else "")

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
                        self.show_toast(f"{j['task_type'].replace('_', ' ').title()} finished.", "success")
                        if j["task_type"] == "production_render" and j.get("result"):
                            if j["project_id"] == self._active_project_id:
                                self._preview_artifact(j["project_id"], j["result"]["artifact_id"])
                                if self._current_nav_key in ("vertical", "landscape"):
                                    self.navigate_to("activity")
                                    self._activity_view.show_tab("outputs")
                        elif j["task_type"] == "timeline_render" and j.get("result"):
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
                    elif j["status"] in ("failed", "interrupted"):
                        self.show_toast(
                            f"{j['task_type'].replace('_', ' ').title()} failed: {j.get('error_message')}",
                            "error",
                        )
                    elif j["status"] == "cancelled":
                        self.show_toast("Task cancelled.", "warning")
                self._refresh_active_project_data()
            if self._health:
                self._health = self._bridge.call_sync("worker_health")
                self._settings_view.update_health(self._health, self._bridge.worker_pid)
        except Exception:
            pass

    def closeEvent(self, event: QCloseEvent) -> None:
        self._poll_timer.stop()
        for player in (self._media_view._player, self._timeline_view._player, self._outputs_view._player):
            player.clear_media()
        self._bridge.stop()
        super().closeEvent(event)
