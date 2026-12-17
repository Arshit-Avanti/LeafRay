"""Executable entrypoint for LEAFRAY Desktop Application."""

import argparse
import ctypes
import os
from pathlib import Path
import sys
import traceback

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import QApplication

from leafray_worker.setup_v08 import check_setup

from .icons import brand_pixmap
from .main_window import MainWindow
from .theme import apply_studio_theme

ASSETS_ICO = Path(__file__).resolve().parent / "assets" / "leafray.ico"


def _initialize_local_services(data_root: Path) -> None:
    """Ensure local data directories exist and run preflight before launching the desktop shell."""
    for sub in ("projects", "temp", "models", "exports", "logs"):
        (data_root / sub).mkdir(parents=True, exist_ok=True)
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    try:
        log_f = (data_root / "logs" / "desktop_crash.log").open("a", encoding="utf-8", errors="replace")
        if sys.stderr is None:
            sys.stderr = log_f
        _orig_hook = sys.excepthook
        def _log_exc(exc_type, exc_val, exc_tb):
            traceback.print_exception(exc_type, exc_val, exc_tb, file=log_f)
            log_f.flush()
            if sys.__stderr__ is not None:
                _orig_hook(exc_type, exc_val, exc_tb)
        sys.excepthook = _log_exc
    except Exception:
        pass
    check_setup()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LEAFRAY Desktop Video Production Studio")
    parser.add_argument("--data-root", type=Path, default=Path(r"D:\LeafRayData"))
    args = parser.parse_args(argv)

    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LeafRay.Studio.Desktop.1")
        except Exception:
            pass

    _initialize_local_services(args.data_root)

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv[:1])
    app.setApplicationName("LEAFRAY")
    app.setOrganizationName("LeafRay")
    apply_studio_theme(app)

    app_icon = QIcon(str(ASSETS_ICO)) if ASSETS_ICO.is_file() else QIcon(brand_pixmap(64))
    app.setWindowIcon(app_icon)

    win = MainWindow(data_root=args.data_root)
    win.setWindowTitle("LEAFRAY")
    win.setWindowIcon(app_icon)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
