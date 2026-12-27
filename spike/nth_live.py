"""On the open YouTube home page: list the videos in order, then play the second, third and fourth."""
import sys
import threading
import time

sys.path.insert(0, ".")
import keyboard                                  # noqa: E402
import win32gui                                  # noqa: E402

from glide.desktop import Desktop                # noqa: E402

safe = lambda s: s.encode("ascii", "replace").decode()[:60]
d = Desktop(threading.Event())
d.speed = 0.2


def home():
    d._switch("youtube"), d._focus()
    keyboard.send("esc")
    time.sleep(0.3)
    logo = next((e for e in d.elements() if e["name"] == "YouTube Home"), None)
    if logo:
        d.click(logo)
    time.sleep(3.5)


def watching():
    """The player's own title text, to see what really opened."""
    import uiautomation as auto
    names = []
    for control, _ in auto.WalkControl(auto.ControlFromHandle(d.target), maxDepth=30):
        if control.ControlTypeName == "TextControl" and control.BoundingRectangle.top > 870 \
                and control.BoundingRectangle.left < 100 and len(control.Name) > 8:
            names.append(control.Name)
    return safe(names[0]) if names else "?"


for number in (2, 3, 4):
    home()
    videos = d._videos()
    wanted = safe(videos[number - 1]["name"]) if len(videos) >= number else None
    start = time.time()
    result = d.play_nth("youtube", number)
    took = time.time() - start
    time.sleep(4)
    print(f"#{number}: of {len(videos)} videos, wanted {wanted!r}\n     result {result} in {took:.1f}s, now playing {watching()!r}")
keyboard.send("play/pause media")
