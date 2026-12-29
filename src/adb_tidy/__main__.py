from __future__ import annotations

import platform
import sys
from PySide6.QtWidgets import QApplication

from . import __app_name__
from .ui.main_window import MainWindow, resolve_app_icon


def _hide_standalone_console_window() -> None:
    """On Windows, hide the console window if launched standalone (not inside an interactive shell)."""
    if platform.system() != "Windows" or "--console" in sys.argv or "--debug" in sys.argv:
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32
        hwnd = kernel32.GetConsoleWindow()
        if not hwnd:
            return
        # Only hide if this process owns the console alone (so running from an existing terminal stays visible)
        buf = (ctypes.c_uint * 4)()
        count = kernel32.GetConsoleProcessList(buf, 4)
        if count <= 1:
            user32.ShowWindow(hwnd, 0)  # SW_HIDE
    except Exception:
        pass


def main() -> int:
    _hide_standalone_console_window()
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    app.setWindowIcon(resolve_app_icon())
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
