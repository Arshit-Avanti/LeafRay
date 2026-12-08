"""Executable entrypoint for LeafRay Studio desktop application."""

import argparse
from pathlib import Path
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from .icons import brand_pixmap
from .main_window import MainWindow
from .theme import apply_studio_theme


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LeafRay Studio Desktop Application")
    parser.add_argument("--data-root", type=Path, default=Path(r"D:\LeafRayData"))
    args = parser.parse_args(argv)

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv[:1])
    app.setApplicationName("LeafRay Studio")
    app.setOrganizationName("LeafRay")
    apply_studio_theme(app)

    win = MainWindow(data_root=args.data_root)
    win.setWindowIcon(brand_pixmap(32))
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
