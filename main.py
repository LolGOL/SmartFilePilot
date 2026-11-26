from __future__ import annotations

import sys

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Smart File Pilot")
    app.setQuitOnLastWindowClosed(False)
    app.setFont(QFont("Segoe UI", 9))

    window = MainWindow()
    app.setWindowIcon(window.app_icon)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
