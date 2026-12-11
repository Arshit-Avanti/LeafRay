"""Ordinary CapCut launch and observation of its Windows top-level window."""

from pathlib import Path
import time

import pywintypes
import win32api
import win32con
import win32gui
import win32process

from .control_runtime import capcut_executable, launch_signed_capcut


def _app_image(pid: int) -> Path:
    handle = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION | win32con.PROCESS_VM_READ, False, pid)
    try:
        return Path(win32process.GetModuleFileNameEx(handle, 0)).resolve(strict=True)
    finally:
        handle.Close()


def _app_window(executable: Path):
    windows = []

    def inspect(hwnd, _):
        try:
            if (not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd)
                    or win32gui.GetWindow(hwnd, win32con.GW_OWNER)
                    or win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOOLWINDOW):
                return
            title = win32gui.GetWindowText(hwnd).casefold().strip()
            if title != "capcut" and not title.startswith(("capcut ", "capcut-")):
                return
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            image = _app_image(pid)
            version = image.parent.name.split(".")
            if image != executable and not (
                image.parent.parent == executable.parent and image.name.casefold() == "capcut.exe"
                and len(version) == 4 and all(part.isascii() and part.isdecimal() for part in version)
            ):
                return
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            if right - left < 320 or bottom - top < 240:
                return
            delivered, _ = win32gui.SendMessageTimeout(
                hwnd, win32con.WM_NULL, 0, 0, win32con.SMTO_ABORTIFHUNG, 300,
            )
            if delivered and win32process.GetWindowThreadProcessId(hwnd)[1] == pid and win32gui.IsWindowVisible(hwnd):
                windows.append({
                    "hwnd": hwnd, "pid": pid, "width": right - left, "height": bottom - top,
                    "class": win32gui.GetClassName(hwnd), "responsive": True,
                })
        except (OSError, pywintypes.error):
            return

    win32gui.EnumWindows(inspect, None)
    if windows:
        return max(windows, key=lambda window: window["width"] * window["height"])
    return None


def open_capcut(*, timeout_s: float = 30) -> dict:
    try:
        executable = capcut_executable()
        if not executable.is_file():
            return {"status": "blocked", "reason": "capcut_executable_missing"}
        existing = _app_window(executable)
        if existing:
            return {"status": "already_open", "window": existing}
        process = launch_signed_capcut()
    except PermissionError as exc:
        reason = "capcut_signature_unverified" if str(exc) == "capcut_signature_unverified" else "capcut_access_denied"
        return {"status": "blocked", "reason": reason}
    except (OSError, pywintypes.error) as exc:
        return {"status": "failed", "reason": "capcut_start_failed", "winerror": getattr(exc, "winerror", None)}

    deadline = time.monotonic() + timeout_s
    previous = None
    while time.monotonic() < deadline:
        try:
            window = _app_window(executable)
        except pywintypes.error:
            return {"status": "failed", "reason": "capcut_window_probe_failed", "launch_pid": process.pid}
        identity = (window["hwnd"], window["pid"]) if window else None
        if identity and identity == previous:
            return {"status": "ready", "launch_pid": process.pid, "window": window}
        previous = identity
        time.sleep(min(0.5, max(0, deadline - time.monotonic())))
    exit_code = process.poll()
    return {
        "status": "failed",
        "reason": "capcut_process_exited_without_ready_window" if exit_code is not None else "capcut_window_timeout",
        "launch_pid": process.pid, "process_exit_code": exit_code,
    }
