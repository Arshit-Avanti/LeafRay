"""LeafRay Liquid Sky design tokens, glass surfaces, motion timings, and Windows DWM integration."""

import ctypes
import os
from typing import Final

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPalette,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QWidget

COLORS: Final[dict[str, str]] = {
    # Liquid Sky luminous atmospheric palette
    "sky_zenith": "#D9ECFF",
    "sky_mid": "#ECF5FF",
    "sky_cloud": "#F7FAFF",
    "surface_pure": "#FFFFFF",
    "glass_card": "rgba(255, 255, 255, 218)",
    "glass_elevated": "rgba(255, 255, 255, 240)",
    "glass_subtle": "rgba(241, 246, 253, 210)",
    "glass_input": "rgba(255, 255, 255, 232)",
    "glass_hover": "rgba(235, 245, 255, 235)",
    # Borders & specular highlights
    "border_glass": "rgba(148, 179, 214, 78)",
    "border_strong": "rgba(100, 140, 185, 118)",
    "border_focus": "#0284C7",
    # Ink hierarchy (WCAG AA/AAA on light surfaces)
    "ink_primary": "#0F172A",
    "ink_secondary": "#475569",
    "ink_muted": "#64748B",
    "ink_inverse": "#FFFFFF",
    # Monochromatic CTA + Sky Blue accents
    "cta_bg": "#0F172A",
    "cta_hover": "#1E293B",
    "cta_pressed": "#334155",
    "sky_accent": "#0284C7",
    "sky_bright": "#38BDF8",
    "sky_tint": "rgba(14, 165, 233, 28)",
    "sky_tint_border": "rgba(14, 165, 233, 95)",
    # Semantic statuses
    "success": "#059669",
    "success_bg": "rgba(5, 150, 105, 24)",
    "success_border": "rgba(5, 150, 105, 78)",
    "warning": "#D97706",
    "warning_bg": "rgba(217, 119, 6, 24)",
    "warning_border": "rgba(217, 119, 6, 78)",
    "danger": "#DC2626",
    "danger_bg": "rgba(220, 38, 38, 22)",
    "danger_border": "rgba(220, 38, 38, 78)",
    "planned": "#64748B",
    "planned_bg": "rgba(100, 116, 139, 20)",
    "planned_border": "rgba(100, 116, 139, 62)",
}

SPACING: Final[dict[str, int]] = {
    "xs": 4,
    "sm": 8,
    "md": 12,
    "lg": 16,
    "xl": 24,
    "xxl": 32,
}

RADIUS: Final[dict[str, int]] = {
    "sm": 10,
    "md": 14,
    "lg": 20,
    "xl": 26,
    "pill": 999,
}

MOTION: Final[dict[str, int]] = {
    "fast": 140,
    "page": 220,
    "expand": 200,
}


