"""Liquid Sky Media Library: visual clip gallery, 540p proxy preparation, and playback."""

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
import shiboken6
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..icons import svg_icon
from ..theme import COLORS, apply_glass_shadow, rounded_display_font, ui_font
from ..widgets.common import DropMediaZone, format_bytes, format_ms
from ..widgets.thumbnail_cache import ThumbnailCache
from ..widgets.video_player import VideoPreviewPlayer


class MediaLibraryView(QWidget):
    """Visual media library with cached thumbnails, proxy prep, and verified playback."""

    import_files_requested = Signal(list)
    generate_proxy_requested = Signal(str)
    analyze_asset_requested = Signal(str)
    preview_asset_requested = Signal(str)

    def __init__(self, thumb_cache: ThumbnailCache, parent: QWidget | None = None):
        super().__init__(parent)
        self._thumb_cache = thumb_cache
        self._assets: list[dict[str, Any]] = []
        self._project_id: str | None = None
        self._selected_asset_id: str | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(36, 14, 36, 26)
        root.setSpacing(18)

        t_col = QVBoxLayout()
        t_col.setSpacing(3)
        title = QLabel("Media Library")
        title.setFont(rounded_display_font(23))
        sub = QLabel("Imported project clips, cached thumbnails, fast 540p edit proxies, and instant preview.")
        sub.setObjectName("MutedText")
        t_col.addWidget(title)
        t_col.addWidget(sub)
        root.addLayout(t_col)

        self._drop_zone = DropMediaZone()
        self._drop_zone.files_selected.connect(self.import_files_requested.emit)
        root.addWidget(self._drop_zone)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(12)
        root.addWidget(splitter, 1)

        left = QFrame()
        left.setObjectName("GlassCard")
        apply_glass_shadow(left, blur=22, y_offset=6, alpha=14)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(16, 16, 16, 16)
        ll.setSpacing(10)

        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(["Clip", "Type", "Duration", "Size", "Proxy"])
        hdr_view = self._table.horizontalHeader()
        hdr_view.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self._table.setColumnWidth(0, 108)
        hdr_view.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (2, 3, 4):
            hdr_view.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._table.verticalHeader().setDefaultSectionSize(62)
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.itemSelectionChanged.connect(self._on_select)
        ll.addWidget(self._table)
        splitter.addWidget(left)

        right = QFrame()
        right.setObjectName("GlassCard")
        apply_glass_shadow(right, blur=22, y_offset=6, alpha=14)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(16, 16, 16, 16)
        rl.setSpacing(12)

        self._player = VideoPreviewPlayer()
        rl.addWidget(self._player, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self._proxy_btn = QPushButton("Prepare 540p Proxy")
        self._proxy_btn.setEnabled(False)
        self._proxy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._proxy_btn.clicked.connect(self._emit_proxy)
        self._analyze_btn = QPushButton("Analyze Shots")
        self._analyze_btn.setObjectName("PrimaryPill")
        self._analyze_btn.setIcon(svg_icon("analysis", "#FFFFFF", 15))
        self._analyze_btn.setEnabled(False)
        self._analyze_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._analyze_btn.clicked.connect(self._emit_analyze)
        btn_row.addWidget(self._proxy_btn)
        btn_row.addWidget(self._analyze_btn)
        btn_row.addStretch(1)
        rl.addLayout(btn_row)

        meta_box = QFrame()
        meta_box.setObjectName("SoftInsetCard")
        ml = QVBoxLayout(meta_box)
        ml.setContentsMargins(14, 10, 14, 10)
        self._meta_lbl = QLabel("Select a clip to inspect stream properties and preview playback.")
        self._meta_lbl.setObjectName("MutedText")
        self._meta_lbl.setWordWrap(True)
        ml.addWidget(self._meta_lbl)
        rl.addWidget(meta_box)

        splitter.addWidget(right)
        splitter.setSizes([500, 520])

    def set_assets(self, project_id: str | None, assets: list[dict[str, Any]]) -> None:
        self._project_id = project_id
        self._assets = list(assets)
        self._drop_zone.setEnabled(project_id is not None)
        self._table.setRowCount(len(assets))

        for row, a in enumerate(assets):
            thumb_lbl = QLabel(a["asset_kind"].upper())
            thumb_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb_lbl.setStyleSheet("background-color: #0F172A; color: #CBD5E1; border-radius: 8px; font-size: 10px;")
            if project_id and a["asset_kind"] != "audio":
                def _apply(pix: QPixmap | None, target: QLabel = thumb_lbl) -> None:
                    if pix is not None and shiboken6.isValid(target):
                        target.setPixmap(pix.scaled(96, 54, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                self._thumb_cache.fetch(project_id, a["asset_id"], a["sha256"], _apply)
            self._table.setCellWidget(row, 0, thumb_lbl)

            streams = a.get("streams", [])
            v_s = next((s for s in streams if s.get("codec_type") == "video"), None)
            res_txt = f" · {v_s['width']}×{v_s['height']}" if v_s and v_s.get("width") else ""
            self._table.setItem(row, 1, QTableWidgetItem(f"{a['asset_kind'].capitalize()} ({a['container_format']}){res_txt}"))
            self._table.setItem(row, 2, QTableWidgetItem(format_ms(a["duration_seconds"] * 1000)))
            self._table.setItem(row, 3, QTableWidgetItem(format_bytes(a["size_bytes"])))
            proxy_txt = f"{a['proxy']['width']}×{a['proxy']['height']}" if a.get("proxy") else "Original"
            self._table.setItem(row, 4, QTableWidgetItem(proxy_txt))

        if not assets:
            self._selected_asset_id = None
            self._proxy_btn.setEnabled(False)
            self._analyze_btn.setEnabled(False)
            self._player.clear_media()
            self._meta_lbl.setText("Drop clips above to add media to this project.")
        elif not any(a["asset_id"] == self._selected_asset_id for a in assets):
            self._table.selectRow(0)

    def _on_select(self) -> None:
        rows = self._table.selectionModel().selectedRows()
        if not rows:
            return
        idx = rows[0].row()
        if idx >= len(self._assets):
            return
        a = self._assets[idx]
        self._selected_asset_id = a["asset_id"]
        self._proxy_btn.setEnabled(a["asset_kind"] == "video")
        self._analyze_btn.setEnabled(True)

        streams = a.get("streams", [])
        v_s = next((s for s in streams if s.get("codec_type") == "video"), None)
        a_s = next((s for s in streams if s.get("codec_type") == "audio"), None)
        v_desc = f"{v_s.get('codec_name')} {v_s.get('width')}×{v_s.get('height')}" if v_s else "No video"
        a_desc = f"{a_s.get('codec_name')} {a_s.get('sample_rate')} Hz" if a_s else "No audio"
        proxy = a.get("proxy")
        p_desc = f"540p proxy ready ({proxy['width']}×{proxy['height']})" if proxy else "Using original source"
        self._meta_lbl.setText(f"Video: {v_desc}   ·   Audio: {a_desc}   ·   {p_desc}")
        if a["asset_kind"] in ("video", "audio"):
            self.preview_asset_requested.emit(a["asset_id"])
        else:
            self._player.clear_media("Still image ready for timeline overlay.")

    def load_preview_source(self, info: dict[str, Any]) -> None:
        label = "540p Proxy" if info["source"] == "proxy" else "Original Clip"
        self._player.load_media(info["path"], label=label)

    def _emit_proxy(self) -> None:
        if self._selected_asset_id:
            self.generate_proxy_requested.emit(self._selected_asset_id)

    def _emit_analyze(self) -> None:
        if self._selected_asset_id:
            self.analyze_asset_requested.emit(self._selected_asset_id)
