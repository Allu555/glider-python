"""Using the browser and tabs you already have open, instead of the default browser."""
import _ctypes
import ctypes
import os
import time

import uiautomation as auto
import win32gui
import win32process

BROWSERS = {"brave.exe", "chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "vivaldi.exe"}


def program(hwnd):
    """Full path of the program that owns a window; '' if Windows will not say."""
    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(0x1000, False, win32process.GetWindowThreadProcessId(hwnd)[1])
    if not handle:
        return ""
    path, size = ctypes.create_unicode_buffer(520), ctypes.c_uint(520)
    ok = kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
    kernel.CloseHandle(handle)
    return path.value if ok else ""


def browsers(windows):
    """The browser windows among these, most recently used first (Windows lists them that way)."""
    return [w for w in windows if os.path.basename(program(w)).lower() in BROWSERS]


def _tab(hwnd, word):
    deadline = time.monotonic() + 1.5
    try:
        for control, _depth in auto.WalkControl(auto.ControlFromHandle(hwnd), maxDepth=14):
            if time.monotonic() > deadline:
                break
            if control.ControlTypeName == "TabItemControl" and word in (control.Name or "").lower():
                return control
    except (OSError, _ctypes.COMError):
        pass
    return None


def find(windows, word):
    """(window, tab) already showing `word`; tab is None when it is the one in view. Or None."""
    found = browsers(windows)
    for hwnd in found:
        if word in win32gui.GetWindowText(hwnd).lower():
            return hwnd, None
    for hwnd in found:
        tab = _tab(hwnd, word)
        if tab:
            return hwnd, tab
    return None


def select(tab):
    try:
        tab.GetSelectionItemPattern().Select()
    except (AttributeError, OSError, _ctypes.COMError):
        tab.Click(simulateMove=False)
    time.sleep(0.3)


def selected(tab):
    try:
        return bool(tab.GetSelectionItemPattern().IsSelected)
    except (AttributeError, OSError, _ctypes.COMError):
        return False


def address_bar(hwnd):
    """Put the keyboard in the address bar. A website cannot intercept this, unlike Ctrl+L."""
    try:
        bar = auto.ControlFromHandle(hwnd).EditControl(Name="Address and search bar")
        if bar.Exists(1):
            bar.SetFocus()
            time.sleep(0.2)
            return bar.HasKeyboardFocus
    except (OSError, _ctypes.COMError):
        pass
    return False


def has_tabs(hwnd):
    """False for an installed web app, whose address bar is there but takes no room."""
    try:
        bar = auto.ControlFromHandle(hwnd).EditControl(Name="Address and search bar")
        return not bar.Exists(1) or bar.BoundingRectangle.width() > 0
    except (OSError, _ctypes.COMError):
        return True
