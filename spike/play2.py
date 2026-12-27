import os
import sys
import threading
import time

sys.path.insert(0, ".")
import keyboard                                 # noqa: E402
import win32gui                                 # noqa: E402

from glide import browser                       # noqa: E402
from glide.desktop import Desktop, windows      # noqa: E402

d = Desktop(threading.Event())
safe = lambda s: s.encode("ascii", "replace").decode()[:70]
front = lambda: safe(win32gui.GetWindowText(win32gui.GetForegroundWindow()))
before = len(browser.browsers(windows()))
for label, call in [("spotify 'believer'", lambda: d.spotify("believer")),
                    ("youtube 'lofi music'", lambda: d.play("lofi music")),
                    ("youtube first on page", lambda: d.play_first("youtube"))]:
    print(label, "->", call())
    time.sleep(7)
    print("   title:", front())
    keyboard.send("play/pause media")
    time.sleep(1.5)
print("browser windows:", before, "->", len(browser.browsers(windows())))
