"""Cross-platform helpers for this project.

Centralizes the OS-specific bits so the rest of the code can run on
Windows, Linux and macOS without import-time crashes:

- picking the right Python interpreter to launch child processes
- opening child processes (new console only on Windows)
- screen size (ctypes user32 on Windows, Tk/Pygame elsewhere)
- moving the absolute mouse pointer (user32 / X11 / CoreGraphics)
- opening a folder in the native file manager (explorer / open / xdg-open)
"""

import ctypes
import os
import shutil
import subprocess
import sys

IS_WINDOWS = sys.platform.startswith("win")
IS_MACOS = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")

_DEBUG_PREFIX = "[platform_utils]"


def _log(message):
    """Small debug helper so child-process launches are traceable."""
    print(f"{_DEBUG_PREFIX} {message}")


# ---------------------------------------------------------------------------
# Python interpreter selection
# ---------------------------------------------------------------------------
def get_python_command():
    """Return the command prefix used to launch Python child processes.

    Requested behavior:
    - Linux/macOS: ``python3`` (fallback ``python``)
    - Windows: ``py -3`` (latest Python 3, fallback ``python``)

    If we are running inside a virtual environment we keep using that
    environment's interpreter so installed packages are still importable.
    eyeGestures 4.x requires Python >= 3.13 and a compiled Rust engine, so the
    currently running interpreter is preferred when it satisfies that.
    """
    virtual_env = os.environ.get("VIRTUAL_ENV")
    if virtual_env:
        if IS_WINDOWS:
            candidate = os.path.join(virtual_env, "Scripts", "python.exe")
        else:
            candidate = os.path.join(virtual_env, "bin", "python")
        if os.path.exists(candidate):
            _log(f"Using virtualenv interpreter: {candidate}")
            return [candidate]

    # The v4 engine requires Python >= 3.13; prefer the interpreter that is
    # already running this app (it has the right packages/engine available).
    if sys.version_info >= (3, 13):
        _log(f"Using current interpreter (Python {sys.version.split()[0]}): {sys.executable}")
        return [sys.executable]

    if IS_WINDOWS:
        if shutil.which("py"):
            return ["py", "-3"]
        if shutil.which("python"):
            return ["python"]
    else:
        if shutil.which("python3"):
            return ["python3"]
        if shutil.which("python"):
            return ["python"]

    return [sys.executable]


def build_script_command(path, argv=None):
    """Build a ``python <script> [args...]`` command list for the current OS."""
    command = get_python_command() + [path]
    if argv:
        command.extend(str(arg) for arg in argv)
    return command


# ---------------------------------------------------------------------------
# Child process launching
# ---------------------------------------------------------------------------
def popen_script(path, argv=None, **popen_kwargs):
    """Launch a Python script with the platform-appropriate interpreter."""
    command = build_script_command(path, argv)
    _log(f"Launching process: {command}")

    if IS_WINDOWS:
        popen_kwargs.setdefault("creationflags", subprocess.CREATE_NEW_CONSOLE)
    else:
        popen_kwargs.setdefault("start_new_session", True)

    return subprocess.Popen(command, **popen_kwargs)


def popen_command(command, **popen_kwargs):
    """Launch an arbitrary command (non-Python) in a portable way."""
    _log(f"Launching command: {command}")
    if IS_WINDOWS:
        popen_kwargs.setdefault("creationflags", subprocess.CREATE_NEW_CONSOLE)
    else:
        popen_kwargs.setdefault("start_new_session", True)
    return subprocess.Popen(command, **popen_kwargs)


# ---------------------------------------------------------------------------
# Screen size
# ---------------------------------------------------------------------------
def get_screen_size(root=None):
    """Return ``(width, height)`` for the primary screen on any platform."""
    if IS_WINDOWS:
        user32 = ctypes.windll.user32
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)

    if root is not None:
        try:
            return root.winfo_screenwidth(), root.winfo_screenheight()
        except Exception:
            pass

    try:
        import tkinter as tk

        probe = tk.Tk()
        probe.withdraw()
        size = probe.winfo_screenwidth(), probe.winfo_screenheight()
        probe.destroy()
        return size
    except Exception:
        pass

    try:
        import pygame

        info = pygame.display.Info()
        return info.current_w, info.current_h
    except Exception:
        pass

    _log("Could not detect screen size, falling back to 1920x1080")
    return 1920, 1080


# ---------------------------------------------------------------------------
# Absolute mouse movement
# ---------------------------------------------------------------------------
_X11_DISPLAY = None


def _move_mouse_windows(x, y):
    ctypes.windll.user32.SetCursorPos(int(x), int(y))


def _move_mouse_macos(x, y):
    class CGPoint(ctypes.Structure):
        _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

    app_services = ctypes.cdll.LoadLibrary(
        "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
    )
    app_services.CGWarpMouseCursorPosition.argtypes = [CGPoint]
    app_services.CGWarpMouseCursorPosition.restype = ctypes.c_int
    app_services.CGWarpMouseCursorPosition(CGPoint(float(x), float(y)))
    app_services.CGAssociateMouseAndMouseCursorPosition(1)


def _move_mouse_x11(x, y):
    global _X11_DISPLAY

    if not os.environ.get("DISPLAY"):
        _log("No DISPLAY found (Wayland?). Absolute mouse move is unsupported.")
        return

    libx11 = ctypes.cdll.LoadLibrary("libX11.so.6")
    libx11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    libx11.XOpenDisplay.restype = ctypes.c_void_p
    libx11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    libx11.XDefaultRootWindow.restype = ctypes.c_ulong
    libx11.XWarpPointer.argtypes = [
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.c_ulong,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_int,
        ctypes.c_int,
    ]
    libx11.XFlush.argtypes = [ctypes.c_void_p]

    if _X11_DISPLAY is None:
        _X11_DISPLAY = libx11.XOpenDisplay(None)
    if not _X11_DISPLAY:
        _log("Could not open X11 display, skipping mouse move.")
        return

    root_window = libx11.XDefaultRootWindow(_X11_DISPLAY)
    libx11.XWarpPointer(
        _X11_DISPLAY, 0, root_window, 0, 0, 0, 0, int(x), int(y)
    )
    libx11.XFlush(_X11_DISPLAY)


def move_mouse(x, y):
    """Move the OS cursor to absolute ``(x, y)`` pixels on any platform."""
    try:
        if IS_WINDOWS:
            _move_mouse_windows(x, y)
        elif IS_MACOS:
            _move_mouse_macos(x, y)
        elif IS_LINUX:
            _move_mouse_x11(x, y)
        else:
            _log(f"Unsupported platform for mouse move: {sys.platform}")
    except Exception as exc:
        _log(f"move_mouse({x}, {y}) failed: {exc}")


# ---------------------------------------------------------------------------
# File manager
# ---------------------------------------------------------------------------
def open_path(path):
    """Open a file/folder with the native file manager. Returns bool success."""
    if not os.path.exists(path):
        _log(f"open_path target does not exist: {path}")
        return False

    if IS_WINDOWS:
        command = ["explorer", path]
    elif IS_MACOS:
        command = ["open", path]
    else:
        opener = shutil.which("xdg-open")
        if not opener:
            _log("xdg-open not found; cannot open file manager.")
            return False
        command = [opener, path]

    try:
        popen_command(command)
        return True
    except Exception as exc:
        _log(f"open_path({path}) failed: {exc}")
        return False
