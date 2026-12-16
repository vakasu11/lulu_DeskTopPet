from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes


def window_ledge(screen) -> tuple[int, int, int] | None:
    """Return the visible top edge of the front app in Qt logical coordinates."""
    if sys.platform != "win32" or screen is None:
        return None
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindow.restype = wintypes.HWND
    handle = user32.GetForegroundWindow()
    for _ in range(16):
        if not handle:
            return None
        hwnd = wintypes.HWND(handle)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value != os.getpid() and user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd):
            break
        handle = user32.GetWindow(hwnd, 2)  # GW_HWNDNEXT, skip Lulu and its menus.
    else:
        return None
    if user32.IsZoomed(hwnd):
        return None
    rect = wintypes.RECT()
    # DWMWA_EXTENDED_FRAME_BOUNDS excludes the invisible resize border.
    if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)):
        return None
    origin = screen.geometry().topLeft()
    ratio = screen.devicePixelRatio()
    if rect.bottom - rect.top < 100 * ratio:
        return None
    left = origin.x() + round((rect.left - origin.x()) / ratio)
    right = origin.x() + round((rect.right - origin.x()) / ratio)
    top = origin.y() + round((rect.top - origin.y()) / ratio)
    return left, top, right


def remove_windows_frame_artifacts(hwnd: int) -> None:
    if sys.platform != "win32" or not hwnd:
        return

    try:
        dwmapi = ctypes.WinDLL("dwmapi")
    except OSError:
        return

    # Windows 11 DWM attributes.
    DWMWA_NCRENDERING_POLICY = 2
    DWMWA_WINDOW_CORNER_PREFERENCE = 33
    DWMWA_BORDER_COLOR = 34
    DWMWA_CAPTION_COLOR = 35
    DWMWA_TEXT_COLOR = 36
    DWMWA_SYSTEMBACKDROP_TYPE = 38

    DWMNCRP_DISABLED = 1
    DWMWCP_DONOTROUND = 1
    DWMWA_COLOR_NONE = 0xFFFFFFFE
    DWMSBT_NONE = 1

    _set_dwm_int(dwmapi, hwnd, DWMWA_NCRENDERING_POLICY, DWMNCRP_DISABLED)
    _set_dwm_int(dwmapi, hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_DONOTROUND)
    _set_dwm_int(dwmapi, hwnd, DWMWA_BORDER_COLOR, DWMWA_COLOR_NONE)
    _set_dwm_int(dwmapi, hwnd, DWMWA_CAPTION_COLOR, DWMWA_COLOR_NONE)
    _set_dwm_int(dwmapi, hwnd, DWMWA_TEXT_COLOR, DWMWA_COLOR_NONE)
    _set_dwm_int(dwmapi, hwnd, DWMWA_SYSTEMBACKDROP_TYPE, DWMSBT_NONE)


def _set_dwm_int(dwmapi, hwnd: int, attribute: int, value: int) -> None:
    data = ctypes.c_int(value)
    try:
        dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd),
            ctypes.c_uint(attribute),
            ctypes.byref(data),
            ctypes.sizeof(data),
        )
    except OSError:
        return
