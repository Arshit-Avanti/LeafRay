"""LeafRay Liquid Sky design tokens aligned to Maily visual specification."""

import ctypes
import os
from typing import Final

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QWidget

COLORS: Final[dict[str, str]] = {
    # Pure white editorial stage + saturated Maily atmospheric blues
    "canvas": "#FFFFFF",
    "surface_pure": "#FFFFFF",
    "surface_soft": "#F5F8FD",
    "surface_tint": "#EDF5FF",
    "blue_top": "#66CFFF",
    "blue_mid": "#2E9FF9",
    "blue_deep": "#127BEC",
    "blue_accent": "#1D9BF0",
    "sky_accent": "#0EA5E9",
    "sky_bright": "#67D4FF",
    "sky_tint": "rgba(14, 165, 233, 24)",
    "sky_tint_border": "rgba(14, 165, 233, 95)",
    # Hairline & focus tokens (borderless-first hierarchy)
    "border_glass": "rgba(226, 235, 246, 160)",
    "border_strong": "rgba(195, 214, 236, 190)",
    "border_focus": "#1D9BF0",
    # High-contrast ink
    "ink_primary": "#111827",
    "ink_secondary": "#4B5563",
    "ink_muted": "#6B7280",
    "ink_inverse": "#FFFFFF",
    # Dimensional button colors
    "cta_bg": "#111827",
    "cta_hover": "#1F2937",
    "cta_pressed": "#090D14",
    # Semantic status colors
    "success": "#059669",
    "success_bg": "rgba(5, 150, 105, 22)",
    "success_border": "rgba(5, 150, 105, 65)",
    "warning": "#D97706",
    "warning_bg": "rgba(217, 119, 6, 22)",
    "warning_border": "rgba(217, 119, 6, 65)",
    "danger": "#DC2626",
    "danger_bg": "rgba(220, 38, 38, 20)",
    "danger_border": "rgba(220, 38, 38, 65)",
    "planned": "#64748B",
    "planned_bg": "rgba(100, 116, 139, 18)",
    "planned_border": "rgba(100, 116, 139, 55)",
}

SPACING: Final[dict[str, int]] = {
    "xs": 4,
    "sm": 8,
    "md": 12,
    "lg": 16,
    "xl": 24,
    "xxl": 36,
}

RADIUS: Final[dict[str, int]] = {
    "sm": 12,
    "md": 14,
    "lg": 22,
    "xl": 30,
    "pill": 999,
}

MOTION: Final[dict[str, int]] = {
    "fast": 140,
    "page": 220,
    "expand": 200,
}


def ui_font(size_pt: float = 10, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont("Segoe UI Variable Text", int(round(size_pt)))
    if not font.exactMatch():
        font = QFont("Segoe UI", int(round(size_pt)))
    font.setPointSizeF(float(size_pt))
    font.setWeight(weight)
    return font


def display_font(size_pt: float = 22, weight: QFont.Weight = QFont.Weight.Bold) -> QFont:
    font = QFont("Segoe UI Variable Display", int(round(size_pt)))
    if not font.exactMatch():
        font = QFont("Segoe UI", int(round(size_pt)))
    font.setPointSizeF(float(size_pt))
    font.setWeight(weight)
    font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 97.0)
    return font


def rounded_display_font(size_pt: float = 34) -> QFont:
    """Rounded bold geometric headline matching Maily's soft hero typography."""
    font = QFont("Arial Rounded MT Bold", int(round(size_pt)))
    if not font.exactMatch():
        font = display_font(size_pt, weight=QFont.Weight.Bold)
    else:
        font.setPointSizeF(float(size_pt))
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 97.5)
    return font


def mono_font(size_pt: float = 9) -> QFont:
    font = QFont("Cascadia Mono", int(round(size_pt)))
    if not font.exactMatch():
        font = QFont("Consolas", int(round(size_pt)))
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def apply_glass_shadow(
    widget: QWidget,
    *,
    blur: int = 28,
    y_offset: int = 8,
    alpha: int = 22,
) -> QGraphicsDropShadowEffect:
    """Apply soft diffused ambient elevation shadow matching reference depth."""
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(blur)
    eff.setOffset(0, y_offset)
    eff.setColor(QColor(12, 34, 68, alpha))
    widget.setGraphicsEffect(eff)
    return eff


def apply_windows_light_titlebar(widget: QWidget) -> None:
    """Keep native Windows 11 frame in crisp light mode."""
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
    """Clean pure-white outer editorial canvas hosting luminous blue compositions."""

    def paintEvent(self, _event) -> None:
        from PySide6.QtGui import QPainter

        p = QPainter(self)
        p.fillRect(self.rect(), QColor(COLORS["canvas"]))
        p.end()


