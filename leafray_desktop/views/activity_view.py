"""Unified Render Queue & Output History workspace."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from ..theme import rounded_display_font
from ..widgets.common import SegmentedControl
from .outputs_view import OutputsHistoryView
from .queue_view import RenderQueueView


class ActivityView(QWidget):
    """Combines Render Queue and Output History under one clean segmented studio surface."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(36, 14, 36, 24)
        root.setSpacing(18)

        hdr = QHBoxLayout()
        t_col = QVBoxLayout()
        t_col.setSpacing(2)
        title = QLabel("Render Queue & Exports")
        title.setFont(rounded_display_font(23))
        sub = QLabel("Monitor active renders and analyses, or preview and save completed videos.")
        sub.setObjectName("MutedText")
        t_col.addWidget(title)
        t_col.addWidget(sub)
        hdr.addLayout(t_col, 1)

        self._seg = SegmentedControl([
            ("queue", "Render Queue"),
            ("outputs", "Output History"),
        ])
        self._seg.changed.connect(self._on_tab)
        hdr.addWidget(self._seg, alignment=Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(hdr)

        self._stack = QStackedWidget()
        self.queue_view = RenderQueueView()
        self.outputs_view = OutputsHistoryView()
        self._stack.addWidget(self.queue_view)
        self._stack.addWidget(self.outputs_view)
        root.addWidget(self._stack, 1)

    def _on_tab(self, key: str) -> None:
        self._stack.setCurrentWidget(self.queue_view if key == "queue" else self.outputs_view)

    def show_tab(self, key: str) -> None:
        self._seg.set_current(key, emit=True)
