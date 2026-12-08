"""Vertical Studio (9:16) & Landscape Studio (16:9) automation-first video creation workspace."""

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
import shiboken6
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..icons import svg_icon
from ..theme import COLORS, apply_glass_shadow, ui_font
from ..widgets.common import (
    AtmosphericBanner,
    CollapsibleSection,
    DropMediaZone,
    SegmentedControl,
    StatusBadge,
    clear_layout,
    format_ms,
)
from ..widgets.thumbnail_cache import ThumbnailCache


class StudioCreationView(QWidget):
    """Dedicated Vertical (9:16) or Landscape (16:9) studio supporting AI Editing & AI Generation."""

    import_files_requested = Signal(list)
    save_intent_requested = Signal(dict)
    create_video_requested = Signal(dict)
    analyze_asset_requested = Signal(str)
    open_library_requested = Signal()

    def __init__(self, thumb_cache: ThumbnailCache, fixed_aspect: str = "16:9", parent: QWidget | None = None):
        super().__init__(parent)
        self._thumb_cache = thumb_cache
        self._fixed_aspect = fixed_aspect
        self._mode = "edit"
        self._production_busy = False
        self._templates: list[dict[str, Any]] = []
        self._niches: dict[str, list[str]] = {}
        self._selected_template_id = "viral-shorts" if fixed_aspect == "9:16" else "ai-auto-director"
        self._template_cards: dict[str, QFrame] = {}
        self._project_id: str | None = None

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
        root.setContentsMargins(36, 14, 36, 36)
        root.setSpacing(22)

        center = QWidget()
        center.setMaximumWidth(1140)
        self._lay = QVBoxLayout(center)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(20)

        # Saturated Maily Blue Hero Banner for Vertical (9:16) or Landscape (16:9) Studio
        studio_name = "Vertical Studio · 9:16" if fixed_aspect == "9:16" else "Landscape Studio · 16:9"
        studio_sub = (
            "Craft Reels, Shorts, Stories, and vertical ads."
            if fixed_aspect == "9:16"
            else "Craft YouTube videos, films, commercials, and documentaries."
        )
        banner = AtmosphericBanner(
            "VERTICAL STUDIO · 9:16" if fixed_aspect == "9:16" else "LANDSCAPE STUDIO · 16:9",
            studio_name,
            studio_sub,
        )
        self._mode_switch = SegmentedControl(
            [("edit", "AI Video Editing"), ("generate", "AI Video Generation")],
            light_on_blue=True,
        )
        self._mode_switch.changed.connect(self._on_mode_changed)
        banner.right_layout.addWidget(self._mode_switch, alignment=Qt.AlignmentFlag.AlignVCenter)
        self._lay.addWidget(banner)

        # Step 1: Footage or Generation Concept
        step1 = QFrame()
        step1.setObjectName("GlassCard")
        apply_glass_shadow(step1, blur=24, y_offset=6, alpha=16)
        s1_lay = QVBoxLayout(step1)
        s1_lay.setContentsMargins(22, 18, 22, 20)
        s1_lay.setSpacing(12)

        s1_hdr = QHBoxLayout()
        self._s1_title = QLabel("1 · Upload Raw Footage")
        self._s1_title.setObjectName("SectionTitle")
        self._asset_count_lbl = QLabel("0 clips added")
        self._asset_count_lbl.setObjectName("CaptionText")
        s1_hdr.addWidget(self._s1_title)
        s1_hdr.addStretch(1)
        s1_hdr.addWidget(self._asset_count_lbl)
        s1_lay.addLayout(s1_hdr)

        self._drop_zone = DropMediaZone("vertical" if fixed_aspect == "9:16" else "landscape")
        self._drop_zone.files_selected.connect(self.import_files_requested.emit)
        s1_lay.addWidget(self._drop_zone)

        self._clips_strip = QWidget()
        self._clips_layout = QHBoxLayout(self._clips_strip)
        self._clips_layout.setContentsMargins(0, 4, 0, 0)
        self._clips_layout.setSpacing(12)
        self._clips_layout.addStretch(1)
        s1_lay.addWidget(self._clips_strip)
        self._lay.addWidget(step1)

        # Step 2: Optional Creative Instruction & Automatic Niche Pill
        step2 = QFrame()
        step2.setObjectName("GlassCard")
        apply_glass_shadow(step2, blur=24, y_offset=6, alpha=16)
        s2_lay = QVBoxLayout(step2)
        s2_lay.setContentsMargins(22, 18, 22, 20)
        s2_lay.setSpacing(12)

        s2_hdr = QHBoxLayout()
        self._s2_title = QLabel("2 · Creative Instruction (Optional)")
        self._s2_title.setObjectName("SectionTitle")
        self._niche_pill = StatusBadge("Niche: Auto-Detect (In Development)", "sky")
        self._niche_pill.setToolTip(
            "Automatic niche & semantic recognition is planned for upcoming stages. "
            "Open Optional Settings below only if you want to pin a niche manually."
        )
        s2_hdr.addWidget(self._s2_title)
        s2_hdr.addStretch(1)
        s2_hdr.addWidget(self._niche_pill)
        s2_lay.addLayout(s2_hdr)

        self._prompt_edit = QPlainTextEdit()
        self._prompt_edit.setFixedHeight(84)
        self._prompt_edit.setPlaceholderText(
            "Optionally describe the hook, mood, pacing, or story focus in 2–3 lines..."
        )
        s2_lay.addWidget(self._prompt_edit)

        self._capability_note = QLabel(
            "Local editing uses the selected template and footage analysis. Try “fast pacing,” “slow pacing,” or “no transitions.”"
        )
        self._capability_note.setObjectName("CaptionText")
        self._capability_note.setWordWrap(True)
        s2_lay.addWidget(self._capability_note)
        self._lay.addWidget(step2)

        # Step 3: 11 Adaptive Creative Styles
        step3 = QFrame()
        step3.setObjectName("GlassCard")
        apply_glass_shadow(step3, blur=24, y_offset=6, alpha=16)
        s3_lay = QVBoxLayout(step3)
        s3_lay.setContentsMargins(22, 18, 22, 20)
        s3_lay.setSpacing(12)

        s3_hdr = QHBoxLayout()
        s3_title = QLabel("3 · Creative Style")
        s3_title.setObjectName("SectionTitle")
        self._selected_tpl_lbl = QLabel("")
        self._selected_tpl_lbl.setStyleSheet(f"color: {COLORS['sky_accent']}; font-size: 12.5px; font-weight: 600;")
        s3_hdr.addWidget(s3_title)
        s3_hdr.addStretch(1)
        s3_hdr.addWidget(self._selected_tpl_lbl)
        s3_lay.addLayout(s3_hdr)

        self._tpl_grid = QGridLayout()
        self._tpl_grid.setSpacing(10)
        s3_lay.addLayout(self._tpl_grid)

        self._tpl_detail_lbl = QLabel("")
        self._tpl_detail_lbl.setObjectName("MutedText")
        self._tpl_detail_lbl.setWordWrap(True)
        s3_lay.addWidget(self._tpl_detail_lbl)
        self._lay.addWidget(step3)

        # Progressive Disclosure: Optional Overrides (Niche, Duration, Brand, Delivery)
        self._adv_drawer = CollapsibleSection(
            "Optional Advanced Settings",
            "Manual niche override, duration, platform, and brand preferences",
            expanded=False,
        )
        adv_grid = QGridLayout()
        adv_grid.setSpacing(10)

        self._niche_combo = QComboBox()
        self._niche_combo.addItem("Auto-Detect (Recommended when available)")
        self._niche_combo.currentTextChanged.connect(self._on_niche_changed)

        self._sub_niche_combo = QComboBox()
        self._sub_niche_combo.setEditable(True)

        self._aspect_combo = QComboBox()
        self._aspect_combo.addItems(["9:16", "16:9", "1:1"])
        self._aspect_combo.setCurrentText(fixed_aspect)

        self._duration_spin = QSpinBox()
        self._duration_spin.setRange(3, 300)
        self._duration_spin.setValue(30)

        self._preset_combo = QComboBox()
        self._preset_combo.addItems(["preview", "standard", "high"])
        self._preset_combo.setCurrentText("standard")

        self._platform_combo = QComboBox()
        self._platform_combo.setEditable(True)
        self._platform_combo.addItems(
            ["YouTube Shorts", "Instagram Reels", "Stories"] if fixed_aspect == "9:16"
            else ["YouTube", "Website Hero", "LinkedIn", "Cinema / Master"]
        )

        self._audience_edit = QLineEdit()
        self._audience_edit.setPlaceholderText("Optional target audience")
        self._objective_edit = QLineEdit()
        self._objective_edit.setPlaceholderText("Optional video objective")
        self._brand_name_edit = QLineEdit()
        self._brand_name_edit.setPlaceholderText("Optional brand name")
        self._brand_hex_edit = QLineEdit("#0284C7")
        self._brand_constraints_edit = QLineEdit()
        self._brand_constraints_edit.setPlaceholderText("Optional rules (comma-separated)")

        adv_grid.addWidget(QLabel("Niche Override"), 0, 0)
        adv_grid.addWidget(self._niche_combo, 0, 1)
        adv_grid.addWidget(QLabel("Sub-Niche"), 0, 2)
        adv_grid.addWidget(self._sub_niche_combo, 0, 3)
        adv_grid.addWidget(QLabel("Aspect Ratio"), 1, 0)
        adv_grid.addWidget(self._aspect_combo, 1, 1)
        adv_grid.addWidget(QLabel("Target Duration (s)"), 1, 2)
        adv_grid.addWidget(self._duration_spin, 1, 3)
        adv_grid.addWidget(QLabel("Delivery Preset"), 2, 0)
        adv_grid.addWidget(self._preset_combo, 2, 1)
        adv_grid.addWidget(QLabel("Platform"), 2, 2)
        adv_grid.addWidget(self._platform_combo, 2, 3)
        adv_grid.addWidget(QLabel("Audience"), 3, 0)
        adv_grid.addWidget(self._audience_edit, 3, 1)
        adv_grid.addWidget(QLabel("Objective"), 3, 2)
        adv_grid.addWidget(self._objective_edit, 3, 3)
        adv_grid.addWidget(QLabel("Brand Name"), 4, 0)
        adv_grid.addWidget(self._brand_name_edit, 4, 1)
        adv_grid.addWidget(QLabel("Brand Accent Hex"), 4, 2)
        adv_grid.addWidget(self._brand_hex_edit, 4, 3)
        adv_grid.addWidget(QLabel("Brand Rules"), 5, 0)
        adv_grid.addWidget(self._brand_constraints_edit, 5, 1, 1, 3)

        self._adv_drawer.content_layout.addLayout(adv_grid)
        self._lay.addWidget(self._adv_drawer)

        # Primary CTA Bar
        actions = QHBoxLayout()
        actions.setSpacing(12)
        self._save_btn = QPushButton("Save Creative Brief")
        self._save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._save_btn.clicked.connect(lambda: self.save_intent_requested.emit(self.collect_intent()))

        self._prep_btn = QPushButton("Create Video")
        self._prep_btn.setObjectName("PrimaryPill")
        self._prep_btn.setIcon(svg_icon("arrow_right", "#FFFFFF", 15))
        self._prep_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._prep_btn.clicked.connect(lambda: self.create_video_requested.emit(self.collect_intent()))

        self._production_status = QLabel()
        self._production_status.setObjectName("CaptionText")
        self._production_status.setWordWrap(True)
        actions.addWidget(self._production_status, 1)
        actions.addWidget(self._save_btn)
        actions.addWidget(self._prep_btn)
        self._lay.addLayout(actions)

        root.addWidget(center, alignment=Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        root.addStretch(1)

    def set_mode(self, mode: str) -> None:
        self._mode_switch.set_current(mode, emit=True)

    def show_production_status(self, message: str, *, busy: bool = False) -> None:
        self._production_busy = busy
        self._production_status.setText(message)
        self._prep_btn.setEnabled(not busy and self._mode == "edit")

    def _on_mode_changed(self, mode: str) -> None:
        self._mode = mode
        self._prep_btn.setEnabled(mode == "edit" and not self._production_busy)
        self._capability_note.setText(
            "Generative video requires an authorized provider."
            if mode == "generate"
            else "Local editing uses the selected template and footage analysis. Try “fast pacing,” “slow pacing,” or “no transitions.”"
        )
        if mode == "generate":
            self._s1_title.setText("1 · Reference Assets (Optional for Generation)")
            self._s2_title.setText("2 · Video Generation Concept")
            self._prompt_edit.setPlaceholderText(
                "Describe the scenes, pacing, visual mood, and message you want generated..."
            )
            if self._selected_template_id == "ai-auto-director":
                self.select_template("custom-video-generation")
        else:
            self._s1_title.setText("1 · Upload Raw Footage")
            self._s2_title.setText("2 · Creative Instruction (Optional)")
            self._prompt_edit.setPlaceholderText(
                "Optionally describe the hook, mood, pacing, or story focus in 2–3 lines..."
            )

    def set_catalog(self, catalog: dict[str, Any]) -> None:
        self._templates = list(catalog.get("templates", []))
        self._niches = dict(catalog.get("niches", {}))

        self._niche_combo.blockSignals(True)
        self._niche_combo.clear()
        self._niche_combo.addItem("Auto-Detect (Planned — General Default)")
        self._niche_combo.addItems(list(self._niches.keys()))
        self._niche_combo.blockSignals(False)

        clear_layout(self._tpl_grid)
        self._template_cards.clear()

        for idx, tpl in enumerate(self._templates):
            tid = tpl["template_id"]
            card = QFrame()
            card.setObjectName("GlassCard")
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(4)

            top = QHBoxLayout()
            name = QLabel(tpl["name"])
            name.setFont(ui_font(10.5, weight=ui_font().Weight.DemiBold))
            cat = QLabel(tpl["category"])
            cat.setObjectName("CaptionText")
            top.addWidget(name, 1)
            top.addWidget(cat)
            cl.addLayout(top)

            tag = QLabel(tpl["tagline"])
            tag.setObjectName("CaptionText")
            tag.setWordWrap(True)
            cl.addWidget(tag)

            card.mousePressEvent = lambda _ev, t=tid: self.select_template(t)
            self._template_cards[tid] = card
            self._tpl_grid.addWidget(card, idx // 4, idx % 4)

        self.select_template(self._selected_template_id)

    def _on_niche_changed(self, niche: str) -> None:
        subs = self._niches.get(niche, [])
        self._sub_niche_combo.clear()
        self._sub_niche_combo.addItems(subs)
        if niche.startswith("Auto-Detect"):
            self._niche_pill.set_status("Niche: Auto-Detect (In Development)", "sky")
        else:
            self._niche_pill.set_status(f"Niche: {niche}", "active")

    def select_template(self, template_id: str) -> None:
        self._selected_template_id = template_id
        for tid, card in self._template_cards.items():
            card.setObjectName("SelectedGlassCard" if tid == template_id else "GlassCard")
            card.style().unpolish(card)
            card.style().polish(card)
        tpl = next((t for t in self._templates if t["template_id"] == template_id), None)
        if tpl:
            self._selected_tpl_lbl.setText(tpl["name"])
            self._tpl_detail_lbl.setText(tpl["description"])

    def load_project_state(self, project_id: str | None, intent: dict[str, Any] | None, assets: list[dict[str, Any]]) -> None:
        self._project_id = project_id
        if intent:
            niche = intent.get("niche") or "General Creator"
            if niche == "General Creator":
                self._niche_combo.setCurrentIndex(0)
            else:
                if self._niche_combo.findText(niche) < 0:
                    self._niche_combo.addItem(niche)
                self._niche_combo.setCurrentText(niche)
            self._sub_niche_combo.setCurrentText(intent.get("sub_niche", ""))
            # Keep studio aspect anchored to fixed_aspect unless user overrides manually
            self._aspect_combo.setCurrentText(self._fixed_aspect)
            self._duration_spin.setValue(int(intent.get("target_duration_seconds", 30)))
            self._preset_combo.setCurrentText(intent.get("render_quality_preset", "standard"))
            self._prompt_edit.setPlainText(intent.get("prompt", ""))
            self._audience_edit.setText(intent.get("audience", ""))
            self._objective_edit.setText(intent.get("objective", ""))
            self._platform_combo.setCurrentText(intent.get("platform", "YouTube"))
            self._brand_name_edit.setText(intent.get("brand_name", ""))
            self._brand_hex_edit.setText(intent.get("brand_accent_hex", "#0284C7"))
            self._brand_constraints_edit.setText(", ".join(intent.get("brand_constraints", [])))
            self.select_template(intent.get("template_id", self._selected_template_id))
        self._render_asset_strip(assets)

    def _render_asset_strip(self, assets: list[dict[str, Any]]) -> None:
        self._asset_count_lbl.setText(f"{len(assets)} clip{'s' if len(assets) != 1 else ''}")
        clear_layout(self._clips_layout)

        if not assets:
            lbl = QLabel("No footage yet — drop local clips above or switch to AI Video Generation.")
            lbl.setObjectName("CaptionText")
            self._clips_layout.addWidget(lbl)
            self._clips_layout.addStretch(1)
            return

        for asset in assets[:6]:
            card = QFrame()
            card.setObjectName("ElevatedGlassCard")
            card.setFixedWidth(178)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 10, 10, 10)
            cl.setSpacing(6)

            thumb = QLabel()
            thumb.setFixedSize(156, 88)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb.setStyleSheet("background-color: #0F172A; color: #CBD5E1; border-radius: 10px; font-size: 10px;")
            thumb.setText(asset["asset_kind"].upper())
            if self._project_id and asset["asset_kind"] != "audio":
                def _apply(pix: QPixmap | None, target: QLabel = thumb) -> None:
                    if pix is not None and shiboken6.isValid(target):
                        target.setPixmap(pix.scaled(156, 88, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                self._thumb_cache.fetch(self._project_id, asset["asset_id"], asset["sha256"], _apply)
            cl.addWidget(thumb)

            title = QLabel(f"{asset['asset_kind'].capitalize()} · {format_ms(asset['duration_seconds'] * 1000)}")
            title.setFont(ui_font(9.5, weight=ui_font().Weight.DemiBold))
            cl.addWidget(title)

            btn = QPushButton("Inspect Shots")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            aid = asset["asset_id"]
            btn.clicked.connect(lambda _=False, a=aid: self.analyze_asset_requested.emit(a))
            cl.addWidget(btn)
            self._clips_layout.addWidget(card)

        if len(assets) > 6:
            more = QPushButton(f"+{len(assets) - 6} in Library")
            more.clicked.connect(self.open_library_requested.emit)
            self._clips_layout.addWidget(more, alignment=Qt.AlignmentFlag.AlignVCenter)
        self._clips_layout.addStretch(1)

    def collect_intent(self) -> dict[str, Any]:
        hex_val = self._brand_hex_edit.text().strip()
        if not (len(hex_val) == 7 and hex_val.startswith("#")):
            hex_val = "#0284C7"
        raw_niche = self._niche_combo.currentText().strip()
        niche = "General Creator" if raw_niche.startswith("Auto-Detect") or not raw_niche else raw_niche
        constraints = [c.strip() for c in self._brand_constraints_edit.text().split(",") if c.strip()][:12]
        return {
            "prompt": self._prompt_edit.toPlainText().strip(),
            "niche": niche,
            "sub_niche": self._sub_niche_combo.currentText().strip(),
            "template_id": self._selected_template_id,
            "audience": self._audience_edit.text().strip(),
            "objective": self._objective_edit.text().strip(),
            "platform": self._platform_combo.currentText().strip() or "YouTube",
            "brand_name": self._brand_name_edit.text().strip(),
            "brand_accent_hex": hex_val,
            "brand_constraints": constraints,
            "target_duration_seconds": int(self._duration_spin.value()),
            "aspect_ratio": self._aspect_combo.currentText(),
            "render_quality_preset": self._preset_combo.currentText(),
        }