def apply_studio_theme(app: QApplication) -> None:
    """Apply pure-white editorial + dimensional dark/pearl Maily controls stylesheet."""
    app.setStyle("Fusion")
    app.setFont(ui_font(10))

    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(COLORS["canvas"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(COLORS["ink_primary"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(COLORS["surface_pure"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(COLORS["surface_soft"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(COLORS["ink_primary"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.Text, QColor(COLORS["ink_primary"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(COLORS["surface_pure"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(COLORS["ink_primary"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(COLORS["blue_accent"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(COLORS["ink_muted"]))
    app.setPalette(pal)

    c = COLORS
    qss = f"""
    QMainWindow {{
        background-color: {c['canvas']};
        color: {c['ink_primary']};
    }}
    QWidget {{
        color: {c['ink_primary']};
        selection-background-color: {c['blue_accent']};
        selection-color: #FFFFFF;
    }}
    QWidget#WhiteScrollBody {{
        background-color: #FFFFFF;
    }}
    QFrame#FloatingNavPill {{
        background-color: rgba(255, 255, 255, 248);
        border: 1px solid rgba(255, 255, 255, 255);
        border-radius: 26px;
    }}
    QFrame#HeroContextPill {{
        background-color: rgba(255, 255, 255, 246);
        border: 1px solid rgba(255, 255, 255, 255);
        border-radius: 19px;
    }}
    QFrame#GlassCard {{
        background-color: #FFFFFF;
        border: 1px solid rgba(232, 240, 249, 200);
        border-radius: 22px;
    }}
    QFrame#ElevatedGlassCard {{
        background-color: #FFFFFF;
        border: 1px solid rgba(226, 236, 247, 210);
        border-radius: 24px;
    }}
    QFrame#SelectedGlassCard {{
        background-color: #F4FAFF;
        border: 1.5px solid {c['blue_accent']};
        border-radius: 22px;
    }}
    QFrame#SoftInsetCard {{
        background-color: {c['surface_soft']};
        border: none;
        border-radius: 16px;
    }}
    QFrame#DropZone {{
        background-color: #F6FAFF;
        border: 1.5px dashed rgba(29, 155, 240, 115);
        border-radius: 20px;
    }}
    QFrame#DropZone[dragActive="true"] {{
        background-color: #E6F4FF;
        border: 2px dashed {c['blue_accent']};
    }}
    QLabel#HeroTitle {{
        font-size: 36px;
        font-weight: 700;
        color: #FFFFFF;
    }}
    QLabel#PageTitle {{
        font-size: 24px;
        font-weight: 700;
        color: {c['ink_primary']};
    }}
    QLabel#SectionTitle {{
        font-size: 16px;
        font-weight: 650;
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
    /* Dimensional Pearl / Soft White Button */
    QPushButton {{
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #FFFFFF, stop:1 #EEF3F9);
        color: {c['ink_primary']};
        border: 1px solid rgba(212, 224, 238, 190);
        border-radius: 13px;
        padding: 8px 18px;
        font-weight: 600;
        font-size: 12.5px;
    }}
    QPushButton:hover {{
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #FFFFFF, stop:1 #E5EEF9);
        border-color: rgba(168, 196, 228, 220);
    }}
    QPushButton:pressed {{
        background-color: #E2ECF8;
    }}
    QPushButton:focus {{
        border: 1.5px solid {c['border_focus']};
    }}
    QPushButton:disabled {{
        color: #9CA3AF;
        background-color: #F3F6FA;
        border-color: #E5EBF3;
    }}
    /* Dimensional Glossy Charcoal Primary CTA matching Maily */
    QPushButton#PrimaryPill {{
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #353E4D, stop:0.16 #1C232D, stop:1 #090C11);
        color: #FFFFFF;
        border: 1px solid #0B0E14;
        border-top: 1px solid rgba(255, 255, 255, 76);
        border-radius: 13px;
        font-weight: 600;
        padding: 10px 22px;
    }}
    QPushButton#PrimaryPill:hover {{
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #434E60, stop:0.18 #252E3B, stop:1 #11161F);
    }}
    QPushButton#PrimaryPill:pressed {{
        background-color: #090C11;
    }}
    QPushButton#PrimaryPill:disabled {{
        background-color: #CBD5E1;
        color: #FFFFFF;
        border: 1px solid #CBD5E1;
    }}
    QPushButton#PearlPill {{
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 rgba(255, 255, 255, 245), stop:1 rgba(232, 239, 247, 238));
        color: #111827;
        border: 1px solid rgba(255, 255, 255, 255);
        border-radius: 13px;
        font-weight: 600;
        padding: 10px 22px;
    }}
    QPushButton#PearlPill:hover {{
        background-color: #FFFFFF;
    }}
    QPushButton#SkyPill {{
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #3BB5FF, stop:1 #1385F0);
        color: #FFFFFF;
        border: 1px solid #1385F0;
        border-radius: 13px;
        font-weight: 600;
        padding: 9px 20px;
    }}
    QPushButton#DangerPill {{
        background-color: #FEF2F2;
        color: {c['danger']};
        border: 1px solid rgba(220, 38, 38, 70);
        border-radius: 13px;
    }}
    QPushButton#DangerPill:hover {{
        background-color: #FEE2E2;
    }}
    QPushButton#GhostButton {{
        background-color: transparent;
        border: none;
        color: {c['ink_secondary']};
        padding: 6px 12px;
        border-radius: 12px;
        font-weight: 500;
    }}
    QPushButton#GhostButton:hover {{
        background-color: #F1F6FC;
        color: {c['ink_primary']};
    }}
    /* Borderless minimal capsule nav links */
    QPushButton#NavPill {{
        background-color: transparent;
        border: none;
        border-radius: 15px;
        padding: 6px 11px;
        color: {c['ink_secondary']};
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#NavPill:hover {{
        background-color: #F3F7FC;
        color: {c['ink_primary']};
    }}
    QPushButton#NavPill[active="true"] {{
        background-color: #EDF4FC;
        color: {c['blue_deep']};
        font-weight: 650;
    }}
    QPushButton#CapsuleCta {{
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #353E4D, stop:0.18 #1A212B, stop:1 #090C11);
        color: #FFFFFF;
        border: 1px solid #090C11;
        border-top: 1px solid rgba(255, 255, 255, 72);
        border-radius: 15px;
        padding: 7px 14px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#CapsuleCta:hover {{
        background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
            stop:0 #444F61, stop:0.2 #242D3A, stop:1 #11161F);
    }}
    QPushButton#IconPill {{
        background-color: rgba(255, 255, 255, 245);
        border: 1px solid rgba(226, 236, 247, 210);
        border-radius: 18px;
        padding: 7px 12px;
        color: {c['ink_primary']};
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#IconPill:hover {{
        background-color: #F4F9FF;
    }}
    QPushButton#IconPill[active="true"] {{
        background-color: #EBF5FF;
        border: 1px solid {c['blue_accent']};
        color: {c['blue_deep']};
        font-weight: 600;
    }}
    QPushButton#SegmentBtn {{
        background-color: transparent;
        border: none;
        border-radius: 14px;
        padding: 7px 16px;
        color: {c['ink_secondary']};
        font-weight: 500;
    }}
    QPushButton#SegmentBtn[active="true"] {{
        background-color: #FFFFFF;
        color: {c['ink_primary']};
        border: none;
        font-weight: 600;
    }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: #F4F7FC;
        color: {c['ink_primary']};
        border: 1.5px solid transparent;
        border-radius: 13px;
        padding: 8px 13px;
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
        border: 1px solid #E2EAF4;
        selection-background-color: #E6F4FF;
        selection-color: {c['ink_primary']};
        outline: 0;
    }}
    QTableWidget, QListWidget, QTreeWidget {{
        background-color: #FFFFFF;
        alternate-background-color: #F8FBFF;
        border: none;
        border-radius: 16px;
        gridline-color: #EEF3FA;
        outline: 0;
    }}
    QHeaderView::section {{
        background-color: #F4F8FD;
        color: {c['ink_secondary']};
        border: none;
        padding: 9px 12px;
        font-size: 11px;
        font-weight: 600;
    }}
    QTableWidget::item:selected, QListWidget::item:selected {{
        background-color: #E6F4FF;
        color: {c['ink_primary']};
    }}
    QTabWidget::pane {{
        border: none;
        border-radius: 18px;
        background-color: #F7FAFE;
    }}
    QTabBar::tab {{
        background-color: transparent;
        color: {c['ink_secondary']};
        padding: 9px 16px;
        border-bottom: 2px solid transparent;
        font-size: 12.5px;
        font-weight: 500;
    }}
    QTabBar::tab:selected {{
        color: {c['blue_deep']};
        border-bottom: 2px solid {c['blue_accent']};
        font-weight: 600;
    }}
    QProgressBar {{
        background-color: #E6EEF8;
        border: none;
        border-radius: 5px;
        height: 8px;
        text-align: center;
        color: transparent;
    }}
    QProgressBar::chunk {{
        background-color: {c['blue_accent']};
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
        background: rgba(148, 179, 214, 120);
        border-radius: 4px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: rgba(100, 140, 185, 175);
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
        background: rgba(148, 179, 214, 120);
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
        border-radius: 9px;
        padding: 6px 10px;
        font-size: 11.5px;
    }}
    """
    app.setStyleSheet(qss)
