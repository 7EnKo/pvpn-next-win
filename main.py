"""PVPN-Next Windows entry point.

No arguments  -> GUI (mobile-style Tk window), console window is hidden.
With arguments -> CLI (same commands as the previous Windows build).
"""
import sys


def _hide_console():
    """Hide the console window when the app was started by double-click."""
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32
        hwnd = kernel32.GetConsoleWindow()
        if not hwnd:
            return
        # --onefile build runs a bootloader + child in one console,
        # so always hide it in GUI mode.
        user32.ShowWindow(hwnd, 0)
    except Exception:
        pass


def main():
    if len(sys.argv) > 1:
        from pvpn_next_win.cli import main as cli_main
        cli_main()
        return
    try:
        from pvpn_next_win.gui import launch_gui
        _hide_console()
        launch_gui()
    except Exception:
        from pvpn_next_win.cli import main as cli_main
        cli_main()


if __name__ == "__main__":
    main()
