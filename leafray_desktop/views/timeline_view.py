"""Liquid Sky Timeline Preparation, Preview & Export studio."""

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from leafray_worker.timeline import TRANSITION_KINDS

from ..icons import svg_icon
from ..theme import COLORS, apply_glass_shadow, rounded_display_font, ui_font
from ..widgets.common import StatusBadge, format_ms
from ..widgets.video_player import VideoPreviewPlayer


class CreateTimelineDialog(QDialog):
    def __init__(self, default_aspect: str = "16:9", parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("New Sequence")
        self.setMinimumWidth(380)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(12)

        form = QFormLayout()
        self.name_edit = QLineEdit("Main Sequence")
        self.aspect_combo = QComboBox()
        self.aspect_combo.addItems(["9:16", "16:9", "1:1"])
        self.aspect_combo.setCurrentText(default_aspect if default_aspect in ("9:16", "16:9", "1:1") else "16:9")
        self.fps_combo = QComboBox()
        self.fps_combo.addItems(["30", "24", "60"])
        form.addRow("Sequence Name", self.name_edit)
        form.addRow("Format", self.aspect_combo)
        form.addRow("Frame Rate", self.fps_combo)
        lay.addLayout(form)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok)
        btns.button(QDialogButtonBox.StandardButton.Ok).setObjectName("PrimaryPill")
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

    def values(self) -> dict[str, Any]:
        return {
            "name": self.name_edit.text().strip() or "Main Sequence",
            "aspect_ratio": self.aspect_combo.currentText(),
            "fps": int(self.fps_combo.currentText()),
        }


