"""Unified Autonomous Studio: Maily Opening Hero, Single-Screen Creation, Live Activity & Final Delivery."""

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
import shiboken6
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..icons import svg_icon
from ..theme import COLORS, apply_glass_shadow, rounded_display_font, ui_font
from ..widgets.common import (
    AtmosphericBanner,
    CollapsibleSection,
    DropMediaZone,
    SegmentedControl,
    StatusBadge,
    clear_layout,
    format_bytes,
    format_ms,
)
from ..widgets.thumbnail_cache import ThumbnailCache
from ..widgets.video_player import VideoPreviewPlayer
from .home_view import MailyHeroStage


class UnifiedStudioView(QWidget):
    """Single-screen autonomous studio eliminating multi-tab manual step friction."""

    import_files_requested = Signal(list)
    create_video_requested = Signal(dict, str)  # creative_intent, mode ("edit"|"generate")
    cancel_production_requested = Signal()
    retry_production_requested = Signal()
    new_creation_requested = Signal()
    prepare_delivery_requested = Signal(str, str)
    export_artifact_requested = Signal(str, str, str)  # project_id, artifact_id, dest_path
    export_nle_requested = Signal(str, str, str, str)  # project_id, artifact_id, dest_path, fmt ("xml"|"edl")
    request_improvements_requested = Signal(str)  # improvement notes
    open_advanced_requested = Signal(str)  # tab key ("media"|"analysis"|"timeline"|"styles")
    open_projects_requested = Signal()
    creative_choices_changed = Signal(dict)

    def __init__(self, thumb_cache: ThumbnailCache, parent: QWidget | None = None):
        super().__init__(parent)
        self._thumb_cache = thumb_cache
        self._aspect = "9:16"
        self._mode = "edit"
        self._operating_mode = "autonomous"
        self._llm_backend = "llama_cpp"
        self._templates: list[dict[str, Any]] = []
        self._niches: dict[str, list[str]] = {}
        self._brands: list[dict[str, Any]] = []
        self._selected_template_id = "ai-auto-director"
        self._template_cards: dict[str, QFrame] = {}
        self._project_id: str | None = None
        self._last_artifact: dict[str, Any] | None = None
        self._last_artifact_path: str | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self._scroll)

        body = QWidget()
        body.setObjectName("WhiteScrollBody")
        self._scroll.setWidget(body)
        root = QVBoxLayout(body)
        root.setContentsMargins(20, 4, 20, 36)
        root.setSpacing(24)

        center = QWidget()
        center.setMaximumWidth(1160)
        cl = QVBoxLayout(center)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(24)

        # Phase Switcher Stack: Setup (Hero + Unified Creation) | Activity | Delivery
        self._phase_stack = QStackedWidget()
        cl.addWidget(self._phase_stack)

        # =====================================================================
        # PHASE 0: Opening Maily Hero + Single-Screen Creation Experience
        # =====================================================================
        setup_page = QWidget()
        sl = QVBoxLayout(setup_page)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(26)

        self._hero = MailyHeroStage()
        self._hero.launch_studio.connect(self._on_hero_select_studio)
        sl.addWidget(self._hero)

        # Unified Single-Screen Creation Stage cleanly framed on #FFFFFF canvas
        self._create_container = QWidget()
        cc = QVBoxLayout(self._create_container)
        cc.setContentsMargins(36, 0, 36, 0)
        cc.setSpacing(20)

        # Studio Format Header + Contextual Advanced Editor Link
        cm = cc.contentsMargins()
        cc.setContentsMargins(24, cm.top(), 24, cm.bottom())
        sh = QVBoxLayout()
        sh.setSpacing(10)
        st_col = QVBoxLayout()
        st_col.setSpacing(3)
        self._studio_heading = QLabel("Vertical Studio · 9:16")
        self._studio_heading.setFont(rounded_display_font(22))
        self._studio_sub = QLabel(
            "Instagram Reels, YouTube Shorts, Stories & vertical ads · Automatic defaults active."
        )
        self._studio_sub.setObjectName("MutedText")
        self._studio_sub.setWordWrap(True)
        st_col.addWidget(self._studio_heading)
        st_col.addWidget(self._studio_sub)
        sh.addLayout(st_col)

        controls_row = QHBoxLayout()
        controls_row.setSpacing(10)
        self._format_seg = SegmentedControl([
            ("9:16", "Vertical · 9:16"),
            ("16:9", "Landscape · 16:9"),
        ])
        self._format_seg.changed.connect(self._on_format_changed)
        controls_row.addWidget(self._format_seg, alignment=Qt.AlignmentFlag.AlignVCenter)

        self._mode_seg = SegmentedControl([
            ("edit", "Edit My Footage"),
            ("generate", "Generate a Video"),
        ])
        self._mode_seg.changed.connect(self._on_mode_changed)
        controls_row.addWidget(self._mode_seg, alignment=Qt.AlignmentFlag.AlignVCenter)
        controls_row.addStretch(1)

        adv_btn = QPushButton("Manual Tools")
        adv_btn.setObjectName("GhostButton")
        adv_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        adv_btn.clicked.connect(lambda: self.open_advanced_requested.emit("timeline"))
        controls_row.addWidget(adv_btn, alignment=Qt.AlignmentFlag.AlignVCenter)
        sh.addLayout(controls_row)
        cc.addLayout(sh)

        # Step 1: Upload Footage / Generation Concept
        step1 = QFrame()
        step1.setObjectName("GlassCard")
        apply_glass_shadow(step1, blur=24, y_offset=6, alpha=16)
        s1 = QVBoxLayout(step1)
        s1.setContentsMargins(24, 20, 24, 20)
        s1.setSpacing(12)

        s1_top = QHBoxLayout()
        self._s1_title = QLabel("1 · Upload footage, images, and optional audio")
        self._s1_title.setFont(rounded_display_font(14))
        self._clip_count_lbl = QLabel("0 files attached")
        self._clip_count_lbl.setObjectName("CaptionText")
        s1_top.addWidget(self._s1_title)
        s1_top.addStretch(1)
        s1_top.addWidget(self._clip_count_lbl)
        s1.addLayout(s1_top)

        self._drop_zone = DropMediaZone("vertical")
        self._drop_zone.files_selected.connect(self.import_files_requested.emit)
        s1.addWidget(self._drop_zone)

        self._clips_host = QWidget()
        self._clips_row = QHBoxLayout(self._clips_host)
        self._clips_row.setContentsMargins(0, 4, 0, 0)
        self._clips_row.setSpacing(12)
        self._clips_row.addStretch(1)
        s1.addWidget(self._clips_host)
        cc.addWidget(step1)

        # Step 2: Adaptive Creative Template (AI Auto Director default)
        step2 = QFrame()
        step2.setObjectName("GlassCard")
        apply_glass_shadow(step2, blur=24, y_offset=6, alpha=16)
        s2 = QVBoxLayout(step2)
        s2.setContentsMargins(24, 20, 24, 20)
        s2.setSpacing(12)

        s2_top = QHBoxLayout()
        s2_lbl = QLabel("2 · Creative template")
        s2_lbl.setFont(rounded_display_font(14))
        self._tpl_badge = StatusBadge("AI Auto Director (Default)", "sky")
        s2_top.addWidget(s2_lbl)
        s2_top.addStretch(1)
        s2_top.addWidget(self._tpl_badge)
        s2.addLayout(s2_top)

        tpl_host = QWidget()
        self._tpl_grid = QGridLayout(tpl_host)
        self._tpl_grid.setContentsMargins(0, 0, 0, 0)
        self._tpl_grid.setSpacing(10)
        s2.addWidget(tpl_host)

        self._tpl_desc_lbl = QLabel("")
        self._tpl_desc_lbl.setObjectName("MutedText")
        self._tpl_desc_lbl.setWordWrap(True)
        s2.addWidget(self._tpl_desc_lbl)

        arch_row = QHBoxLayout()
        arch_row.setSpacing(10)
        arch_lbl = QLabel("Visual Archetype")
        arch_lbl.setObjectName("CaptionText")
        self._visual_archetype_combo = QComboBox()
        self._visual_archetype_combo.addItem("Auto (Template Default)", "auto")
        self._visual_archetype_combo.addItem("Swiss Minimalist Editorial", "swiss_minimalist_editorial")
        self._visual_archetype_combo.addItem("Quiet Editorial A24", "quiet_editorial_a24")
        self._visual_archetype_combo.addItem("High-Contrast Luxury", "high_contrast_luxury_aesop")
        self._visual_archetype_combo.addItem("Punchy Kinetic Reels", "punchy_kinetic_reels")
        self._visual_archetype_combo.addItem("Car Edit / Spatial VFX", "car_spatial_vfx")
        self._visual_archetype_combo.setToolTip(
            "Select the 1920x1080 human-directed typography, margin, and color-finishing studio archetype."
        )
        self._visual_archetype_combo.currentIndexChanged.connect(self._on_audio_meme_changed)
        arch_row.addWidget(arch_lbl)
        arch_row.addWidget(self._visual_archetype_combo, 1)
        s2.addLayout(arch_row)
        cc.addWidget(step2)

        # Step 2b: Audio, SFX & Memes Choice Card
        audio_meme_card = QFrame()
        audio_meme_card.setObjectName("GlassCard")
        apply_glass_shadow(audio_meme_card, blur=24, y_offset=6, alpha=16)
        am = QVBoxLayout(audio_meme_card)
        am.setContentsMargins(24, 18, 24, 18)
        am.setSpacing(12)

        am_top = QHBoxLayout()
        am_title = QLabel("Audio, SFX & Memes")
        am_title.setFont(rounded_display_font(14))
        self._audio_meme_badge = StatusBadge("Editorial SFX · Auto CC0 Bed", "sky")
        am_top.addWidget(am_title)
        am_top.addStretch(1)
        am_top.addWidget(self._audio_meme_badge)
        am.addLayout(am_top)

        am_grid = QGridLayout()
        am_grid.setSpacing(10)

        self._meme_mode_combo = QComboBox()
        self._meme_mode_combo.addItem("Off (Clean)", "off")
        self._meme_mode_combo.addItem("Subtle Reaction", "subtle")
        self._meme_mode_combo.addItem("Creator / Viral", "creator_viral")
        self._meme_mode_combo.addItem("My Vault Only", "user_vault_only")

        self._meme_style_combo = QComboBox()
        self._meme_style_combo.addItem("Global", "global")
        self._meme_style_combo.addItem("Indian / Desi & Bollywood", "indian_desi")
        self._meme_style_combo.addItem("Gaming / Sports", "gaming_sports")
        self._meme_style_combo.addItem("Reaction Only", "reaction_only")

        self._sfx_pack_combo = QComboBox()
        self._sfx_pack_combo.addItem("Off", "off")
        self._sfx_pack_combo.addItem("Editorial (Whoosh/Chime)", "editorial")
        self._sfx_pack_combo.addItem("Creator / Meme SFX", "creator_meme")
        self._sfx_pack_combo.addItem("Cinematic", "cinematic")
        self._sfx_pack_combo.setCurrentIndex(1)

        self._sfx_intensity_combo = QComboBox()
        self._sfx_intensity_combo.addItem("Low", "low")
        self._sfx_intensity_combo.addItem("Medium", "medium")
        self._sfx_intensity_combo.addItem("High", "high")
        self._sfx_intensity_combo.setCurrentIndex(1)

        self._music_bed_combo = QComboBox()
        self._music_bed_combo.addItem("Auto Mood (CC0)", "auto_cc0")
        self._music_bed_combo.addItem("Off (Raw Audio)", "off")
        self._music_bed_combo.addItem("Custom Track...", "custom")

        self._custom_music_edit = QLineEdit()
        self._custom_music_edit.setPlaceholderText("Select custom music track (.wav, .mp3, .flac, .ogg)")
        self._custom_music_edit.setEnabled(False)
        self._custom_music_btn = QPushButton("Browse...")
        self._custom_music_btn.setEnabled(False)
        self._custom_music_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._custom_music_btn.clicked.connect(self._on_browse_custom_music)

        custom_row = QHBoxLayout()
        custom_row.setSpacing(6)
        custom_row.addWidget(self._custom_music_edit, 1)
        custom_row.addWidget(self._custom_music_btn)

        am_grid.addWidget(QLabel("Meme Mode"), 0, 0)
        am_grid.addWidget(self._meme_mode_combo, 0, 1)
        am_grid.addWidget(QLabel("Meme Style"), 0, 2)
        am_grid.addWidget(self._meme_style_combo, 0, 3)
        am_grid.addWidget(QLabel("Sound Effects"), 1, 0)
        am_grid.addWidget(self._sfx_pack_combo, 1, 1)
        am_grid.addWidget(QLabel("SFX Intensity"), 1, 2)
        am_grid.addWidget(self._sfx_intensity_combo, 1, 3)
        am_grid.addWidget(QLabel("Music Bed"), 2, 0)
        am_grid.addWidget(self._music_bed_combo, 2, 1)
        am_grid.addWidget(QLabel("Custom Track"), 2, 2)
        am_grid.addLayout(custom_row, 2, 3)
        self._original_audio_combo = QComboBox()
        self._original_audio_combo.addItem("Auto", None)
        for pct in range(101):
            self._original_audio_combo.addItem(f"{pct}%", pct)
        am_grid.addWidget(QLabel("Original Audio"), 3, 0)
        am_grid.addWidget(self._original_audio_combo, 3, 1)
        self._end_card_combo = QComboBox()
        for label, key in (("Auto", "auto"), ("Off", "off"), ("On", "on")):
            self._end_card_combo.addItem(label, key)
        am_grid.addWidget(QLabel("End Card"), 3, 2)
        am_grid.addWidget(self._end_card_combo, 3, 3)
        am.addLayout(am_grid)

        src_row = QHBoxLayout()
        src_row.setSpacing(14)
        src_lbl = QLabel("Meme Sources:")
        src_lbl.setObjectName("CaptionText")
        self._meme_src_builtin_chk = QCheckBox("Built-in Safe")
        self._meme_src_builtin_chk.setChecked(True)
        self._meme_src_public_chk = QCheckBox("Public Memes (Auto-Cache D:)")
        self._meme_src_vault_chk = QCheckBox("My Meme Vault")
        src_row.addWidget(src_lbl)
        src_row.addWidget(self._meme_src_builtin_chk)
        src_row.addWidget(self._meme_src_public_chk)
        src_row.addWidget(self._meme_src_vault_chk)
        src_row.addStretch(1)
        am.addLayout(src_row)

        flags_row = QHBoxLayout()
        flags_row.setSpacing(14)
        self._bollywood_sounds_chk = QCheckBox("Bollywood Dialogue Sounds")
        self._bollywood_sounds_chk.setChecked(False)
        self._bollywood_sounds_chk.setToolTip(
            "Include Bollywood & Indian movie dialogue punchlines synced to story beats "
            "(auto-ducks music -14 dB). Works with visual memes or sound-only."
        )
        self._allow_non_commercial_memes_chk = QCheckBox(
            "Allow Public/Creator Memes on Commercial Templates"
        )
        self._allow_non_commercial_memes_chk.setChecked(False)
        self._allow_non_commercial_memes_chk.setToolTip(
            "By default, public and user-vault memes (CREATOR_MEME license tier) are blocked on "
            "Commercial, Food, Corporate, Educational, and Documentary templates. Check only when "
            "you own rights or accept creator-meme licensing."
        )
        flags_row.addWidget(self._bollywood_sounds_chk)
        flags_row.addWidget(self._allow_non_commercial_memes_chk)
        flags_row.addStretch(1)
        am.addLayout(flags_row)

        for w_sig in (
            self._meme_mode_combo.currentIndexChanged,
            self._sfx_pack_combo.currentIndexChanged,
            self._sfx_intensity_combo.currentIndexChanged,
            self._music_bed_combo.currentIndexChanged,
            self._original_audio_combo.currentIndexChanged,
            self._end_card_combo.currentIndexChanged,
        ):
            w_sig.connect(self._on_audio_meme_changed)
        self._meme_style_combo.currentIndexChanged.connect(self._on_meme_style_changed)
        for chk in (
            self._meme_src_builtin_chk,
            self._meme_src_public_chk,
            self._meme_src_vault_chk,
            self._bollywood_sounds_chk,
            self._allow_non_commercial_memes_chk,
        ):
            chk.toggled.connect(self._on_audio_meme_changed)
        self._custom_music_edit.textChanged.connect(self._on_audio_meme_changed)

        cc.addWidget(audio_meme_card)

        # Step 3: Optional Creative Instructions + Collapsed Optional Advanced Controls
        step3 = QFrame()
        step3.setObjectName("GlassCard")
        apply_glass_shadow(step3, blur=24, y_offset=6, alpha=16)
        s3 = QVBoxLayout(step3)
        s3.setContentsMargins(24, 20, 24, 20)
        s3.setSpacing(12)

        s3_top = QHBoxLayout()
        self._s3_title = QLabel("3 · Creative instructions (optional)")
        self._s3_title.setFont(rounded_display_font(14))
        self._auto_niche_badge = StatusBadge("Niche: Auto-Detect (In Development)", "sky")
        s3_top.addWidget(self._s3_title)
        s3_top.addStretch(1)
        s3_top.addWidget(self._auto_niche_badge)
        s3.addLayout(s3_top)

        self._prompt_edit = QPlainTextEdit()
        self._prompt_edit.setAccessibleName("Creative Instructions")
        self._prompt_edit.setFixedHeight(78)
        self._prompt_edit.setPlaceholderText(
            "Optionally describe your hook, story focus, audience, or mood — or leave blank for AI Auto Director..."
        )
        s3.addWidget(self._prompt_edit)
        self._external_review = QCheckBox("Use OpenRouter for this approved production")
        self._review_asset_ids: tuple[str, ...] = ()
        self._external_review.setToolTip(
            "Allow the brief and derived still images from this run to go to OpenRouter. "
            "Use only synthetic or approved public material."
        )
        s3.addWidget(self._external_review)

        self._opt_drawer = CollapsibleSection(
            "Optional Creative, Niche & Delivery Overrides",
            "Collapsed by default — automatic quality, niche & local export apply automatically",
            expanded=False,
        )
        og = QGridLayout()
        og.setSpacing(10)
        self._niche_combo = QComboBox()
        self._niche_combo.currentTextChanged.connect(self._on_niche_changed)
        self._sub_niche_combo = QComboBox()
        self._brand_combo = QComboBox()
        self._platform_combo = QComboBox()
        self._platform_combo.addItems(["YouTube", "YouTube Shorts", "Instagram Reels", "LinkedIn", "Commercial"])
        self._duration_spin = QSpinBox()
        self._duration_spin.setRange(5, 3600)
        self._duration_spin.setValue(30)
        self._lang_combo = QComboBox()
        self._lang_combo.addItems(["English (Auto)", "Hindi", "Spanish", "Multilingual"])
        self._preset_combo = QComboBox()
        self._preset_combo.addItems(["standard", "high", "preview"])
        self._ref_video_edit = QLineEdit()
        self._ref_video_edit.setPlaceholderText("Optional reference video / link note")
        self._voiceover_edit = QLineEdit()
        self._voiceover_edit.setPlaceholderText("Optional short narration script synthesized locally via Kokoro TTS")
        self._asr_combo = QComboBox()
        self._asr_combo.addItem("Auto (Faster-Whisper INT8 / Whisper)", "auto")
        self._asr_combo.addItem("Faster-Whisper INT8", "faster_whisper")
        self._asr_combo.addItem("Sherpa-ONNX (Hindi / Hinglish)", "sherpa_onnx")
        self._asr_combo.addItem("Whisper.cpp (Fallback)", "whisper_cpp")
        self._denoise_chk = QCheckBox("Clean Voice Audio (DeepFilterNet 48 kHz)")
        self._depth_chk = QCheckBox("2.5D Depth & BiRefNet Cutout (Subject Depth)")

        og.addWidget(QLabel("Niche Override"), 0, 0)
        og.addWidget(self._niche_combo, 0, 1)
        og.addWidget(QLabel("Sub-Niche"), 0, 2)
        og.addWidget(self._sub_niche_combo, 0, 3)
        og.addWidget(QLabel("Brand Profile"), 1, 0)
        og.addWidget(self._brand_combo, 1, 1)
        og.addWidget(QLabel("Target Platform"), 1, 2)
        og.addWidget(self._platform_combo, 1, 3)
        og.addWidget(QLabel("Target Duration (s)"), 2, 0)
        og.addWidget(self._duration_spin, 2, 1)
        og.addWidget(QLabel("Language"), 2, 2)
        og.addWidget(self._lang_combo, 2, 3)
        og.addWidget(QLabel("Delivery Quality"), 3, 0)
        og.addWidget(self._preset_combo, 3, 1)
        og.addWidget(QLabel("Reference Video"), 3, 2)
        og.addWidget(self._ref_video_edit, 3, 3)
        og.addWidget(QLabel("Local AI Voiceover"), 4, 0)
        og.addWidget(self._voiceover_edit, 4, 1)
        og.addWidget(QLabel("Speech Engine"), 4, 2)
        og.addWidget(self._asr_combo, 4, 3)
        og.addWidget(self._denoise_chk, 5, 0, 1, 2)
        og.addWidget(self._depth_chk, 5, 2, 1, 2)
        self._opt_drawer.content_layout.addLayout(og)
        s3.addWidget(self._opt_drawer)
        cc.addWidget(step3)

        # Single Prominent Autonomous Action CTA
        cta_wrap = QHBoxLayout()
        cta_wrap.setSpacing(14)
        self._create_btn = QPushButton("CREATE PROFESSIONAL VIDEO")
        self._create_btn.setObjectName("PrimaryPill")
        self._create_btn.setMinimumSize(290, 52)
        self._create_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        apply_glass_shadow(self._create_btn, blur=24, y_offset=8, alpha=42)
        self._create_btn.clicked.connect(self._emit_create_video)

        cta_note = QLabel("Creates, checks, and exports your edit locally. Try “fast pacing,” “slow pacing,” or “no transitions.”")
        cta_note.setObjectName("MutedText")
        cta_note.setWordWrap(True)
        cta_wrap.addWidget(self._create_btn)
        cta_wrap.addWidget(cta_note, 1)
        cc.addLayout(cta_wrap)

        sl.addWidget(self._create_container)
        self._phase_stack.addWidget(setup_page)

        # =====================================================================
        # PHASE 1: Live Autonomous Production Activity Screen
        # =====================================================================
        activity_page = QWidget()
        al = QVBoxLayout(activity_page)
        al.setContentsMargins(36, 12, 36, 24)
        al.setSpacing(20)

        self._act_banner = AtmosphericBanner(
            "AUTONOMOUS PRODUCTION PIPELINE",
            "Understanding your footage...",
            "You can leave this screen freely — production continues safely in the background worker.",
        )
        self._act_cancel_btn = QPushButton("Cancel Production")
        self._act_cancel_btn.setObjectName("PearlPill")
        self._act_cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._act_cancel_btn.clicked.connect(self.cancel_production_requested.emit)
        self._act_banner.right_layout.addWidget(self._act_cancel_btn, alignment=Qt.AlignmentFlag.AlignVCenter)
        al.addWidget(self._act_banner)

        prog_card = QFrame()
        prog_card.setObjectName("GlassCard")
        apply_glass_shadow(prog_card, blur=24, y_offset=6, alpha=16)
        pl = QVBoxLayout(prog_card)
        pl.setContentsMargins(24, 20, 24, 22)
        pl.setSpacing(12)

        top_pr = QHBoxLayout()
        self._act_status_lbl = QLabel("Starting...")
        self._act_status_lbl.setFont(rounded_display_font(16))
        self._act_badge = StatusBadge("Running", "running")
        top_pr.addWidget(self._act_status_lbl, 1)
        top_pr.addWidget(self._act_badge)
        pl.addLayout(top_pr)

        self._act_progress = QProgressBar()
        self._act_progress.setRange(0, 100)
        pl.addWidget(self._act_progress)

        self._act_err_lbl = QLabel("")
        self._act_err_lbl.setStyleSheet(f"color: {COLORS['danger']}; font-size: 13px;")
        self._act_err_lbl.setWordWrap(True)
        self._act_err_lbl.setVisible(False)
        pl.addWidget(self._act_err_lbl)

        self._stages_host = QWidget()
        self._stages_grid = QVBoxLayout(self._stages_host)
        self._stages_grid.setContentsMargins(0, 4, 0, 4)
        self._stages_grid.setSpacing(8)
        pl.addWidget(self._stages_host)

        self._decisions_lbl = QLabel("")
        self._decisions_lbl.setObjectName("MutedText")
        self._decisions_lbl.setWordWrap(True)
        pl.addWidget(self._decisions_lbl)

        act_btns = QHBoxLayout()
        self._act_back_btn = QPushButton("Back to Studio")
        self._act_back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._act_back_btn.clicked.connect(self.new_creation_requested.emit)
        self._act_retry_btn = QPushButton("Retry Production")
        self._act_retry_btn.setObjectName("PrimaryPill")
        self._act_retry_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._act_retry_btn.clicked.connect(self.retry_production_requested.emit)
        act_btns.addStretch(1)
        act_btns.addWidget(self._act_back_btn)
        act_btns.addWidget(self._act_retry_btn)
        pl.addLayout(act_btns)

        al.addWidget(prog_card)
        al.addStretch(1)
        self._phase_stack.addWidget(activity_page)

        # =====================================================================
        # PHASE 2: Final Production Delivery & Publishing Screen
        # =====================================================================
        delivery_page = QWidget()
        dl = QVBoxLayout(delivery_page)
        dl.setContentsMargins(36, 12, 36, 28)
        dl.setSpacing(20)

        del_banner = AtmosphericBanner(
            "PRODUCTION COMPLETE",
            "Your finished video is ready",
            "Review local playback, verify quality specifications, save your copy, or inspect optional deliverables.",
        )
        new_vid_btn = QPushButton("Create Another Video")
        new_vid_btn.setObjectName("PearlPill")
        new_vid_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_vid_btn.clicked.connect(self.new_creation_requested.emit)
        del_banner.right_layout.addWidget(new_vid_btn, alignment=Qt.AlignmentFlag.AlignVCenter)
        dl.addWidget(del_banner)

        del_split = QHBoxLayout()
        del_split.setSpacing(20)

        # Left: Cinema Playback + Download / Manual Edit
        left_del = QFrame()
        left_del.setObjectName("ElevatedGlassCard")
        apply_glass_shadow(left_del, blur=26, y_offset=8, alpha=16)
        ldl = QVBoxLayout(left_del)
        ldl.setContentsMargins(20, 20, 20, 20)
        ldl.setSpacing(14)

        self._del_player = VideoPreviewPlayer()
        self._del_player.setFixedHeight(285)
        ldl.addWidget(self._del_player)

        self._del_specs_lbl = QLabel("Duration: -  ·  Resolution: -  ·  Encoder: -")
        self._del_specs_lbl.setObjectName("MutedText")
        self._del_specs_lbl.setWordWrap(True)
        ldl.addWidget(self._del_specs_lbl)

        del_actions = QHBoxLayout()
        del_actions.setSpacing(10)
        self._download_btn = QPushButton("Save Video Copy...")
        self._download_btn.setObjectName("PrimaryPill")
        self._download_btn.setIcon(svg_icon("outputs", "#FFFFFF", 15))
        self._download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._download_btn.clicked.connect(self._on_download_copy)

        manual_tl_btn = QPushButton("Refine in Manual Timeline")
        manual_tl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        manual_tl_btn.clicked.connect(lambda: self.open_advanced_requested.emit("timeline"))

        del_actions.addWidget(self._download_btn)
        self._export_nle_btn = QPushButton("Export Pro NLE (XML/EDL)...")
        self._export_nle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_nle_btn.clicked.connect(self._on_export_nle)
        del_actions.addWidget(self._export_nle_btn)
        del_actions.addWidget(manual_tl_btn)
        self._play_exported_btn = QPushButton("Play Exported Video")
        self._play_exported_btn.setVisible(False)
        self._play_exported_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._play_exported_btn.clicked.connect(self._on_play_exported)
        del_actions.addWidget(self._play_exported_btn)
        self._last_exported_path: str | None = None
        del_actions.addStretch(1)
        ldl.addLayout(del_actions)
        ldl.addStretch(1)
        del_split.addWidget(left_del, 3)

        # Right: AI Creative Direction & Capabilities, Quality Review, Creative Improvements, YouTube Delivery
        right_del = QVBoxLayout()
        right_del.setSpacing(14)

        dir_card = QFrame()
        dir_card.setObjectName("GlassCard")
        apply_glass_shadow(dir_card, blur=22, y_offset=6, alpha=14)
        dcl = QVBoxLayout(dir_card)
        dcl.setContentsMargins(20, 16, 20, 16)
        dcl.setSpacing(8)
        dt = QLabel("AI Creative Direction & Selected Capabilities")
        dt.setFont(rounded_display_font(13.5))
        dcl.addWidget(dt)
        self._del_direction_lbl = QLabel("Awaiting AI creative direction summary...")
        self._del_direction_lbl.setObjectName("MutedText")
        self._del_direction_lbl.setWordWrap(True)
        dcl.addWidget(self._del_direction_lbl)
        right_del.addWidget(dir_card)

        imp_card = QFrame()
        imp_card.setObjectName("GlassCard")
        apply_glass_shadow(imp_card, blur=22, y_offset=6, alpha=14)
        icl = QVBoxLayout(imp_card)
        icl.setContentsMargins(20, 16, 20, 16)
        icl.setSpacing(8)
        it = QLabel("Request Creative Improvements")
        it.setFont(rounded_display_font(13.5))
        icl.addWidget(it)
        self._improve_edit = QPlainTextEdit()
        self._improve_edit.setAccessibleName("Improvement Instructions")
        self._improve_edit.setFixedHeight(64)
        self._improve_edit.setPlaceholderText(
            "Request edits (e.g., punchier hook, warmer film grade, adjust title timing or VFX intensity)..."
        )
        icl.addWidget(self._improve_edit)
        self._improve_btn = QPushButton("Improve Production with AI")
        self._improve_btn.setObjectName("PearlPill")
        self._improve_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._improve_btn.clicked.connect(self._on_request_improvements)
        icl.addWidget(self._improve_btn)
        right_del.addWidget(imp_card)

        rev_card = QFrame()
        rev_card.setObjectName("GlassCard")
        apply_glass_shadow(rev_card, blur=22, y_offset=6, alpha=14)
        rcl = QVBoxLayout(rev_card)
        rcl.setContentsMargins(20, 18, 20, 18)
        rcl.setSpacing(10)
        rt = QLabel("Quality Review")
        rt.setFont(rounded_display_font(14))
        rcl.addWidget(rt)
        self._del_qc_lbl = QLabel(
            "The worker verifies the rendered video and its SHA-256. See the production log for the review performed."
        )
        self._del_qc_lbl.setObjectName("MutedText")
        self._del_qc_lbl.setWordWrap(True)
        rcl.addWidget(self._del_qc_lbl)
        right_del.addWidget(rev_card)

        yt_card = QFrame()
        yt_card.setObjectName("GlassCard")
        apply_glass_shadow(yt_card, blur=22, y_offset=6, alpha=14)
        ycl = QVBoxLayout(yt_card)
        ycl.setContentsMargins(20, 18, 20, 18)
        ycl.setSpacing(10)
        yt_hdr = QHBoxLayout()
        yt_title = QLabel("YouTube Delivery")
        yt_title.setFont(rounded_display_font(14))
        yt_hdr.addWidget(yt_title, 1)
        yt_hdr.addWidget(StatusBadge("Publishing Offline / Disabled", "planned"))
        ycl.addLayout(yt_hdr)

        yt_note = QLabel(
            "Prepare a thumbnail and editable metadata draft from the final video. "
            "The draft uses private visibility."
        )
        yt_note.setObjectName("MutedText")
        yt_note.setWordWrap(True)
        ycl.addWidget(yt_note)

        self._prepare_delivery_btn = QPushButton("Prepare Thumbnail and Metadata")
        self._prepare_delivery_btn.clicked.connect(self._on_prepare_delivery)
        ycl.addWidget(self._prepare_delivery_btn)
        right_del.addWidget(yt_card)
        right_del.addStretch(1)

        del_split.addLayout(right_del, 2)
        dl.addLayout(del_split)
        self._phase_stack.addWidget(delivery_page)

        root.addWidget(center, alignment=Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        root.addStretch(1)

    def _on_hero_select_studio(self, aspect: str, mode: str) -> None:
        self._format_seg.set_current(aspect, emit=True)
        self._mode_seg.set_current(mode, emit=True)
        # Smooth scroll down cleanly into unified creation inputs
        self._scroll.verticalScrollBar().setValue(460)

    def set_studio_format(self, aspect: str) -> None:
        self._format_seg.set_current(aspect, emit=True)

    def set_operating_mode(self, op_mode: str) -> None:
        self._operating_mode = op_mode
        if op_mode == "assisted":
            self._opt_drawer.set_expanded(True)
        elif op_mode == "autonomous":
            self._opt_drawer.set_expanded(False)

    def set_llm_backend(self, backend: str) -> None:
        self._llm_backend = "openvino_genai" if backend == "openvino_genai" else "llama_cpp"

    def _on_format_changed(self, aspect: str) -> None:
        self._aspect = aspect
        if aspect == "9:16":
            self._studio_heading.setText("Vertical Studio · 9:16")
            self._studio_sub.setText(
                "Instagram Reels, YouTube Shorts, Stories & vertical ads · Automatic defaults active."
            )
            if self._platform_combo.currentText() == "YouTube":
                self._platform_combo.setCurrentText("Instagram Reels")
        else:
            self._studio_heading.setText("Landscape Studio · 16:9")
            self._studio_sub.setText(
                "YouTube videos, commercials, films, documentaries & podcasts · Automatic defaults active."
            )
            if self._platform_combo.currentText() in ("Instagram Reels", "YouTube Shorts"):
                self._platform_combo.setCurrentText("YouTube")

    def _on_mode_changed(self, mode: str) -> None:
        self._mode = mode
        if mode == "generate":
            self._s1_title.setText("1 · Reference footage or audio (optional for generation)")
            self._s3_title.setText("3 · Describe the video to generate")
            self._prompt_edit.setPlaceholderText(
                "Describe scenes, visual mood, pacing, and story (generative video is currently unavailable)..."
            )
            self.select_template("custom-video-generation")
        else:
            self._s1_title.setText("1 · Upload footage, images, and optional audio")
            self._s3_title.setText("3 · Creative instructions (optional)")
            self._prompt_edit.setPlaceholderText(
                "Optionally describe your hook, story focus, audience, or mood — or leave blank for AI Auto Director..."
            )
            if self._selected_template_id == "custom-video-generation":
                self.select_template("ai-auto-director")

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
            card.setMinimumHeight(96)
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 11, 14, 11)
            cl.setSpacing(3)

            top = QHBoxLayout()
            name = QLabel(tpl["name"])
            name.setFont(ui_font(10.5, weight=ui_font().Weight.DemiBold))
            status_txt = "Requires Gen Engine" if tid == "custom-video-generation" else ("Default Auto" if tid == "ai-auto-director" else tpl["category"])
            cat = QLabel(status_txt)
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
            self._tpl_grid.addWidget(card, idx // 3, idx % 3)

        self.select_template(self._selected_template_id)

    def set_brands(self, brands: list[dict[str, Any]]) -> None:
        self._brands = list(brands)
        cur = self._brand_combo.currentText()
        self._brand_combo.clear()
        self._brand_combo.addItem("No Brand Override", "")
        for b in self._brands:
            self._brand_combo.addItem(b["name"], b["brand_id"])
        if cur:
            self._brand_combo.setCurrentText(cur)

    def apply_brand_profile(self, brand: dict[str, Any]) -> None:
        self._brand_combo.setCurrentText(brand["name"])
        if brand.get("platform"):
            self._platform_combo.setCurrentText(brand["platform"])
        self._phase_stack.setCurrentIndex(0)

    def _on_niche_changed(self, niche: str) -> None:
        subs = self._niches.get(niche, [])
        self._sub_niche_combo.clear()
        self._sub_niche_combo.addItems(subs)
        if niche.startswith("Auto-Detect"):
            self._auto_niche_badge.set_status("Niche: Auto-Detect (In Development)", "sky")
        else:
            self._auto_niche_badge.set_status(f"Niche: {niche}", "active")

    def select_template(self, template_id: str) -> None:
        self._selected_template_id = template_id
        for tid, card in self._template_cards.items():
            card.setObjectName("SelectedGlassCard" if tid == template_id else "GlassCard")
            card.style().unpolish(card)
            card.style().polish(card)
        tpl = next((t for t in self._templates if t["template_id"] == template_id), None)
        if tpl:
            note = " (Default)" if template_id == "ai-auto-director" else ""
            self._tpl_badge.set_status(f"{tpl['name']}{note}", "sky")
            self._tpl_desc_lbl.setText(tpl["description"])

    def load_project_state(
        self,
        project_id: str | None,
        project_name: str,
        intent: dict[str, Any] | None,
        assets: list[dict[str, Any]],
    ) -> None:
        asset_ids = tuple(sorted(asset["asset_id"] for asset in assets))
        if project_id != self._project_id or asset_ids != self._review_asset_ids:
            self._external_review.setChecked(False)
        self._review_asset_ids = asset_ids
        self._project_id = project_id
        if project_id:
            self._hero.set_context_label(f"Active: {project_name} · {len(assets)} clips · 11 Adaptive Styles")
        else:
            self._hero.set_context_label("100% Local QSV Engine · Autonomous Pipeline Ready")

        if intent:
            niche = intent.get("niche") or "General Creator"
            if niche == "General Creator":
                self._niche_combo.setCurrentIndex(0)
            else:
                if self._niche_combo.findText(niche) < 0:
                    self._niche_combo.addItem(niche)
                self._niche_combo.setCurrentText(niche)
            self._sub_niche_combo.setCurrentText(intent.get("sub_niche", ""))
            self._prompt_edit.setPlainText(intent.get("prompt", ""))
            self._platform_combo.setCurrentText(intent.get("platform", "Instagram Reels"))
            self._duration_spin.setValue(int(intent.get("target_duration_seconds", 30)))
            self._preset_combo.setCurrentText(intent.get("render_quality_preset", "standard"))
            if intent.get("brand_name"):
                self._brand_combo.setCurrentText(intent["brand_name"])
            if intent.get("updated_at") is not None and isinstance(intent.get("creative_choices"), dict):
                self.set_creative_choices(intent["creative_choices"])
            if intent.get("updated_at") is not None and "bollywood_sounds" in intent:
                self._bollywood_sounds_chk.blockSignals(True)
                self._bollywood_sounds_chk.setChecked(bool(intent.get("bollywood_sounds", False)))
                self._bollywood_sounds_chk.blockSignals(False)
                self._visual_archetype_combo.blockSignals(True)
                va_value = intent.get("visual_archetype", "auto")
                va_idx = self._visual_archetype_combo.findData("swiss_minimalist_editorial" if va_value == "swiss_minimalist_coffee" else va_value)
                self._visual_archetype_combo.setCurrentIndex(va_idx if va_idx >= 0 else 0)
                self._visual_archetype_combo.blockSignals(False)
                self._on_audio_meme_changed()
            self.select_template(intent.get("template_id", "ai-auto-director"))

        self._render_clips_strip(assets)

    def _render_clips_strip(self, assets: list[dict[str, Any]]) -> None:
        self._clip_count_lbl.setText(f"{len(assets)} file{'s' if len(assets) != 1 else ''} attached")
        clear_layout(self._clips_row)
        if not assets:
            lbl = QLabel("No clips attached yet — drop video, images, or audio above to begin.")
            lbl.setObjectName("CaptionText")
            self._clips_row.addWidget(lbl)
            self._clips_row.addStretch(1)
            return

        for asset in assets[:6]:
            card = QFrame()
            card.setObjectName("SoftInsetCard")
            card.setFixedWidth(164)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(10, 10, 10, 10)
            cl.setSpacing(6)

            thumb = QLabel("MEDIA")
            thumb.setFixedSize(144, 80)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb.setStyleSheet("background-color: #0F172A; color: #CBD5E1; border-radius: 10px; font-size: 10px;")
            if self._project_id and asset["asset_kind"] != "audio":
                def _apply(pix: QPixmap | None, target: QLabel = thumb) -> None:
                    if pix is not None and shiboken6.isValid(target):
                        target.setPixmap(pix.scaled(144, 80, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                self._thumb_cache.fetch(self._project_id, asset["asset_id"], asset["sha256"], _apply)
            else:
                thumb.setText("AUDIO TRACK" if asset["asset_kind"] == "audio" else "IMAGE")

            cl.addWidget(thumb)
            meta = QLabel(f"{asset['asset_kind'].capitalize()} · {format_ms(asset['duration_seconds'] * 1000)}")
            meta.setObjectName("CaptionText")
            cl.addWidget(meta)
            self._clips_row.addWidget(card)
        self._clips_row.addStretch(1)

    def collect_intent(self) -> dict[str, Any]:
        raw_niche = self._niche_combo.currentText()
        niche = "General Creator" if raw_niche.startswith("Auto-Detect") or not raw_niche else raw_niche
        brand_id = self._brand_combo.currentData()
        brand = next((b for b in self._brands if b["brand_id"] == brand_id), None)
        return {
            "prompt": self._prompt_edit.toPlainText().strip(),
            "niche": niche,
            "sub_niche": self._sub_niche_combo.currentText().strip(),
            "template_id": self._selected_template_id,
            "audience": "",
            "objective": self._ref_video_edit.text().strip(),
            "platform": self._platform_combo.currentText().strip() or "YouTube",
            "brand_name": brand["name"] if brand else "",
            "brand_accent_hex": brand.get("accent_hex", "#1D9BF0") if brand else "#1D9BF0",
            "brand_constraints": brand.get("rules", []) if brand else [],
            "target_duration_seconds": int(self._duration_spin.value()),
            "aspect_ratio": self._aspect,
            "render_quality_preset": self._preset_combo.currentText(),
            "voiceover_text": self._voiceover_edit.text().strip(),
            "denoise_dialogue": self._denoise_chk.isChecked(),
            "enable_depth_parallax": self._depth_chk.isChecked(),
            "asr_backend": str(self._asr_combo.currentData() or "auto"),
            "llm_backend": self._llm_backend,
            "creative_choices": self.get_creative_choices(),
            "bollywood_sounds": self._bollywood_sounds_chk.isChecked(),
            "visual_archetype": str(self._visual_archetype_combo.currentData() or "auto"),
        }

    def _on_meme_style_changed(self, *_args) -> None:
        style = str(self._meme_style_combo.currentData() or "global")
        mode = str(self._meme_mode_combo.currentData() or "off")
        if style == "indian_desi" and mode != "off":
            self._bollywood_sounds_chk.blockSignals(True)
            self._bollywood_sounds_chk.setChecked(True)
            self._bollywood_sounds_chk.blockSignals(False)
        self._on_audio_meme_changed()

    def _on_browse_custom_music(self) -> None:
        from leafray_stack.runtime_paths import resolve_data_root

        start_dir = str(resolve_data_root() / "assets" / "user_music")
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Custom Background Music Track",
            start_dir,
            "Audio Files (*.wav *.mp3 *.flac *.ogg *.m4a)",
        )
        if path:
            self._music_bed_combo.setCurrentIndex(self._music_bed_combo.findData("custom"))
            self._custom_music_edit.setText(str(Path(path)))

    def _on_audio_meme_changed(self, *_args) -> None:
        is_custom = str(self._music_bed_combo.currentData() or "auto_cc0") == "custom"
        self._custom_music_edit.setEnabled(is_custom)
        self._custom_music_btn.setEnabled(is_custom)
        choices = self.get_creative_choices()
        meme_lbl = {
            "off": "Memes Off",
            "subtle": "Subtle Memes",
            "creator_viral": "Viral Memes",
            "user_vault_only": "Vault Memes",
        }.get(choices["meme_mode"], "Memes Off")
        sfx_lbl = {
            "off": "SFX Off",
            "editorial": "Editorial SFX",
            "creator_meme": "Creator SFX",
            "cinematic": "Cinematic SFX",
        }.get(choices["sfx_pack"], "Editorial SFX")
        bed_lbl = {
            "auto_cc0": "Auto CC0 Bed",
            "off": "Raw Audio",
            "custom": "Custom Track",
        }.get(choices["music_bed_mode"], "Auto CC0 Bed")
        bolly_lbl = ""
        if self._bollywood_sounds_chk.isChecked():
            cache = Path(r"D:\LeafRayData\assets\bollywood_memes_cache\audio")
            bolly_lbl = " · Bollywood Audio" if any(cache.glob("*.wav")) else " · Bollywood audio cache empty"
        elif choices["meme_mode"] != "off" and not choices["allow_non_commercial_memes"] and self._selected_template_id in (
            "commercial-ads", "restaurant-food", "educational", "documentary", "personal-branding"
        ):
            bolly_lbl = " · Creator assets restricted by commercial guard"
        self._audio_meme_badge.set_status(f"{meme_lbl} · {sfx_lbl} · {bed_lbl}{bolly_lbl}", "sky")
        self.creative_choices_changed.emit({
            **choices,
            "bollywood_sounds": self._bollywood_sounds_chk.isChecked(),
            "visual_archetype": str(self._visual_archetype_combo.currentData() or "auto"),
        })

    def get_creative_choices(self) -> dict[str, Any]:
        sources: list[str] = []
        if self._meme_src_builtin_chk.isChecked():
            sources.append("builtin_safe")
        if self._meme_src_public_chk.isChecked():
            sources.append("public_memes")
        if self._meme_src_vault_chk.isChecked():
            sources.append("user_vault")
        bed_mode = str(self._music_bed_combo.currentData() or "auto_cc0")
        custom_path = self._custom_music_edit.text().strip() or None
        if bed_mode == "custom" and not custom_path:
            bed_mode = "auto_cc0"
        return {
            "meme_mode": str(self._meme_mode_combo.currentData() or "off"),
            "meme_sources": sources,
            "meme_style": str(self._meme_style_combo.currentData() or "global"),
            "sfx_pack": str(self._sfx_pack_combo.currentData() or "editorial"),
            "sfx_intensity": str(self._sfx_intensity_combo.currentData() or "medium"),
            "music_bed_mode": bed_mode,
            "custom_music_path": custom_path if bed_mode == "custom" else None,
            "allow_non_commercial_memes": self._allow_non_commercial_memes_chk.isChecked(),
            "original_audio_pct": self._original_audio_combo.currentData(),
            "end_card_mode": self._end_card_combo.currentData(),
        }

    def set_creative_choices(self, choices: dict[str, Any]) -> None:
        if not isinstance(choices, dict):
            return
        widgets = (
            self._meme_mode_combo,
            self._meme_style_combo,
            self._sfx_pack_combo,
            self._sfx_intensity_combo,
            self._music_bed_combo,
            self._original_audio_combo,
            self._end_card_combo,
            self._meme_src_builtin_chk,
            self._meme_src_public_chk,
            self._meme_src_vault_chk,
            self._bollywood_sounds_chk,
            self._allow_non_commercial_memes_chk,
            self._custom_music_edit,
            self._visual_archetype_combo,
        )
        for w in widgets:
            w.blockSignals(True)
        try:
            for combo, key in (
                (self._meme_mode_combo, "meme_mode"),
                (self._meme_style_combo, "meme_style"),
                (self._sfx_pack_combo, "sfx_pack"),
                (self._sfx_intensity_combo, "sfx_intensity"),
                (self._music_bed_combo, "music_bed_mode"),
                (self._original_audio_combo, "original_audio_pct"),
                (self._end_card_combo, "end_card_mode"),
            ):
                idx = combo.findData(choices.get(key))
                if idx >= 0:
                    combo.setCurrentIndex(idx)
            srcs = set(choices.get("meme_sources") or [])
            if srcs:
                self._meme_src_builtin_chk.setChecked("builtin_safe" in srcs)
                self._meme_src_public_chk.setChecked("public_memes" in srcs)
                self._meme_src_vault_chk.setChecked("user_vault" in srcs)
            self._custom_music_edit.setText(str(choices.get("custom_music_path") or ""))
            self._allow_non_commercial_memes_chk.setChecked(bool(choices.get("allow_non_commercial_memes", False)))
            if "bollywood_sounds" in choices:
                self._bollywood_sounds_chk.setChecked(bool(choices.get("bollywood_sounds", False)))
            if "visual_archetype" in choices:
                va_value = choices.get("visual_archetype")
                va_idx = self._visual_archetype_combo.findData("swiss_minimalist_editorial" if va_value == "swiss_minimalist_coffee" else va_value)
                if va_idx >= 0:
                    self._visual_archetype_combo.setCurrentIndex(va_idx)
        finally:
            for w in widgets:
                w.blockSignals(False)
        self._on_audio_meme_changed()

    def take_external_review_approval(self) -> bool:
        approved = self._external_review.isChecked()
        self._external_review.setChecked(False)
        return approved

    def _emit_create_video(self) -> None:
        self.create_video_requested.emit(self.collect_intent(), self._mode)

    def apply_run_state(self, run: dict[str, Any]) -> None:
        status = run.get("status", "idle")
        if status == "idle":
            self._del_player.clear_media()
            self._phase_stack.setCurrentIndex(0)
            self._scroll.verticalScrollBar().setValue(0)
            return

        if status == "succeeded" and run.get("artifact") and run.get("artifact_path"):
            art = run["artifact"]
            self._last_artifact = art
            self._last_artifact_path = run["artifact_path"]
            self._prepare_delivery_btn.setEnabled(art.get("mode") == "final")
            dur = format_ms(art.get("total_duration_ms")) if art.get("total_duration_ms") else "-"
            enc = "Intel Quick Sync (H.264)" if art.get("encoder") == "h264_qsv" else "CPU (H.264)"
            self._del_specs_lbl.setText(
                f"Duration: {dur}  ·  Resolution: {art.get('width', '-')}×{art.get('height', '-')} ({run.get('aspect_ratio')})  ·  "
                f"Encoder: {enc}  ·  Size: {format_bytes(art.get('size_bytes'))}  ·  SHA-256: {art['sha256'][:12]}..."
            )
            evaluation = art.get("creative_evaluation") or {}
            acceptance = art.get("acceptance") or {}
            attempts = evaluation.get("provider_attempts") or []
            accepted_calls = sum(event.get("ok") is True for event in attempts)
            notes = [
                "Video validation passed.",
                "Creative API review completed." if evaluation.get("state") == "evaluated"
                else "Creative review pending operator review." if acceptance.get("creative") == "pending"
                else "Local technical and editorial checks completed.",
            ]
            if evaluation.get("refinement_attempted"):
                notes.append("Selected the corrected preview." if evaluation.get("refinement_selected")
                             else "Retained the original preview after comparison.")
            if attempts:
                notes.append(f"OpenRouter validated {accepted_calls} of {len(attempts)} task responses.")
            self._del_qc_lbl.setText(" ".join(notes))

            cdir = evaluation.get("creative_direction") or {}
            engines = evaluation.get("engines_executed") or []
            caps = cdir.get("selected_capabilities") or []
            t_decs = evaluation.get("timestamped_decisions") or []
            dir_lines = []
            if cdir.get("theme") or cdir.get("niche"):
                dir_lines.append(f"Direction: {cdir.get('niche', '')} — {cdir.get('theme', '')}")
            if cdir.get("art_style"):
                dir_lines.append(f"Art Style: {cdir['art_style']}")
            if cdir.get("hook_strategy"):
                dir_lines.append(f"Hook: {cdir['hook_strategy']}")
            if caps:
                dir_lines.append(f"Capabilities: {', '.join(caps[:8])}")
            if engines:
                dir_lines.append(f"Engines Executed ({len(engines)}): {', '.join(engines[:10])}")
            if cdir.get("revision_rationale"):
                dir_lines.append(f"AI Refinement: {cdir['revision_rationale']}")
            if t_decs:
                sample_d = [f"@{d.get('time_s', 0)}s {d.get('decision', '')}" for d in t_decs[:4]]
                dir_lines.append("Timeline Beats: " + " · ".join(sample_d))
            self._del_direction_lbl.setText("\n".join(dir_lines) if dir_lines else "Local timeline production completed.")
            self._play_exported_btn.setVisible(False)
            self._last_exported_path = None

            self._del_player.load_media(run["artifact_path"], label="Finished Video")
            self._phase_stack.setCurrentIndex(2)
            self._scroll.verticalScrollBar().setValue(0)
            self._scroll.verticalScrollBar().setValue(0)
            return

        # Running, failed, cancelled, or blocked_capability -> Production Activity Phase
        prev_idx = self._phase_stack.currentIndex()
        self._phase_stack.setCurrentIndex(1)
        if prev_idx != 1:
            self._scroll.verticalScrollBar().setValue(0)
        self._act_status_lbl.setText(run.get("headline") or "Processing...")
        badge_map = {
            "running": ("Active Pipeline", "running"),
            "failed": ("Failed", "failed"),
            "cancelled": ("Cancelled", "cancelled"),
            "blocked_capability": ("Capability Unavailable", "blocked"),
        }
        btxt, bvar = badge_map.get(status, ("Active", "sky"))
        self._act_badge.set_status(btxt, bvar)

        stages = run.get("stages", [])
        self._act_progress.setValue(run.get("progress", 0))

        err = run.get("error_message")
        self._act_err_lbl.setText(err or "")
        self._act_err_lbl.setVisible(bool(err))
        self._act_cancel_btn.setVisible(status == "running")
        self._act_retry_btn.setVisible(status in ("failed", "cancelled", "blocked_capability"))

        clear_layout(self._stages_grid)
        for st in stages:
            row = QFrame()
            row.setObjectName("SoftInsetCard")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(14, 9, 14, 9)
            rl.setSpacing(10)
            t = QLabel(st["title"])
            t.setFont(ui_font(10.5, weight=ui_font().Weight.DemiBold))
            note = QLabel(st["note"])
            note.setObjectName("CaptionText")
            rl.addWidget(t)
            rl.addWidget(note, 1)
            st_badge_var = {
                "succeeded": "succeeded",
                "running": "running",
                "failed": "failed",
                "cancelled": "cancelled",
                "planned": "planned",
                "skipped": "planned",
            }.get(st["status"], "pending")
            label_map = {
                "succeeded": "Completed",
                "running": "In Progress",
                "failed": "Blocked",
                "cancelled": "Cancelled",
                "planned": "Planned",
                "skipped": "Skipped",
                "pending": "Queued",
            }
            rl.addWidget(StatusBadge(label_map.get(st["status"], st["status"]), st_badge_var))
            self._stages_grid.addWidget(row)

        decs = run.get("decisions", [])
        self._decisions_lbl.setText("Production Log: " + "  |  ".join(decs) if decs else "")

    def _on_prepare_delivery(self) -> None:
        if self._last_artifact:
            self.prepare_delivery_requested.emit(self._last_artifact["project_id"], self._last_artifact["artifact_id"])

    def _on_download_copy(self) -> None:
        if not self._last_artifact:
            return
        aid = self._last_artifact["artifact_id"]
        pid = self._last_artifact["project_id"]
        from leafray_stack.runtime_paths import outputs_dir

        dest, _ = QFileDialog.getSaveFileName(self, "Save Finished Video", str(outputs_dir() / f"leafray-{aid}.mp4"), "MP4 Video (*.mp4)")
        if dest:
            self.export_artifact_requested.emit(pid, aid, str(Path(dest)))

    def _on_export_nle(self) -> None:
        if not self._last_artifact:
            return
        aid = self._last_artifact["artifact_id"]
        pid = self._last_artifact["project_id"]
        from leafray_stack.runtime_paths import outputs_dir

        dest, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export Pro NLE Timeline",
            str(outputs_dir() / f"leafray-{aid}.xml"),
            "FCP7 XML (DaVinci Resolve / Premiere) (*.xml);;CMX 3600 EDL (*.edl)",
        )
        if dest:
            fmt = "edl" if (dest.lower().endswith(".edl") or "EDL" in selected_filter) else "xml"
            if not dest.lower().endswith((".xml", ".edl")):
                dest = f"{dest}.{fmt}"
            self.export_nle_requested.emit(pid, aid, str(Path(dest)), fmt)

    def mark_exported_path(self, exported_path: str) -> None:
        self._last_exported_path = exported_path
        self._play_exported_btn.setVisible(bool(exported_path))

    def _on_play_exported(self) -> None:
        if self._last_exported_path:
            self._del_player.load_media(self._last_exported_path, label="Exported Video")
            self._del_player.toggle_play()

    def _on_request_improvements(self) -> None:
        notes = self._improve_edit.toPlainText().strip()
        self.request_improvements_requested.emit(notes)
