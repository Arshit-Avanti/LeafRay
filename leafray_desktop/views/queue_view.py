"""Liquid Sky Render Queue view with live progress and instant cancellation."""

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..icons import svg_icon
from ..theme import COLORS, apply_glass_shadow
from ..widgets.common import StatusBadge


class RenderQueueView(QWidget):
    """Queue monitor for active and completed renders & analyses."""

    refresh_requested = Signal()
    cancel_job_requested = Signal(str, str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._jobs: list[dict[str, Any]] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        hdr = QHBoxLayout()
        hdr.addStretch(1)
        self._refresh_btn = QPushButton("Refresh")
        self._refresh_btn.setIcon(svg_icon("refresh", COLORS["ink_primary"], 14))
        self._refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_btn.clicked.connect(self.refresh_requested.emit)
        hdr.addWidget(self._refresh_btn)
        root.addLayout(hdr)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setHandleWidth(12)
        root.addWidget(splitter, 1)

        top = QFrame()
        top.setObjectName("GlassCard")
        apply_glass_shadow(top, blur=20, y_offset=5, alpha=14)
        tl = QVBoxLayout(top)
        tl.setContentsMargins(14, 14, 14, 14)

        self._table = QTableWidget(0, 6)
        self._table.setHorizontalHeaderLabels(["Task", "Project", "Status", "Progress", "Attempts", "Action"])
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.itemSelectionChanged.connect(self._on_select)
        tl.addWidget(self._table)
        splitter.addWidget(top)

        bottom = QFrame()
        bottom.setObjectName("GlassCard")
        apply_glass_shadow(bottom, blur=20, y_offset=5, alpha=14)
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(18, 14, 18, 14)
        bl.setSpacing(6)
        bl.addWidget(QLabel("Task Details"))
        self._detail_lbl = QLabel("Select any task above to inspect progress stages or error details.")
        self._detail_lbl.setObjectName("MutedText")
        self._detail_lbl.setWordWrap(True)
        self._detail_lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        bl.addWidget(self._detail_lbl, 1)
        splitter.addWidget(bottom)
        splitter.setSizes([400, 180])

    def set_jobs(self, jobs: list[dict[str, Any]]) -> None:
        self._jobs = list(jobs)
        self._table.setRowCount(len(jobs))
        cancellable = {"queued", "running", "blocked", "interrupted"}
        for i, j in enumerate(jobs):
            label = j["task_type"].replace("_", " ").title()
            self._table.setItem(i, 0, QTableWidgetItem(label))
            self._table.setItem(i, 1, QTableWidgetItem(j["project_id"]))
            self._table.setCellWidget(i, 2, StatusBadge(j["status"], j["status"]))

            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(int(round(float(j.get("progress", 0.0)) * 100)))
            self._table.setCellWidget(i, 3, bar)

            self._table.setItem(i, 4, QTableWidgetItem(f"{j['attempt_count']}/{j['max_attempts']}"))
            if j["status"] in cancellable:
                btn = QPushButton("Cancel")
                btn.setObjectName("DangerPill")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                pid, jid = j["project_id"], j["job_id"]
                btn.clicked.connect(lambda _=False, p=pid, k=jid: self.cancel_job_requested.emit(p, k))
                self._table.setCellWidget(i, 5, btn)
            else:
                self._table.setItem(i, 5, QTableWidgetItem("-"))

    def _on_select(self) -> None:
        rows = self._table.selectionModel().selectedRows()
        if not rows:
            return
        idx = rows[0].row()
        if idx >= len(self._jobs):
            return
        j = self._jobs[idx]
        events = j.get("events", [])[-5:]
        ev_lines = "\n".join(f"• {e.get('message')} ({e.get('status')})" for e in events)
        err = f"\nIssue: {j['error_message']}" if j.get("error_message") else ""
        self._detail_lbl.setText(
            f"{j['task_type'].replace('_', ' ').title()}  ·  {j['status'].capitalize()} ({j['progress']*100:.0f}%){err}\n"
            f"{ev_lines or 'Waiting for worker updates.'}"
        )
