"""Liquid Sky Footage Analysis: visual shot rhythm, quality cues, and honest model capabilities."""

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..icons import svg_icon
from ..theme import COLORS, apply_glass_shadow, rounded_display_font
from ..widgets.common import MetricTile, StatusBadge, format_us


class TimeCodedShotStrip(QWidget):
    """Luminous sky-and-mint ribbon showing detected shots and audio activity."""

    shot_clicked = Signal(int)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumHeight(78)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._shots: list[dict[str, Any]] = []
        self._audio_regions: list[dict[str, Any]] = []
        self._start_us = 0
        self._end_us = 1
        self._selected_shot = -1

    def set_report(self, report: dict[str, Any] | None) -> None:
        if not report:
            self._shots = []
            self._audio_regions = []
            self._start_us = 0
            self._end_us = 1
            self._selected_shot = -1
        else:
            cov = report.get("coverage", {})
            self._start_us = int(cov.get("start_us", 0))
            self._end_us = max(self._start_us + 1, int(cov.get("end_us", 1)))
            self._shots = (report.get("visual") or {}).get("shots", [])
            self._audio_regions = (report.get("audio") or {}).get("regions", [])
            self._selected_shot = 0 if self._shots else -1
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if not self._shots or self.width() <= 16:
            return
        span = max(1, self._end_us - self._start_us)
        ratio = max(0.0, min(1.0, (event.position().x() - 8.0) / (self.width() - 16.0)))
        pts = self._start_us + int(ratio * span)
        for s in self._shots:
            if s["start_us"] <= pts < s["end_us"]:
                self._selected_shot = s["index"]
                self.update()
                self.shot_clicked.emit(s["index"])
                return

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = max(1, self.width() - 16)
        span = max(1, self._end_us - self._start_us)

        p.setPen(QPen(QColor(186, 210, 236, 120), 1))
        p.setBrush(QColor("#F3F8FE"))
        p.drawRoundedRect(8, 4, w, 70, 12, 12)

        if not self._shots and not self._audio_regions:
            p.setPen(QColor(COLORS["ink_muted"]))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Analyze a clip to visualize detected shots and audio peaks")
            p.end()
            return

        for s in self._shots:
            x0 = 10 + int(((s["start_us"] - self._start_us) / span) * (w - 4))
            x1 = 10 + int(((s["end_us"] - self._start_us) / span) * (w - 4))
            bw = max(6, x1 - x0 - 2)
            dyn = (s.get("motion") or {}).get("classification") == "dynamic"
            color = QColor("#0EA5E9") if dyn else QColor("#6366F1")
            if s["index"] == self._selected_shot:
                color = QColor("#0F172A")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(x0 + 1, 12, bw, 30, 8, 8)
            if bw > 36:
                p.setPen(QColor("#FFFFFF"))
                p.drawText(x0 + 6, 12, bw - 8, 30, Qt.AlignmentFlag.AlignVCenter, f"Shot {s['index']}")

        for reg in self._audio_regions:
            kind = reg.get("kind")
            if kind not in ("activity", "silence", "near_full_scale"):
                continue
            x0 = 10 + int(((reg["start_us"] - self._start_us) / span) * (w - 4))
            x1 = 10 + int(((reg["end_us"] - self._start_us) / span) * (w - 4))
            bw = max(3, x1 - x0)
            col = "#10B981" if kind == "activity" else ("#EF4444" if kind == "near_full_scale" else "#CBD5E1")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(col))
            p.drawRoundedRect(x0, 50, bw, 12, 4, 4)
        p.end()


