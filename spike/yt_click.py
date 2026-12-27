"""Click the first video, then search for a song and click one by name, checking the title changes."""
import sys
import threading
import time

sys.path.insert(0, ".")
import keyboard                                  # noqa: E402
import win32api                                  # noqa: E402
import win32con                                  # noqa: E402
import win32gui                                  # noqa: E402

from glide.desktop import Desktop                # noqa: E402

safe = lambda s: s.encode("ascii", "replace").decode()[:70]
d = Desktop(threading.Event())
d.speed = 0.2
title = lambda: safe(win32gui.GetWindowText(d.target))


def playing():
    return [safe(e["name"]) for e in d.elements() if e["name"].startswith(("Pause", "Play ("))][:2]


d._switch("youtube"), d._focus()
keyboard.send("esc")
time.sleep(1)
videos = d._videos()
print("first on screen:", safe(videos[0]["name"]) if videos else None)
box = videos[0]["control"].BoundingRectangle
x, y = (box.left + box.right) // 2, (box.top + box.bottom) // 2
under = win32gui.WindowFromPoint((x, y))
print("window under it is YouTube:", win32gui.GetAncestor(under, win32con.GA_ROOTOWNER) == win32gui.GetAncestor(d.target, win32con.GA_ROOTOWNER),
      safe(win32gui.GetClassName(under)), safe(win32gui.GetWindowText(win32gui.GetAncestor(under, 2))))
print("play first ->", d.play_first("youtube"))
time.sleep(5)
print("   title:", title(), playing())
videos = d._videos()
if len(videos) > 1:
    wanted = " ".join(videos[1]["name"].replace("|", " ").split()[:3])
    print("by name", safe(wanted), "->", d.play(wanted))
    time.sleep(5)
    print("   title:", title(), playing())
print("search and play ->", d.play("shape of you"))
time.sleep(5)
print("   title:", title(), playing())
keyboard.send("play/pause media")
