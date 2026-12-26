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
        buf = (ctypes.c_uint * 4)()
        n = kernel32.GetConsoleProcessList(buf, 4)
        if n <= 1:  # console belongs to us only -> double-click launch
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
