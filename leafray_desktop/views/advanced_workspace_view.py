"""Optional contextual Advanced Editing Workspace hosting Media Library, Analysis, Timeline & Styles."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from ..theme import rounded_display_font
from ..widgets.common import SegmentedControl
from ..widgets.thumbnail_cache import ThumbnailCache
from .analysis_view import FootageAnalysisView
from .media_view import MediaLibraryView
from .styles_view import CreativeStylesView
from .timeline_view import TimelineStudioView


class AdvancedWorkspaceView(QWidget):
    """Contextual manual studio tools kept cleanly outside the default autonomous path."""

    back_to_studio_requested = Signal()

    def __init__(self, thumb_cache: ThumbnailCache, parent: QWidget | None = None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(36, 12, 36, 22)
        root.setSpacing(14)

        hdr = QHBoxLayout()
        hdr.setSpacing(14)
        t_col = QVBoxLayout()
        t_col.setSpacing(2)
        title = QLabel("Advanced Manual Workspace")
        title.setFont(rounded_display_font(22))
        sub = QLabel(
            "Optional manual inspection and precision editing tools — ordinary creations never require visiting here."
        )
        sub.setObjectName("MutedText")
        t_col.addWidget(title)
        t_col.addWidget(sub)
        hdr.addLayout(t_col, 1)

        self._seg = SegmentedControl([
            ("media", "Media Library"),
            ("analysis", "Footage Analysis"),
            ("timeline", "Timeline"),
            ("styles", "Creative Styles"),
        ])
        self._seg.changed.connect(self._on_tab)
        hdr.addWidget(self._seg, alignment=Qt.AlignmentFlag.AlignVCenter)

        back_btn = QPushButton("← Return to Studio")
        back_btn.setObjectName("PearlPill")
        back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        back_btn.clicked.connect(self.back_to_studio_requested.emit)
        hdr.addWidget(back_btn, alignment=Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(hdr)

        self._stack = QStackedWidget()
        self.media_view = MediaLibraryView(thumb_cache)
        self.analysis_view = FootageAnalysisView()
        self.timeline_view = TimelineStudioView()
        self.styles_view = CreativeStylesView()

        self._tab_map: dict[str, QWidget] = {
            "media": self.media_view,
            "analysis": self.analysis_view,
            "timeline": self.timeline_view,
            "styles": self.styles_view,
        }
        for w in self._tab_map.values():
            self._stack.addWidget(w)
        root.addWidget(self._stack, 1)

    def _on_tab(self, key: str) -> None:
        if key in self._tab_map:
            self._stack.setCurrentWidget(self._tab_map[key])

    def show_tab(self, key: str) -> None:
        self._seg.set_current(key, emit=True)
