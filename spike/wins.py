import os
import sys
import time

sys.path.insert(0, ".")
import uiautomation as auto                     # noqa: E402
import win32gui                                 # noqa: E402

from glide import browser                       # noqa: E402
from glide.desktop import windows               # noqa: E402

safe = lambda s: s.encode("ascii", "replace").decode()[:80]
for w in browser.browsers(windows()):
    bar = auto.ControlFromHandle(w).EditControl(Name="Address and search bar")
    value = bar.GetValuePattern().Value if bar.Exists(1) else "-"
    shown = not win32gui.IsIconic(w)
    focus = browser.address_bar(w) if "youtube" in win32gui.GetWindowText(w).lower() else None
    print(os.path.basename(browser.program(w)), "|", safe(win32gui.GetWindowText(w))[:50], "|", safe(value)[:70], "| shown", shown, "| bar focusable", focus)