class TimelineTrackStrip(QWidget):
    """Airy Liquid Sky sequence ribbon showing ordered clips cleanly."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumHeight(86)
        self._spec: dict[str, Any] | None = None
        self._duration_ms = 1

    def set_timeline(self, tl: dict[str, Any] | None) -> None:
        if not tl:
            self._spec = None
            self._duration_ms = 1
        else:
            self._spec = tl.get("spec")
            self._duration_ms = max(1, int(tl.get("total_duration_ms", 1)))
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = max(1, self.width() - 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#F2F7FD"))
        p.drawRoundedRect(8, 4, w, 78, 12, 12)

        if not self._spec:
            p.setPen(QColor(COLORS["ink_muted"]))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Create or select a sequence to arrange clips and render")
            p.end()
            return

        v_tracks = self._spec.get("video_tracks", [])
        a_tracks = self._spec.get("audio_tracks", [])

        p.setPen(QColor(COLORS["ink_muted"]))
        p.setFont(ui_font(8.5, weight=ui_font().Weight.DemiBold))
        p.drawText(16, 12, 32, 28, Qt.AlignmentFlag.AlignVCenter, "Video")
        p.drawText(16, 46, 32, 24, Qt.AlignmentFlag.AlignVCenter, "Audio")

        lane_x = 56
        lane_w = max(1, w - 58)

        for vt in v_tracks[:1]:
            for idx, c in enumerate(vt.get("clips", [])):
                start_ms = c.get("start_ms", 0)
                dur_ms = max(1, c.get("out_ms", 1) - c.get("in_ms", 0))
                x = lane_x + int((start_ms / self._duration_ms) * lane_w)
                cw = max(10, int((dur_ms / self._duration_ms) * lane_w) - 3)
                col = QColor("#0284C7") if idx % 2 == 0 else QColor("#38BDF8")
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
                p.drawRoundedRect(x, 12, cw, 28, 8, 8)
                if cw > 48:
                    p.setPen(QColor("#FFFFFF"))
                    p.drawText(x + 8, 12, cw - 12, 28, Qt.AlignmentFlag.AlignVCenter, f"Clip {idx + 1}")

        for at in a_tracks[:1]:
            for idx, c in enumerate(at.get("clips", [])):
                start_ms = c.get("start_ms", 0)
                dur_ms = max(1, c.get("out_ms", 1) - c.get("in_ms", 0))
                x = lane_x + int((start_ms / self._duration_ms) * lane_w)
                cw = max(10, int((dur_ms / self._duration_ms) * lane_w) - 3)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#10B981"))
                p.drawRoundedRect(x, 48, cw, 22, 6, 6)
        p.end()


class TimelineStudioView(QWidget):
    """Sequence preparation, versioned revisions, preview playback, and final export."""

    create_timeline_requested = Signal(dict)
    select_timeline_requested = Signal(str, object)
    add_clip_requested = Signal(dict)
    trim_clip_requested = Signal(dict)
    split_clip_requested = Signal(dict)
    reorder_clips_requested = Signal(dict)
    set_transition_requested = Signal(dict)
    render_timeline_requested = Signal(str, str, object)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._project_id: str | None = None
        self._timelines: list[dict[str, Any]] = []
        self._current_tl: dict[str, Any] | None = None
        self._revisions: list[dict[str, Any]] = []
        self._assets: list[dict[str, Any]] = []
        self._default_aspect = "16:9"

        root = QVBoxLayout(self)
        root.setContentsMargins(36, 14, 36, 24)
        root.setSpacing(16)

        t_col = QVBoxLayout()
        t_col.setSpacing(2)
        title = QLabel("Timeline Preparation & Export")
        title.setFont(rounded_display_font(23))
        sub = QLabel("Arrange clips, adjust trims and transitions, preview locally, and render your finished video.")
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        t_col.addWidget(title)
        t_col.addWidget(sub)
        root.addLayout(t_col)

        hdr = QHBoxLayout()
        hdr.setSpacing(10)
        self._tl_combo = QComboBox()
        self._tl_combo.setMinimumWidth(220)
        self._tl_combo.currentIndexChanged.connect(self._on_tl_combo_changed)
        self._rev_combo = QComboBox()
        self._rev_combo.setMinimumWidth(160)
        self._rev_combo.currentIndexChanged.connect(self._on_rev_combo_changed)

        self._new_tl_btn = QPushButton("+ New Sequence")
        self._new_tl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._new_tl_btn.clicked.connect(self._open_new_dialog)
        self._preview_btn = QPushButton("Render Preview (540p)")
        self._preview_btn.setIcon(svg_icon("play", COLORS["sky_accent"], 14))
        self._preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._preview_btn.clicked.connect(lambda: self._emit_render("preview"))
        self._final_btn = QPushButton("Export Master (1080p)")
        self._final_btn.setObjectName("PrimaryPill")
        self._final_btn.setIcon(svg_icon("outputs", "#FFFFFF", 14))
        self._final_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._final_btn.clicked.connect(lambda: self._emit_render("final"))

        hdr.addWidget(self._tl_combo, 1)
        hdr.addWidget(self._rev_combo)
        hdr.addWidget(self._new_tl_btn)
        hdr.addStretch(1)
        hdr.addWidget(self._preview_btn)
        hdr.addWidget(self._final_btn)
        root.addLayout(hdr)

        strip_card = QFrame()
        strip_card.setObjectName("GlassCard")
        apply_glass_shadow(strip_card, blur=20, y_offset=5, alpha=14)
        sl = QVBoxLayout(strip_card)
        sl.setContentsMargins(16, 12, 16, 12)
        sl.setSpacing(8)
        meta_row = QHBoxLayout()
        self._tl_meta_lbl = QLabel("No sequence selected")
        self._tl_meta_lbl.setObjectName("MutedText")
        meta_row.addWidget(self._tl_meta_lbl, 1)
        meta_row.addWidget(StatusBadge("Keyframes, Motion Graphics & Captions: Planned", "planned"))
        sl.addLayout(meta_row)
        self._strip = TimelineTrackStrip()
        sl.addWidget(self._strip)
        root.addWidget(strip_card)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(12)
        root.addWidget(splitter, 1)

        left = QFrame()
        left.setObjectName("GlassCard")
        apply_glass_shadow(left, blur=20, y_offset=5, alpha=14)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(16, 16, 16, 16)
        ll.setSpacing(10)

        add_row = QHBoxLayout()
        self._add_asset_combo = QComboBox()
        self._add_asset_combo.setMinimumWidth(180)
        self._add_btn = QPushButton("Add to Sequence")
        self._add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._add_btn.clicked.connect(self._emit_add_clip)
        add_row.addWidget(self._add_asset_combo, 1)
        add_row.addWidget(self._add_btn)
        ll.addLayout(add_row)

        self._clips_table = QTableWidget(0, 5)
        self._clips_table.setHorizontalHeaderLabels(["Clip", "Track", "Start", "Range", "Transition"])
        self._clips_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._clips_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._clips_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._clips_table.verticalHeader().setVisible(False)
        self._clips_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._clips_table.itemSelectionChanged.connect(self._on_clip_selected)
        ll.addWidget(self._clips_table, 1)

        ops = QFrame()
        ops.setObjectName("SoftInsetCard")
        ol = QVBoxLayout(ops)
        ol.setContentsMargins(12, 12, 12, 12)
        ol.setSpacing(8)
        ol.addWidget(QLabel("Clip Adjustments"))

        r1 = QHBoxLayout()
        self._in_spin = QSpinBox()
        self._in_spin.setRange(0, 1_800_000)
        self._in_spin.setSuffix(" ms")
        self._out_spin = QSpinBox()
        self._out_spin.setRange(10, 1_800_000)
        self._out_spin.setSuffix(" ms")
        self._trim_btn = QPushButton("Trim")
        self._trim_btn.clicked.connect(self._emit_trim)
        r1.addWidget(QLabel("In:"))
        r1.addWidget(self._in_spin)
        r1.addWidget(QLabel("Out:"))
        r1.addWidget(self._out_spin)
        r1.addWidget(self._trim_btn)
        ol.addLayout(r1)

        r2 = QHBoxLayout()
        self._split_spin = QSpinBox()
        self._split_spin.setRange(50, 1_800_000)
        self._split_spin.setValue(500)
        self._split_spin.setSuffix(" ms")
        self._split_btn = QPushButton("Split")
        self._split_btn.clicked.connect(self._emit_split)
        self._up_btn = QPushButton("Earlier")
        self._up_btn.clicked.connect(lambda: self._emit_reorder(-1))
        self._down_btn = QPushButton("Later")
        self._down_btn.clicked.connect(lambda: self._emit_reorder(1))
        r2.addWidget(QLabel("Split:"))
        r2.addWidget(self._split_spin)
        r2.addWidget(self._split_btn)
        r2.addStretch(1)
        r2.addWidget(self._up_btn)
        r2.addWidget(self._down_btn)
        ol.addLayout(r2)

        r3 = QHBoxLayout()
        self._trans_combo = QComboBox()
        self._trans_combo.addItems(list(TRANSITION_KINDS))
        self._trans_ms_spin = QSpinBox()
        self._trans_ms_spin.setRange(0, 5000)
        self._trans_ms_spin.setValue(400)
        self._trans_ms_spin.setSuffix(" ms")
        self._trans_btn = QPushButton("Set Transition")
        self._trans_btn.clicked.connect(self._emit_transition)
        r3.addWidget(QLabel("Transition:"))
        r3.addWidget(self._trans_combo, 1)
        r3.addWidget(self._trans_ms_spin)
        r3.addWidget(self._trans_btn)
        ol.addLayout(r3)
        ll.addWidget(ops)

        splitter.addWidget(left)

        right = QFrame()
        right.setObjectName("GlassCard")
        apply_glass_shadow(right, blur=20, y_offset=5, alpha=14)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(16, 16, 16, 16)
        rl.setSpacing(10)
        rl.addWidget(QLabel("Sequence Preview"))
        self._player = VideoPreviewPlayer()
        rl.addWidget(self._player, 1)
        splitter.addWidget(right)
        splitter.setSizes([560, 460])

    def set_state(
        self,
        project_id: str | None,
        assets: list[dict[str, Any]],
        timelines: list[dict[str, Any]],
        current_tl: dict[str, Any] | None,
        revisions: list[dict[str, Any]],
        default_aspect: str = "16:9",
    ) -> None:
        self._project_id = project_id
        self._assets = list(assets)
        self._timelines = list(timelines)
        self._current_tl = current_tl
        self._revisions = list(revisions)
        self._default_aspect = default_aspect

        self._new_tl_btn.setEnabled(project_id is not None)
        self._add_asset_combo.clear()
        for a in assets:
            self._add_asset_combo.addItem(f"{a['asset_kind'].capitalize()} ({a['container_format']}) · {a['duration_seconds']:.1f}s", a["asset_id"])
        self._add_btn.setEnabled(bool(assets) and current_tl is not None and not self._is_v2())

        self._tl_combo.blockSignals(True)
        self._tl_combo.clear()
        for t in timelines:
            self._tl_combo.addItem(t["name"], t["timeline_id"])
        if current_tl:
            idx = self._tl_combo.findData(current_tl["timeline_id"])
            if idx >= 0:
                self._tl_combo.setCurrentIndex(idx)
        self._tl_combo.blockSignals(False)

        self._rev_combo.blockSignals(True)
        self._rev_combo.clear()
        for r in revisions:
            self._rev_combo.addItem(f"Version {r['revision']} · {r['summary'][:20]}", r["revision"])
        if current_tl:
            idx = self._rev_combo.findData(current_tl["revision"])
            if idx >= 0:
                self._rev_combo.setCurrentIndex(idx)
        self._rev_combo.blockSignals(False)

        self._strip.set_timeline(current_tl)
        has_tl = current_tl is not None
        self._preview_btn.setEnabled(has_tl)
        self._final_btn.setEnabled(has_tl)

        if not current_tl:
            self._tl_meta_lbl.setText("Create a sequence or open Vertical/Landscape Studio to prepare clips.")
            self._clips_table.setRowCount(0)
            self._set_clip_ops_enabled(False)
            return

        out = current_tl["spec"].get("output", {})
        fps_s = f"{out['frame_rate']['numerator']}/{out['frame_rate']['denominator']}" if "frame_rate" in out else str(out.get("fps", 30))
        self._tl_meta_lbl.setText(
            f"{current_tl['name']}  ·  Version {current_tl['revision']}  ·  "
            f"{out.get('width', 1920)}×{out.get('height', 1080)} @ {fps_s} fps  ·  "
            f"Duration {format_ms(current_tl.get('total_duration_ms', 0))}"
        )

        rows = []
        for vt in current_tl["spec"].get("video_tracks", []):
            for c in vt.get("clips", []):
                rows.append((vt["track_id"], False, c))
        for at in current_tl["spec"].get("audio_tracks", []):
            for c in at.get("clips", []):
                rows.append((at["track_id"], True, c))

        self._clip_rows = rows
        self._clips_table.setRowCount(len(rows))
        for i, (tid, is_aud, c) in enumerate(rows):
            self._clips_table.setItem(i, 0, QTableWidgetItem(f"Clip {i + 1}"))
            self._clips_table.setItem(i, 1, QTableWidgetItem("Audio" if is_aud else "Video"))
            if "start_frame" in c:
                self._clips_table.setItem(i, 2, QTableWidgetItem(f"f{c['start_frame']}"))
                self._clips_table.setItem(i, 3, QTableWidgetItem(f"{c['frame_count']} frames"))
                self._clips_table.setItem(i, 4, QTableWidgetItem("v2"))
            elif "start_sample" in c:
                self._clips_table.setItem(i, 2, QTableWidgetItem(f"s{c['start_sample']}"))
                self._clips_table.setItem(i, 3, QTableWidgetItem(f"{c['sample_count']} samples"))
                self._clips_table.setItem(i, 4, QTableWidgetItem("v2"))
            else:
                self._clips_table.setItem(i, 2, QTableWidgetItem(format_ms(c["start_ms"])))
                self._clips_table.setItem(i, 3, QTableWidgetItem(f"{c['in_ms']}–{c['out_ms']} ms"))
                tr = c.get("transition_in", {}).get("kind", "hard_cut") if not is_aud else "-"
                self._clips_table.setItem(i, 4, QTableWidgetItem(tr.replace("_", " ")))

        self._set_clip_ops_enabled(False)
        if rows:
            self._clips_table.selectRow(0)

    def _is_v2(self) -> bool:
        return bool(self._current_tl and self._current_tl["spec"].get("schema_version") == "2.0")

    def _set_clip_ops_enabled(self, enabled: bool) -> None:
        for w in (self._in_spin, self._out_spin, self._trim_btn, self._split_spin, self._split_btn,
                  self._trans_combo, self._trans_ms_spin, self._trans_btn, self._up_btn, self._down_btn):
            w.setEnabled(enabled and not self._is_v2())

    def _selected_clip(self) -> tuple[str, bool, dict[str, Any]] | None:
        sel = self._clips_table.selectionModel().selectedRows()
        if not sel:
            return None
        idx = sel[0].row()
        if idx < len(getattr(self, "_clip_rows", [])):
            return self._clip_rows[idx]
        return None

    def _on_clip_selected(self) -> None:
        item = self._selected_clip()
        if not item or self._is_v2():
            self._set_clip_ops_enabled(False)
            return
        _tid, is_aud, c = item
        self._set_clip_ops_enabled(True)
        self._in_spin.setValue(int(c.get("in_ms", 0)))
        self._out_spin.setValue(int(c.get("out_ms", 1000)))
        dur = max(100, int(c.get("out_ms", 1000)) - int(c.get("in_ms", 0)))
        self._split_spin.setValue(max(50, dur // 2))
        if is_aud:
            self._split_btn.setEnabled(False)
            self._trans_btn.setEnabled(False)
            self._up_btn.setEnabled(False)
            self._down_btn.setEnabled(False)
        else:
            tr = c.get("transition_in", {})
            self._trans_combo.setCurrentText(tr.get("kind", "hard_cut"))
            self._trans_ms_spin.setValue(int(tr.get("duration_ms", 0) or 400))

    def load_render_preview(self, path: str, label: str) -> None:
        self._player.load_media(path, label=label)

    def _open_new_dialog(self) -> None:
        dlg = CreateTimelineDialog(self._default_aspect, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.create_timeline_requested.emit(dlg.values())

    def _on_tl_combo_changed(self, _idx: int) -> None:
        tid = self._tl_combo.currentData()
        if tid:
            self.select_timeline_requested.emit(tid, None)

    def _on_rev_combo_changed(self, _idx: int) -> None:
        if not self._current_tl:
            return
        rev = self._rev_combo.currentData()
        if rev is not None:
            self.select_timeline_requested.emit(self._current_tl["timeline_id"], int(rev))

    def _emit_add_clip(self) -> None:
        if not self._current_tl:
            return
        aid = self._add_asset_combo.currentData()
        if not aid:
            return
        asset = next((a for a in self._assets if a["asset_id"] == aid), None)
        is_aud = bool(asset and asset["asset_kind"] == "audio")
        self.add_clip_requested.emit({
            "project_id": self._project_id,
            "timeline_id": self._current_tl["timeline_id"],
            "expected_revision": self._current_tl["revision"],
            "asset_id": aid,
            "audio_track": is_aud,
        })

    def _emit_trim(self) -> None:
        item = self._selected_clip()
        if not item or not self._current_tl:
            return
        _, _, c = item
        self.trim_clip_requested.emit({
            "project_id": self._project_id,
            "timeline_id": self._current_tl["timeline_id"],
            "expected_revision": self._current_tl["revision"],
            "clip_id": c["clip_id"],
            "in_ms": int(self._in_spin.value()),
            "out_ms": int(self._out_spin.value()),
        })

    def _emit_split(self) -> None:
        item = self._selected_clip()
        if not item or not self._current_tl:
            return
        _, is_aud, c = item
        if is_aud:
            return
        self.split_clip_requested.emit({
            "project_id": self._project_id,
            "timeline_id": self._current_tl["timeline_id"],
            "expected_revision": self._current_tl["revision"],
            "clip_id": c["clip_id"],
            "split_offset_ms": int(self._split_spin.value()),
        })

    def _emit_transition(self) -> None:
        item = self._selected_clip()
        if not item or not self._current_tl:
            return
        _, is_aud, c = item
        if is_aud:
            return
        kind = self._trans_combo.currentText()
        dur = 0 if kind == "hard_cut" else max(50, int(self._trans_ms_spin.value()))
        self.set_transition_requested.emit({
            "project_id": self._project_id,
            "timeline_id": self._current_tl["timeline_id"],
            "expected_revision": self._current_tl["revision"],
            "clip_id": c["clip_id"],
            "kind": kind,
            "duration_ms": dur,
        })

    def _emit_reorder(self, delta: int) -> None:
        item = self._selected_clip()
        if not item or not self._current_tl:
            return
        tid, is_aud, c = item
        if is_aud:
            return
        vt = next((v for v in self._current_tl["spec"].get("video_tracks", []) if v["track_id"] == tid), None)
        if not vt:
            return
        ids = [cl["clip_id"] for cl in vt.get("clips", [])]
        idx = ids.index(c["clip_id"])
        new_idx = idx + delta
        if not 0 <= new_idx < len(ids):
            return
        ids[idx], ids[new_idx] = ids[new_idx], ids[idx]
        self.reorder_clips_requested.emit({
            "project_id": self._project_id,
            "timeline_id": self._current_tl["timeline_id"],
            "expected_revision": self._current_tl["revision"],
            "track_index": int(vt.get("layer", 0)),
            "clip_ids": ids,
        })

    def _emit_render(self, mode: str) -> None:
        if not self._current_tl:
            return
        self.render_timeline_requested.emit(
            self._current_tl["timeline_id"],
            mode,
            self._current_tl["revision"],
        )
