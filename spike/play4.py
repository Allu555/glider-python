import sys
import threading
import time

sys.path.insert(0, ".")
import keyboard                                 # noqa: E402

from glide.desktop import Desktop               # noqa: E402

safe = lambda s: s.encode("ascii", "replace").decode()[:90]
d = Desktop(threading.Event())
for query in ("shape of you", "believer"):
    print(query, "->", d.spotify(query))
    time.sleep(5)
    links = [safe(e["name"]) for e in d.elements() if e["box"][1] > 850 and e["type"] == "Hyperlink"]
    print("   now playing:", links[:2])
keyboard.send("play/pause media")
