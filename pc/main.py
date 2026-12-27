"""Entry point for USB Port & Cable Tester v2.0 (Windows PC App)."""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk
from pathlib import Path

# Allow running directly as `python pc/main.py` or frozen via PyInstaller
_PC_DIR = Path(__file__).resolve().parent
if str(_PC_DIR) not in sys.path:
    sys.path.insert(0, str(_PC_DIR))

from usb_tester.ui.app_window import AppWindow  # noqa: E402


def _enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main() -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    AppWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
