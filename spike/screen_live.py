"""On the open YouTube: click the first video, then one by name, scroll, minimise and restore."""
import sys
import threading
import time

sys.path.insert(0, ".")
import keyboard                                  # noqa: E402
import win32gui                                  # noqa: E402

from glide.desktop import Desktop                # noqa: E402

safe = lambda s: s.encode("ascii", "replace").decode()[:70]
d = Desktop(threading.Event())
d.speed = 0.2
title = lambda: safe(win32gui.GetWindowText(d.target))


def names():
    return [safe(e["name"]) for e in d._videos()]


print("switch:", d._switch("youtube"), "focus:", d._focus())
time.sleep(1)
before = names()
print("videos on screen:", len(before), before[:4])
print("first video ->", d.play_first("youtube"))
time.sleep(5)
now = d._videos()
print("videos now:", len(now), [safe(e["name"])[:40] for e in now[:5]])
if len(now) > 1:
    wanted = " ".join(now[1]["name"].replace("|", " ").split()[:3])
    print("by name:", safe(wanted), "->", d.press_named(wanted))
    time.sleep(5)
    print("   playing page title:", title())
top = [e["box"][1] for e in d._videos()][:3]
d.scroll("down")
time.sleep(1.5)
print("scroll moved the list:", top, "->", [e["box"][1] for e in d._videos()][:3])
d.scroll("up")
keyboard.send("play/pause media")
print("minimize:", d.window("minimize"))
time.sleep(1.5)
print("   minimised:", bool(win32gui.IsIconic(d.minimized)))
d.target = None
print("maximize:", d.window("maximize"))
time.sleep(1)
print("   back:", not win32gui.IsIconic(d.minimized))