def ui_font(size_pt: int = 10, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont("Segoe UI Variable Text", size_pt)
    if not font.exactMatch():
        font = QFont("Segoe UI", size_pt)
    font.setWeight(weight)
    return font


def display_font(size_pt: int = 22, weight: QFont.Weight = QFont.Weight.DemiBold) -> QFont:
    font = QFont("Segoe UI Variable Display", size_pt)
    if not font.exactMatch():
        font = QFont("Segoe UI", size_pt)
    font.setWeight(weight)
    return font


def mono_font(size_pt: int = 9) -> QFont:
    font = QFont("Cascadia Mono", size_pt)
    if not font.exactMatch():
        font = QFont("Consolas", size_pt)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def apply_glass_shadow(
    widget: QWidget,
    *,
    blur: int = 28,
    y_offset: int = 8,
    alpha: int = 22,
) -> QGraphicsDropShadowEffect:
    """Apply soft sky-tinted elevation shadow without heavy compositor overhead."""
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(blur)
    eff.setOffset(0, y_offset)
    eff.setColor(QColor(15, 45, 90, alpha))
    widget.setGraphicsEffect(eff)
    return eff


def apply_windows_light_titlebar(widget: QWidget) -> None:
    """Ensure Windows 11 native titlebar uses light mode matching Liquid Sky."""
    if os.name != "nt":
        return
    try:
        hwnd = int(widget.winId())
        dwmapi = ctypes.windll.dwmapi
        value = ctypes.c_int(0)
        rc = dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        if rc != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


class LiquidSkyBackdrop(QWidget):
    """Luminous Maily-inspired sky-blue & frosted porcelain canvas painted cleanly."""

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        sky = QLinearGradient(0, 0, 0, h)
        sky.setColorAt(0.0, QColor("#D8ECFF"))
        sky.setColorAt(0.28, QColor("#ECF5FF"))
        sky.setColorAt(0.65, QColor("#F8FBFF"))
        sky.setColorAt(1.0, QColor("#FFFFFF"))
        p.fillRect(self.rect(), sky)

        # Soft atmospheric sunlight blooms
        bloom_tr = QRadialGradient(w * 0.84, h * 0.12, max(w, h) * 0.45)
        bloom_tr.setColorAt(0.0, QColor(125, 211, 252, 82))
        bloom_tr.setColorAt(0.55, QColor(186, 230, 253, 34))
        bloom_tr.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(self.rect(), QBrush(bloom_tr))

        bloom_tl = QRadialGradient(w * 0.16, h * 0.18, max(w, h) * 0.40)
        bloom_tl.setColorAt(0.0, QColor(255, 255, 255, 165))
        bloom_tl.setColorAt(0.6, QColor(224, 242, 254, 48))
        bloom_tl.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(self.rect(), QBrush(bloom_tl))

        # Subtle floating cloud horizon band
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 95))
        p.drawEllipse(int(w * 0.58), int(h * 0.58), int(w * 0.55), int(h * 0.45))
        p.end()


