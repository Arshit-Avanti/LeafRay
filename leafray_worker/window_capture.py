"""Bounded subprocess worker for a single verified Windows window capture."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from hashlib import sha256
import json
from pathlib import Path
import sys

import pywintypes
import win32api
import win32con
import win32gui
import win32process
import win32ui


PW_RENDERFULLCONTENT = 2


def _window_identity_matches(hwnd: int, owner: int, executable: Path) -> bool:
    if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
        return False
    if win32process.GetWindowThreadProcessId(hwnd)[1] != owner:
        return False
    handle = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION | win32con.PROCESS_VM_READ, False, owner)
    try:
        actual = Path(win32process.GetModuleFileNameEx(handle, 0))
        return actual == executable
    finally:
        handle.Close()


def capture_window(hwnd: int, owner: int, executable: Path) -> dict:
    if not _window_identity_matches(hwnd, owner, executable):
        return {"status": "window_identity_unverified"}
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    width, height = right - left, bottom - top
    if width < 32 or height < 32 or width > 4096 or height > 4096 or width * height > 8_294_400:
        return {"status": "window_geometry_unsupported"}

    handle = win32gui.GetWindowDC(hwnd)
    try:
        source = win32ui.CreateDCFromHandle(handle)
        target = source.CreateCompatibleDC()
        bitmap = win32ui.CreateBitmap()
        bitmap.CreateCompatibleBitmap(source, width, height)
        previous = target.SelectObject(bitmap)
        try:
            print_window = ctypes.WinDLL("user32", use_last_error=True).PrintWindow
            print_window.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
            print_window.restype = wintypes.BOOL
            if not print_window(hwnd, target.GetSafeHdc(), PW_RENDERFULLCONTENT):
                return {"status": "window_capture_failed"}
            if not _window_identity_matches(hwnd, owner, executable):
                return {"status": "window_identity_changed"}
            pixels = bitmap.GetBitmapBits(True)
            info = bitmap.GetInfo()
            stride = info["bmWidthBytes"]
            pixel_bytes = info["bmBitsPixel"] // 8
            if pixel_bytes not in {3, 4} or len(pixels) < stride * height:
                return {"status": "window_capture_format_unsupported"}
            colors = set()
            for row in range(height // 16, height, max(1, height // 8)):
                for column in range(width // 16, width, max(1, width // 8)):
                    offset = row * stride + column * pixel_bytes
                    colors.add(pixels[offset:offset + 3])
            if len(colors) < 2:
                return {"status": "window_capture_uniform"}
            return {"status": "captured", "width": width, "height": height, "sha256": sha256(pixels).hexdigest()}
        finally:
            target.SelectObject(previous)
            target.DeleteDC()
            win32gui.DeleteObject(bitmap.GetHandle())
    finally:
        win32gui.ReleaseDC(hwnd, handle)


if __name__ == "__main__":
    try:
        dpi = ctypes.WinDLL("user32").SetProcessDpiAwarenessContext
        dpi.argtypes = [ctypes.c_void_p]
        dpi.restype = wintypes.BOOL
        dpi(ctypes.c_void_p(-4))  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
        result = capture_window(int(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3]))
    except (OSError, ValueError, pywintypes.error, win32ui.error):
        result = {"status": "window_capture_failed"}
    print(json.dumps(result))