class FootageAnalysisView(QWidget):
    """Visual shot, motion, quality, and audio analysis workspace."""

    run_analysis_requested = Signal(str, str)
    select_receipt_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._assets: list[dict[str, Any]] = []
        self._receipts: list[dict[str, Any]] = []
        self._current_report: dict[str, Any] | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(36, 14, 36, 26)
        root.setSpacing(16)

        t_col = QVBoxLayout()
        t_col.setSpacing(3)
        title = QLabel("Footage Analysis")
        title.setFont(rounded_display_font(23))
        sub = QLabel("Inspect shot boundaries, camera motion, exposure, sharpness, and audio rhythm.")
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        t_col.addWidget(title)
        t_col.addWidget(sub)
        root.addLayout(t_col)

        bar = QHBoxLayout()
        bar.setSpacing(10)
        self._asset_combo = QComboBox()
        self._asset_combo.setMinimumWidth(260)
        self._sampling_combo = QComboBox()
        self._sampling_combo.addItems(["standard", "detailed"])
        self._run_btn = QPushButton("Analyze Footage")
        self._run_btn.setObjectName("PrimaryPill")
        self._run_btn.setIcon(svg_icon("analysis", "#FFFFFF", 15))
        self._run_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._run_btn.clicked.connect(self._on_run)
        bar.addWidget(QLabel("Clip:"))
        bar.addWidget(self._asset_combo, 1)
        bar.addWidget(QLabel("Detail:"))
        bar.addWidget(self._sampling_combo)
        bar.addWidget(self._run_btn)
        root.addLayout(bar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(12)
        root.addWidget(splitter, 1)

        left = QFrame()
        left.setObjectName("GlassCard")
        apply_glass_shadow(left, blur=20, y_offset=5, alpha=14)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(14, 14, 14, 14)
        ll.setSpacing(8)
        ll.addWidget(QLabel("Analyzed Clips"))
        self._receipts_table = QTableWidget(0, 3)
        self._receipts_table.setHorizontalHeaderLabels(["Clip", "Range", "Status"])
        self._receipts_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._receipts_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._receipts_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._receipts_table.verticalHeader().setVisible(False)
        self._receipts_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._receipts_table.itemSelectionChanged.connect(self._on_receipt_selected)
        ll.addWidget(self._receipts_table)
        splitter.addWidget(left)

        right = QFrame()
        right.setObjectName("GlassCard")
        apply_glass_shadow(right, blur=20, y_offset=5, alpha=14)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(16, 16, 16, 16)
        rl.setSpacing(12)

        m_row = QHBoxLayout()
        m_row.setSpacing(10)
        self._m_shots = MetricTile("Shots", "-")
        self._m_trans = MetricTile("Transitions", "-")
        self._m_audio = MetricTile("Audio Energy", "-")
        self._m_prov = MetricTile("Analysis Time", "-")
        for m in (self._m_shots, self._m_trans, self._m_audio, self._m_prov):
            m_row.addWidget(m, 1)
        rl.addLayout(m_row)

        rl.addWidget(QLabel("Shot Rhythm & Audio Activity"))
        self._strip = TimeCodedShotStrip()
        self._strip.shot_clicked.connect(self._highlight_shot_row)
        rl.addWidget(self._strip)

        tabs = QTabWidget()
        self._shots_table = QTableWidget(0, 6)
        self._shots_table.setHorizontalHeaderLabels(["Shot", "Time Range", "Duration", "Motion", "Clarity", "Audio"])
        self._shots_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._shots_table.verticalHeader().setVisible(False)
        self._shots_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        tabs.addTab(self._shots_table, "Shots && Motion")

        self._findings_table = QTableWidget(0, 4)
        self._findings_table.setHorizontalHeaderLabels(["Observation", "Time Range", "Confidence", "Basis"])
        self._findings_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self._findings_table.verticalHeader().setVisible(False)
        self._findings_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        tabs.addTab(self._findings_table, "Quality Insights")

        limits_wrap = QWidget()
        lw = QVBoxLayout(limits_wrap)
        lw.setContentsMargins(14, 14, 14, 14)
        lw.setSpacing(8)
        lw.addWidget(StatusBadge("Semantic Person / Face / Speech Models: In Development", "planned"), alignment=Qt.AlignmentFlag.AlignLeft)
        self._limits_lbl = QLabel("Run or select an analysis to inspect coverage and model capability notes.")
        self._limits_lbl.setObjectName("MutedText")
        self._limits_lbl.setWordWrap(True)
        self._limits_lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        lw.addWidget(self._limits_lbl)
        tabs.addTab(limits_wrap, "AI Capabilities && Scope")

        rl.addWidget(tabs, 1)
        splitter.addWidget(right)
        splitter.setSizes([300, 720])

    def set_assets_and_receipts(self, assets: list[dict[str, Any]], receipts: list[dict[str, Any]]) -> None:
        self._assets = list(assets)
        self._receipts = list(receipts)

        cur = self._asset_combo.currentData()
        self._asset_combo.clear()
        for a in assets:
            self._asset_combo.addItem(f"{a['asset_kind'].capitalize()} ({a['container_format']}) · {a['duration_seconds']:.1f}s", a["asset_id"])
        if cur:
            idx = self._asset_combo.findData(cur)
            if idx >= 0:
                self._asset_combo.setCurrentIndex(idx)
        self._run_btn.setEnabled(bool(assets))

        self._receipts_table.setRowCount(len(receipts))
        for r_idx, r in enumerate(receipts):
            self._receipts_table.setItem(r_idx, 0, QTableWidgetItem(f"{r.get('asset_kind', 'clip').capitalize()} ({r.get('duration_seconds', 0):.1f}s)"))
            win = f"{format_us(r['start_us'])}–{format_us(r['end_us'])}"
            self._receipts_table.setItem(r_idx, 1, QTableWidgetItem(win))
            self._receipts_table.setItem(r_idx, 2, QTableWidgetItem("Cached" if r.get("reusable") else "Recorded"))

        if receipts and self._current_report is None:
            self._receipts_table.selectRow(0)

    def load_report(self, report: dict[str, Any]) -> None:
        self._current_report = report
        self._strip.set_report(report)

        vis = report.get("visual") or {}
        aud = report.get("audio") or {}
        prov = report.get("provenance") or {}
        shots = vis.get("shots", [])
        transitions = vis.get("transitions", [])
        findings = vis.get("findings", [])

        self._m_shots.set_value(str(len(shots)), f"{len(vis.get('scenes', []))} scene groups")
        self._m_trans.set_value(str(len(transitions)), f"{vis.get('source_width', 0)}×{vis.get('source_height', 0)}")
        if aud.get("stream_present") and aud.get("rms_dbfs") is not None:
            bpm = f" · {aud['estimated_bpm']:.0f} BPM" if aud.get("estimated_bpm") else ""
            self._m_audio.set_value(f"{aud['rms_dbfs']:.1f} dBFS", f"Peak {aud.get('peak_dbfs', 0):.1f}{bpm}")
        else:
            self._m_audio.set_value("Silent", "No audio stream")
        self._m_prov.set_value(f"{prov.get('elapsed_seconds', 0):.2f} s", "Local analysis")

        align_map = {a["shot"]: a for a in aud.get("shot_alignment", [])}
        self._shots_table.setRowCount(len(shots))
        for i, s in enumerate(shots):
            q = s["quality"]
            m = s["motion"]
            al = align_map.get(s["index"])
            self._shots_table.setItem(i, 0, QTableWidgetItem(f"Shot {s['index']}"))
            self._shots_table.setItem(i, 1, QTableWidgetItem(f"{format_us(s['start_us'])} → {format_us(s['end_us'])}"))
            self._shots_table.setItem(i, 2, QTableWidgetItem(f"{s['duration_us'] / 1000:.0f} ms"))
            self._shots_table.setItem(i, 3, QTableWidgetItem(f"{m['classification'].capitalize()} ({m['classification_confidence']:.2f})"))
            self._shots_table.setItem(i, 4, QTableWidgetItem(f"Sharpness {q['sharpness_laplacian']:.1f}"))
            self._shots_table.setItem(i, 5, QTableWidgetItem(f"{al['active_fraction']*100:.0f}% active" if al else "-"))

        self._findings_table.setRowCount(len(findings))
        for i, f in enumerate(findings):
            self._findings_table.setItem(i, 0, QTableWidgetItem(f["kind"].replace("_", " ").capitalize()))
            self._findings_table.setItem(i, 1, QTableWidgetItem(f"{format_us(f['start_us'])} → {format_us(f['end_us'])}"))
            self._findings_table.setItem(i, 2, QTableWidgetItem(f"{f['confidence']:.2f}"))
            self._findings_table.setItem(i, 3, QTableWidgetItem(f["basis"]))

        limits = ", ".join(report.get("limitations", [])) or "None"
        self._limits_lbl.setText(
            f"Current Analysis Engine: {report.get('engine_version')}\n"
            f"Semantic Observations Detected: {len(report.get('semantics', []))}\n"
            f"Active Scope Notes: {limits}\n\n"
            "Shot cuts, motion, exposure, sharpness, duplicate frames, and audio rhythm are measured locally. "
            "Automatic semantic niche, person, face, object, and speech classification models remain in development."
        )

    def _highlight_shot_row(self, idx: int) -> None:
        if 0 <= idx < self._shots_table.rowCount():
            self._shots_table.selectRow(idx)

    def _on_run(self) -> None:
        aid = self._asset_combo.currentData()
        if aid:
            self.run_analysis_requested.emit(aid, self._sampling_combo.currentText())

    def _on_receipt_selected(self) -> None:
        rows = self._receipts_table.selectionModel().selectedRows()
        if not rows:
            return
        idx = rows[0].row()
        if idx < len(self._receipts):
            self.select_receipt_requested.emit(self._receipts[idx]["analysis_id"])