def apply_studio_theme(app: QApplication) -> None:
    """Apply cohesive Liquid Sky light-first palette and stylesheet."""
    app.setStyle("Fusion")
    app.setFont(ui_font(10))

    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(COLORS["sky_cloud"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(COLORS["ink_primary"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(COLORS["surface_pure"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#F3F7FC"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(COLORS["ink_primary"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(COLORS["surface_pure"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(COLORS["ink_primary"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(COLORS["surface_pure"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(COLORS["ink_primary"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(COLORS["sky_accent"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(COLORS["surface_pure"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(COLORS["ink_muted"]))
    app.setPalette(pal)

    c = COLORS
    qss = f"""
    QMainWindow {{
        background-color: {c['sky_cloud']};
        color: {c['ink_primary']};
    }}
    QWidget {{
        color: {c['ink_primary']};
        selection-background-color: {c['sky_accent']};
        selection-color: {c['surface_pure']};
    }}
    QFrame#FloatingNavPill {{
        background-color: rgba(255, 255, 255, 224);
        border: 1px solid rgba(255, 255, 255, 245);
        border-radius: 22px;
    }}
    QFrame#GlassCard {{
        background-color: rgba(255, 255, 255, 222);
        border: 1px solid rgba(186, 210, 236, 120);
        border-radius: 20px;
    }}
    QFrame#ElevatedGlassCard {{
        background-color: rgba(255, 255, 255, 242);
        border: 1px solid rgba(168, 198, 230, 130);
        border-radius: 18px;
    }}
    QFrame#SelectedGlassCard {{
        background-color: rgba(240, 249, 255, 245);
        border: 1.5px solid {c['sky_accent']};
        border-radius: 18px;
    }}
    QFrame#SoftInsetCard {{
        background-color: rgba(241, 247, 254, 210);
        border: 1px solid rgba(186, 210, 236, 95);
        border-radius: 14px;
    }}
    QFrame#DropZone {{
        background-color: rgba(246, 250, 255, 225);
        border: 1.5px dashed rgba(100, 149, 200, 145);
        border-radius: 18px;
    }}
    QFrame#DropZone[dragActive="true"] {{
        background-color: rgba(224, 242, 254, 235);
        border: 2px dashed {c['sky_accent']};
    }}
    QLabel#HeroTitle {{
        font-size: 30px;
        font-weight: 650;
        color: {c['ink_primary']};
        letter-spacing: -0.6px;
    }}
    QLabel#PageTitle {{
        font-size: 22px;
        font-weight: 650;
        color: {c['ink_primary']};
        letter-spacing: -0.4px;
    }}
    QLabel#SectionTitle {{
        font-size: 14px;
        font-weight: 600;
        color: {c['ink_primary']};
    }}
    QLabel#MutedText {{
        color: {c['ink_secondary']};
        font-size: 12.5px;
    }}
    QLabel#CaptionText {{
        color: {c['ink_muted']};
        font-size: 11.5px;
    }}
    QLabel#MonoLabel {{
        font-family: "Cascadia Mono", "Consolas", monospace;
        font-size: 11px;
        color: {c['ink_secondary']};
    }}
    QPushButton {{
        background-color: rgba(255, 255, 255, 238);
        color: {c['ink_primary']};
        border: 1px solid rgba(148, 179, 214, 115);
        border-radius: 999px;
        padding: 7px 16px;
        font-weight: 500;
        font-size: 12.5px;
    }}
    QPushButton:hover {{
        background-color: #FFFFFF;
        border-color: rgba(100, 140, 185, 165);
    }}
    QPushButton:pressed {{
        background-color: #EDF5FF;
    }}
    QPushButton:focus {{
        border: 1.5px solid {c['border_focus']};
    }}
    QPushButton:disabled {{
        color: #94A3B8;
        background-color: rgba(248, 250, 252, 180);
        border-color: rgba(203, 213, 225, 110);
    }}
    QPushButton#PrimaryPill {{
        background-color: {c['cta_bg']};
        color: {c['ink_inverse']};
        border: 1px solid {c['cta_bg']};
        font-weight: 600;
        padding: 9px 20px;
    }}
    QPushButton#PrimaryPill:hover {{
        background-color: {c['cta_hover']};
    }}
    QPushButton#PrimaryPill:pressed {{
        background-color: {c['cta_pressed']};
    }}
    QPushButton#PrimaryPill:disabled {{
        background-color: #CBD5E1;
        color: #FFFFFF;
        border-color: #CBD5E1;
    }}
    QPushButton#SkyPill {{
        background-color: {c['sky_accent']};
        color: #FFFFFF;
        border: 1px solid {c['sky_accent']};
        font-weight: 600;
        padding: 9px 20px;
    }}
    QPushButton#SkyPill:hover {{
        background-color: #0369A1;
    }}
    QPushButton#DangerPill {{
        background-color: rgba(254, 242, 242, 235);
        color: {c['danger']};
        border: 1px solid rgba(220, 38, 38, 85);
    }}
    QPushButton#DangerPill:hover {{
        background-color: #FEE2E2;
    }}
    QPushButton#GhostButton {{
        background-color: transparent;
        border: 1px solid transparent;
        color: {c['ink_secondary']};
        padding: 6px 12px;
    }}
    QPushButton#GhostButton:hover {{
        background-color: rgba(255, 255, 255, 180);
        color: {c['ink_primary']};
    }}
    QPushButton#NavPill {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 16px;
        padding: 6px 10px;
        color: {c['ink_secondary']};
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#NavPill:hover {{
        background-color: rgba(236, 245, 255, 210);
        color: {c['ink_primary']};
    }}
    QPushButton#NavPill[active="true"] {{
        background-color: {c['cta_bg']};
        color: #FFFFFF;
        font-weight: 600;
    }}
    QPushButton#IconPill {{
        background-color: rgba(255, 255, 255, 224);
        border: 1px solid rgba(186, 210, 236, 120);
        border-radius: 17px;
        padding: 6px 11px;
        color: {c['ink_primary']};
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#IconPill:hover {{
        background-color: #FFFFFF;
        border-color: rgba(100, 140, 185, 165);
    }}
    QPushButton#IconPill[active="true"] {{
        background-color: {c['sky_tint']};
        border: 1.5px solid {c['sky_accent']};
        color: {c['sky_accent']};
        font-weight: 600;
    }}
    QPushButton#SegmentBtn {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 14px;
        padding: 6px 15px;
        color: {c['ink_secondary']};
        font-weight: 500;
    }}
    QPushButton#SegmentBtn[active="true"] {{
        background-color: #FFFFFF;
        color: {c['ink_primary']};
        border: 1px solid rgba(186, 210, 236, 125);
        font-weight: 600;
    }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: rgba(255, 255, 255, 242);
        color: {c['ink_primary']};
        border: 1px solid rgba(148, 179, 214, 120);
        border-radius: 12px;
        padding: 7px 12px;
        font-size: 12.5px;
    }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border: 1.5px solid {c['border_focus']};
        background-color: #FFFFFF;
    }}
    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QComboBox QAbstractItemView {{
        background-color: #FFFFFF;
        color: {c['ink_primary']};
        border: 1px solid rgba(148, 179, 214, 145);
        selection-background-color: #E0F2FE;
        selection-color: {c['ink_primary']};
        outline: 0;
    }}
    QTableWidget, QListWidget, QTreeWidget {{
        background-color: rgba(255, 255, 255, 235);
        alternate-background-color: #F7FAFF;
        border: 1px solid rgba(186, 210, 236, 115);
        border-radius: 14px;
        gridline-color: rgba(203, 219, 238, 115);
        outline: 0;
    }}
    QHeaderView::section {{
        background-color: #F2F7FD;
        color: {c['ink_secondary']};
        border: none;
        border-bottom: 1px solid rgba(186, 210, 236, 120);
        padding: 8px 12px;
        font-size: 11px;
        font-weight: 600;
    }}
    QTableWidget::item:selected, QListWidget::item:selected {{
        background-color: #E0F2FE;
        color: {c['ink_primary']};
    }}
    QTabWidget::pane {{
        border: 1px solid rgba(186, 210, 236, 115);
        border-radius: 16px;
        background-color: rgba(255, 255, 255, 228);
    }}
    QTabBar::tab {{
        background-color: transparent;
        color: {c['ink_secondary']};
        padding: 8px 16px;
        border-bottom: 2px solid transparent;
        font-size: 12.5px;
        font-weight: 500;
    }}
    QTabBar::tab:selected {{
        color: {c['sky_accent']};
        border-bottom: 2px solid {c['sky_accent']};
        font-weight: 600;
    }}
    QProgressBar {{
        background-color: #E2ECF7;
        border: none;
        border-radius: 5px;
        height: 8px;
        text-align: center;
        color: transparent;
    }}
    QProgressBar::chunk {{
        background-color: {c['sky_accent']};
        border-radius: 5px;
    }}
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 4px 2px;
    }}
    QScrollBar::handle:vertical {{
        background: rgba(148, 179, 214, 130);
        border-radius: 4px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: rgba(100, 140, 185, 180);
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        height: 0px;
        background: transparent;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: rgba(148, 179, 214, 130);
        border-radius: 4px;
        min-width: 28px;
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        width: 0px;
        background: transparent;
    }}
    QSplitter::handle {{
        background-color: transparent;
    }}
    QToolTip {{
        background-color: {c['ink_primary']};
        color: #FFFFFF;
        border: none;
        border-radius: 8px;
        padding: 6px 10px;
        font-size: 11.5px;
    }}
    """
    app.setStyleSheet(qss)
