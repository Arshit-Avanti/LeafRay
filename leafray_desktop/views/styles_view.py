"""Liquid Sky Creative Styles Gallery: 11 adaptive templates with Vertical and Landscape CTAs."""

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
from ..widgets.common import StatusBadge, clear_layout


class CreativeStylesView(QWidget):
    """Browse all 11 LeafRay creative styles and launch directly in 9:16 or 16:9."""

    apply_template_requested = Signal(str, str)  # template_id, aspect ("9:16"|"16:9")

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
        self._lay = QVBoxLayout(body)
        self._lay.setContentsMargins(36, 22, 36, 36)
        self._lay.setSpacing(18)

        title = QLabel("Creative Styles")
        title.setObjectName("PageTitle")
        sub = QLabel(
            "Eleven adaptive style policies that shape pacing, framing, transitions, and sound independently of your subject niche."
        )
        sub.setObjectName("MutedText")
        sub.setWordWrap(True)
        self._lay.addWidget(title)
        self._lay.addWidget(sub)

        self._grid_host = QWidget()
        self._grid = QGridLayout(self._grid_host)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(14)
        self._cards: list[QFrame] = []
        self._cols = 2
        self._lay.addWidget(self._grid_host)
        self._lay.addStretch(1)

    def set_catalog(self, catalog: dict[str, Any], active_template_id: str = "ai-auto-director") -> None:
        clear_layout(self._grid)
        self._cards.clear()

        for idx, tpl in enumerate(catalog.get("templates", [])):
            tid = tpl["template_id"]
            card = QFrame()
            card.setObjectName("SelectedGlassCard" if tid == active_template_id else "GlassCard")
            apply_glass_shadow(card, blur=18, y_offset=5, alpha=14)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(18, 16, 18, 16)
            cl.setSpacing(8)

            top = QHBoxLayout()
            name = QLabel(tpl["name"])
            name.setFont(ui_font(12.5, weight=ui_font().Weight.DemiBold))
            top.addWidget(name, 1)
            top.addWidget(StatusBadge(tpl["category"], "sky" if tid == active_template_id else "planned"))
            cl.addLayout(top)

            desc = QLabel(tpl["description"])
            desc.setObjectName("MutedText")
            desc.setWordWrap(True)
            cl.addWidget(desc)

            dur_rng = tpl["target_duration_range_s"]
            beats = QLabel(f"Ideal duration {dur_rng[0]}–{dur_rng[1]}s  ·  Beats: " + " → ".join(tpl["required_beats"]))
            beats.setObjectName("CaptionText")
            beats.setWordWrap(True)
            cl.addWidget(beats)

            btn_row = QHBoxLayout()
            btn_row.setSpacing(8)
            btn_row.addStretch(1)
            v_btn = QPushButton("Vertical 9:16")
            v_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            v_btn.clicked.connect(lambda _=False, t=tid: self.apply_template_requested.emit(t, "9:16"))
            l_btn = QPushButton("Landscape 16:9")
            l_btn.setObjectName("PrimaryPill")
            l_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            l_btn.clicked.connect(lambda _=False, t=tid: self.apply_template_requested.emit(t, "16:9"))
            btn_row.addWidget(v_btn)
            btn_row.addWidget(l_btn)
            cl.addLayout(btn_row)

            self._cards.append(card)
            self._grid.addWidget(card, idx // self._cols, idx % self._cols)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        target_cols = 1 if self.width() < 920 else 2
        if target_cols != self._cols and self._cards:
            self._cols = target_cols
            while self._grid.count():
                self._grid.takeAt(0)
            for i, card in enumerate(self._cards):
                self._grid.addWidget(card, i // self._cols, i % self._cols)
