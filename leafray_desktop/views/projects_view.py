"""Project Management workspace: visual project gallery with format & creation summary."""

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..theme import apply_glass_shadow, ui_font
from ..widgets.common import EmptyStateView, StatusBadge, clear_layout


class ProjectsView(QWidget):
    """Visual project organizer free of backend jargon."""

    open_project_requested = Signal(str)
    new_project_requested = Signal()
    enter_studio_requested = Signal(str, str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)

        body = QWidget()
        scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(36, 24, 36, 36)
        lay.setSpacing(20)

        hdr = QHBoxLayout()
        t_col = QVBoxLayout()
        t_col.setSpacing(3)
        title = QLabel("Projects")
        title.setObjectName("PageTitle")
        sub = QLabel("Organize creative productions, switch active workspaces, or start something new.")
        sub.setObjectName("MutedText")
        t_col.addWidget(title)
        t_col.addWidget(sub)
        hdr.addLayout(t_col, 1)

        new_btn = QPushButton("+ New Project")
        new_btn.setObjectName("PrimaryPill")
        new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_btn.clicked.connect(self.new_project_requested.emit)
        hdr.addWidget(new_btn)
        lay.addLayout(hdr)

        self._grid_host = QWidget()
        self._grid = QGridLayout(self._grid_host)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(16)
        lay.addWidget(self._grid_host)
        lay.addStretch(1)

    def set_projects(self, projects: list[dict[str, Any]], active_project_id: str | None) -> None:
        clear_layout(self._grid)

        if not projects:
            self._grid.addWidget(
                EmptyStateView(
                    "No Projects Yet",
                    "Create your first project to gather footage, choose a style, and render locally.",
                    "Create Project",
                    self.new_project_requested.emit,
                ),
                0, 0, 1, 2,
            )
            return

        for idx, p in enumerate(projects):
            is_active = p["project_id"] == active_project_id
            card = QFrame()
            card.setObjectName("SelectedGlassCard" if is_active else "GlassCard")
            apply_glass_shadow(card, blur=18, y_offset=5, alpha=14)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(20, 18, 20, 18)
            cl.setSpacing(10)

            top = QHBoxLayout()
            name = QLabel(p["name"])
            name.setFont(ui_font(13, weight=ui_font().Weight.DemiBold))
            top.addWidget(name, 1)
            top.addWidget(StatusBadge(p.get("aspect_ratio", "16:9"), "sky"))
            if is_active:
                top.addWidget(StatusBadge("Active", "ready"))
            cl.addLayout(top)

            tpl = p.get("template_id", "ai-auto-director").replace("-", " ").title()
            meta = QLabel(f"Style: {tpl}  ·  {p.get('asset_count', 0)} clips  ·  {p.get('timeline_count', 0)} sequences  ·  {p.get('artifact_count', 0)} exports")
            meta.setObjectName("CaptionText")
            cl.addWidget(meta)

            if p.get("prompt"):
                pr = QLabel(p["prompt"][:120] + ("..." if len(p["prompt"]) > 120 else ""))
                pr.setObjectName("MutedText")
                pr.setWordWrap(True)
                cl.addWidget(pr)

            foot = QHBoxLayout()
            foot.addStretch(1)
            pid = p["project_id"]
            aspect = p.get("aspect_ratio", "16:9")
            if is_active:
                btn = QPushButton("Open in Studio")
                btn.setObjectName("PrimaryPill")
                btn.clicked.connect(lambda _=False, a=aspect: self.enter_studio_requested.emit(a, "edit"))
            else:
                btn = QPushButton("Switch to Project")
                btn.clicked.connect(lambda _=False, k=pid: self.open_project_requested.emit(k))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            foot.addWidget(btn)
            cl.addLayout(foot)

            self._grid.addWidget(card, idx // 2, idx % 2)
