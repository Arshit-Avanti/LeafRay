"""Brands workspace: reusable visual identities, palettes, and brand rules."""

import json
import secrets
from typing import Any

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..theme import apply_glass_shadow, rounded_display_font, ui_font
from ..widgets.common import AtmosphericBanner, StatusBadge, clear_layout


class BrandStore:
    """Local QSettings persistence for creator/commercial brand identities."""

    def __init__(self) -> None:
        self._settings = QSettings("LeafRay", "LeafRayStudio")

    def list_brands(self) -> list[dict[str, Any]]:
        raw = str(self._settings.value("brand_profiles_json", "") or "").strip()
        if not raw:
            return [
                {
                    "brand_id": "default-creator",
                    "name": "LeafRay Clean Light",
                    "accent_hex": "#1D9BF0",
                    "platform": "YouTube",
                    "rules": ["Crisp framing", "No strobe cuts"],
                }
            ]
        try:
            data = json.loads(raw)
            return list(data) if isinstance(data, list) else []
        except Exception:
            return []

    def save_brand(self, brand: dict[str, Any]) -> list[dict[str, Any]]:
        brands = self.list_brands()
        bid = brand.get("brand_id") or f"brand-{secrets.token_hex(3)}"
        brand["brand_id"] = bid
        idx = next((i for i, b in enumerate(brands) if b["brand_id"] == bid), None)
        if idx is not None:
            brands[idx] = brand
        else:
            brands.insert(0, brand)
        self._settings.setValue("brand_profiles_json", json.dumps(brands))
        return brands


class BrandsView(QWidget):
    """Maily-styled Brand Kit Manager applying optional identity rules to autonomous briefs."""

    brands_updated = Signal(list)
    use_brand_in_studio_requested = Signal(dict)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._store = BrandStore()
        self._brands = self._store.list_brands()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(scroll)

        body = QWidget()
        body.setObjectName("WhiteScrollBody")
        scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(36, 14, 36, 36)
        lay.setSpacing(22)

        banner = AtmosphericBanner(
            "BRAND PROFILES",
            "Brands & Visual Identity",
            "Create optional brand profiles with preferred accent colors, target platforms, and guardrail rules.",
        )
        lay.addWidget(banner)

        # Create/Update Brand Card
        form_card = QFrame()
        form_card.setObjectName("GlassCard")
        apply_glass_shadow(form_card, blur=24, y_offset=6, alpha=16)
        fl = QVBoxLayout(form_card)
        fl.setContentsMargins(24, 20, 24, 22)
        fl.setSpacing(14)

        ft = QLabel("Save a Brand Profile")
        ft.setFont(rounded_display_font(15))
        fl.addWidget(ft)

        grid = QGridLayout()
        grid.setSpacing(12)
        self._name_edit = QLineEdit()
        self._name_edit.setPlaceholderText("e.g., Sunbeam Roasters")
        self._hex_edit = QLineEdit("#1D9BF0")
        self._platform_combo = QComboBox()
        self._platform_combo.addItems(["YouTube", "Instagram Reels", "YouTube Shorts", "LinkedIn", "Commercial"])
        self._rules_edit = QLineEdit()
        self._rules_edit.setPlaceholderText("Optional rules (comma-separated, e.g., Warm lighting, Clear voiceover)")

        grid.addWidget(QLabel("Brand Name"), 0, 0)
        grid.addWidget(self._name_edit, 0, 1)
        grid.addWidget(QLabel("Accent Hex"), 0, 2)
        grid.addWidget(self._hex_edit, 0, 3)
        grid.addWidget(QLabel("Default Platform"), 1, 0)
        grid.addWidget(self._platform_combo, 1, 1)
        grid.addWidget(QLabel("Creative Rules"), 1, 2)
        grid.addWidget(self._rules_edit, 1, 3)
        fl.addLayout(grid)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        save_btn = QPushButton("Save Brand Profile")
        save_btn.setObjectName("PrimaryPill")
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(save_btn)
        fl.addLayout(btn_row)
        lay.addWidget(form_card)

        self._grid_host = QWidget()
        self._grid = QGridLayout(self._grid_host)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(16)
        lay.addWidget(self._grid_host)
        lay.addStretch(1)

        self._render_cards()

    def brands(self) -> list[dict[str, Any]]:
        return list(self._brands)

    def _on_save(self) -> None:
        name = self._name_edit.text().strip()
        if not name:
            return
        hex_code = self._hex_edit.text().strip() or "#1D9BF0"
        if not QColor.isValidColorName(hex_code):
            hex_code = "#1D9BF0"
        rules = [r.strip() for r in self._rules_edit.text().split(",") if r.strip()]
        self._brands = self._store.save_brand({
            "name": name,
            "accent_hex": hex_code,
            "platform": self._platform_combo.currentText(),
            "rules": rules,
        })
        self._name_edit.clear()
        self._rules_edit.clear()
        self._render_cards()
        self.brands_updated.emit(self._brands)

    def _render_cards(self) -> None:
        clear_layout(self._grid)
        for idx, b in enumerate(self._brands):
            card = QFrame()
            card.setObjectName("ElevatedGlassCard")
            apply_glass_shadow(card, blur=22, y_offset=6, alpha=14)
            cl = QVBoxLayout(card)
            cl.setContentsMargins(20, 18, 20, 18)
            cl.setSpacing(10)

            top = QHBoxLayout()
            swatch = QFrame()
            swatch.setFixedSize(20, 20)
            swatch.setStyleSheet(f"background-color: {b.get('accent_hex', '#1D9BF0')}; border-radius: 10px;")
            name = QLabel(b["name"])
            name.setFont(ui_font(12.5, weight=ui_font().Weight.DemiBold))
            top.addWidget(swatch)
            top.addWidget(name, 1)
            top.addWidget(StatusBadge(b.get("platform", "YouTube"), "sky"))
            cl.addLayout(top)

            rules_txt = ", ".join(b.get("rules", [])) or "Clean natural visual balance"
            rl = QLabel(rules_txt)
            rl.setObjectName("MutedText")
            rl.setWordWrap(True)
            cl.addWidget(rl)

            foot = QHBoxLayout()
            foot.addStretch(1)
            use_btn = QPushButton("Apply in Studio")
            use_btn.setObjectName("PrimaryPill")
            use_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            use_btn.clicked.connect(lambda _=False, br=b: self.use_brand_in_studio_requested.emit(br))
            foot.addWidget(use_btn)
            cl.addLayout(foot)

            self._grid.addWidget(card, idx // 2, idx % 2)
