"""Liquid Sky Output History: preview completed exports and save verified video copies."""

from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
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
from ..theme import apply_glass_shadow
from ..widgets.common import format_bytes, format_ms
from ..widgets.video_player import VideoPreviewPlayer
from leafray_stack.runtime_paths import outputs_dir


class OutputsHistoryView(QWidget):
    """Completed video exports with playback and safe Save Copy As."""

    preview_artifact_requested = Signal(str, str)
    export_artifact_requested = Signal(str, str, str)
    export_nle_requested = Signal(str, str, str, str)  # project_id, artifact_id, dest_path, fmt

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._artifacts: list[dict[str, Any]] = []
        self._selected: dict[str, Any] | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(12)
        root.addWidget(splitter, 1)

        left = QFrame()
        left.setObjectName("GlassCard")
        apply_glass_shadow(left, blur=20, y_offset=5, alpha=14)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(14, 14, 14, 14)

        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(["Export", "Resolution", "Encoder", "Size", "Created"])
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.itemSelectionChanged.connect(self._on_select)
        ll.addWidget(self._table)
        splitter.addWidget(left)

        right = QFrame()
        right.setObjectName("GlassCard")
        apply_glass_shadow(right, blur=20, y_offset=5, alpha=14)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(16, 16, 16, 16)
        rl.setSpacing(12)

        self._player = VideoPreviewPlayer()
        rl.addWidget(self._player, 1)

        act_row = QHBoxLayout()
        self._export_btn = QPushButton("Save Video Copy...")
        self._export_btn.setObjectName("PrimaryPill")
        self._export_btn.setIcon(svg_icon("outputs", "#FFFFFF", 15))
        self._export_btn.setEnabled(False)
        self._export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_btn.clicked.connect(self._on_export)
        self._export_nle_btn = QPushButton("Export Pro NLE (XML/EDL)...")
        self._export_nle_btn.setEnabled(False)
        self._export_nle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_nle_btn.clicked.connect(self._on_export_nle)
        act_row.addStretch(1)
        act_row.addWidget(self._export_nle_btn)
        act_row.addWidget(self._export_btn)
        rl.addLayout(act_row)

        meta_box = QFrame()
        meta_box.setObjectName("SoftInsetCard")
        ml = QVBoxLayout(meta_box)
        ml.setContentsMargins(14, 10, 14, 10)
        self._meta_lbl = QLabel("Select an export to watch playback and save a copy.")
        self._meta_lbl.setObjectName("MutedText")
        self._meta_lbl.setWordWrap(True)
        ml.addWidget(self._meta_lbl)
        rl.addWidget(meta_box)

        splitter.addWidget(right)
        splitter.setSizes([500, 500])

    def set_artifacts(self, artifacts: list[dict[str, Any]]) -> None:
        self._artifacts = list(artifacts)
        self._table.setRowCount(len(artifacts))
        for i, a in enumerate(artifacts):
            kind = "Preview Render" if a["kind"] == "timeline_preview" else "Final Master"
            self._table.setItem(i, 0, QTableWidgetItem(kind))
            res = f"{a['width']}×{a['height']}" if a.get("width") else "-"
            self._table.setItem(i, 1, QTableWidgetItem(res))
            enc = "Intel QSV" if a.get("encoder") == "h264_qsv" else (a.get("encoder") or "-")
            self._table.setItem(i, 2, QTableWidgetItem(enc))
            self._table.setItem(i, 3, QTableWidgetItem(format_bytes(a["size_bytes"])))
            self._table.setItem(i, 4, QTableWidgetItem(a["created_at"][:19].replace("T", " ")))

        if not artifacts:
            self._selected = None
            self._export_btn.setEnabled(False)
            self._export_nle_btn.setEnabled(False)
            self._player.clear_media("No completed exports yet.")
        elif self._selected is None or not any(
            a["artifact_id"] == self._selected["artifact_id"] for a in artifacts
        ):
            self._table.selectRow(0)

    def _on_select(self) -> None:
        rows = self._table.selectionModel().selectedRows()
        if not rows:
            return
        idx = rows[0].row()
        if idx >= len(self._artifacts):
            return
        a = self._artifacts[idx]
        self._selected = a
        self._export_btn.setEnabled(True)
        self._export_nle_btn.setEnabled(True)
        dur = format_ms(a.get("total_duration_ms")) if a.get("total_duration_ms") else "-"
        enc = "Intel Quick Sync (H.264)" if a.get("encoder") == "h264_qsv" else "CPU Fallback (H.264)"
        self._meta_lbl.setText(
            f"Version {a.get('timeline_revision') or '-'}  ·  Duration {dur}  ·  {enc}  ·  Verified checksum {a['sha256'][:12]}..."
        )
        self.preview_artifact_requested.emit(a["project_id"], a["artifact_id"])

    def load_artifact_preview(self, path: str, label: str) -> None:
        self._player.load_media(path, label=label)

    def _on_export(self) -> None:
        if not self._selected:
            return
        default_name = str(outputs_dir() / f"leafray-{self._selected['artifact_id']}.mp4")
        dest, _ = QFileDialog.getSaveFileName(self, "Save Video Copy", default_name, "MP4 Video (*.mp4)")
        if dest:
            self.export_artifact_requested.emit(
                self._selected["project_id"],
                self._selected["artifact_id"],
                str(Path(dest)),
            )

    def _on_export_nle(self) -> None:
        if not self._selected:
            return
        aid = self._selected["artifact_id"]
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
            self.export_nle_requested.emit(
                self._selected["project_id"],
                aid,
                str(Path(dest)),
                fmt,
            )
