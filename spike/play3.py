import sys
import threading
import time

sys.path.insert(0, ".")
import keyboard                                 # noqa: E402
import win32con                                 # noqa: E402
import win32gui                                 # noqa: E402

from glide import browser                       # noqa: E402
from glide.desktop import Desktop, windows      # noqa: E402

safe = lambda s: s.encode("ascii", "replace").decode()[:100]
for w in browser.browsers(windows()):           # close the extra window my last test opened
    if "cozy winter" in win32gui.GetWindowText(w).lower():
        win32gui.PostMessage(w, win32con.WM_CLOSE, 0, 0)
        print("closed test window")
time.sleep(2)
d = Desktop(threading.Event())
front = lambda: safe(win32gui.GetWindowText(win32gui.GetForegroundWindow()))
before = len(browser.browsers(windows()))
for label, call in [("spotify 'believer'", lambda: d.spotify("believer")),
                    ("youtube 'lofi music'", lambda: d.play("lofi music"))]:
    print(label, "->", call())
    time.sleep(8)
    print("   title:", front())
    for e in d.elements():
        if e["box"][1] > 800 and e["type"] in ("Button", "Hyperlink") and "spotify" in label:
            print("     bottom bar:", e["type"], safe(e["name"]))
        if "youtube" in label and (e["type"] == "Hyperlink" and "minute" in e["name"] or e["name"].startswith(("Pause", "Play ("))):
            print("     ", e["type"], safe(e["name"]))
            break
    keyboard.send("play/pause media")
    time.sleep(1.5)
print("browser windows:", before, "->", len(browser.browsers(windows())))
