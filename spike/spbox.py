"""Find Spotify's search box, use it, and list the results."""
import sys
import threading
import time

sys.path.insert(0, ".")
import keyboard                                 # noqa: E402

from glide.desktop import Desktop               # noqa: E402

d = Desktop(threading.Event())
safe = lambda s: s.encode("ascii", "replace").decode()[:70]
d._switch("spotify"), d._focus()
boxes = [e for e in d.elements() if e["type"] in ("Edit", "ComboBox")]
print("boxes:", [safe(e["name"]) for e in boxes])
if boxes:
    print("clicked:", d.click(boxes[0]))
    time.sleep(0.5)
    keyboard.send("ctrl+a")
    keyboard.write("believer")
    time.sleep(1)
    keyboard.send("enter")
    time.sleep(3)
    for e in d.elements():
        if e["name"].lower().startswith(("play", "pause")):
            print(" ", e["type"], safe(e["name"]), e["box"][:2])
