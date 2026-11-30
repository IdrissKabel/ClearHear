"""ClearHear application entry point."""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from . import __app_name__, __version__
from .config import AppSettings
from .ui.main_window import MainWindow
from .ui.theme import apply_theme
from .ui.widgets import app_icon


def _install_exception_hook() -> None:
    def hook(exc_type, exc, tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        print(text, file=sys.stderr)
        try:
            QMessageBox.critical(
                None,
                "ClearHear – unexpected error",
                "An unexpected error occurred.\n\n"
                f"{exc_type.__name__}: {exc}\n\n"
                "See the console for the full traceback.",
            )
        except Exception:
            pass

    sys.excepthook = hook


def main(argv: list[str] | None = None) -> int:
    app = QApplication(sys.argv if argv is None else argv)
    app.setApplicationName(__app_name__)
    app.setApplicationDisplayName(__app_name__)
    app.setOrganizationName(__app_name__)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(True)

    apply_theme(app, Path(__file__).resolve().parent / "ui" / "assets")
    _install_exception_hook()

    settings = AppSettings()
    window = MainWindow(settings)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
