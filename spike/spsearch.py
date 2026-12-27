"""Search inside the Spotify web app and list what can be pressed afterwards."""
import sys
import threading
import time

sys.path.insert(0, ".")
import keyboard                                 # noqa: E402
import uiautomation as auto                     # noqa: E402

from glide.desktop import Desktop               # noqa: E402

d = Desktop(threading.Event())
safe = lambda s: s.encode("ascii", "replace").decode()[:80]
print("switch:", d._switch("spotify"), "focus:", d._focus())
keyboard.send("ctrl+l")
time.sleep(0.5)
f = auto.GetFocusedControl()
print("after ctrl+l:", f.ControlTypeName, safe(f.Name))
keyboard.send("ctrl+a")
keyboard.write("believer")
keyboard.send("enter")
time.sleep(3)
for e in [e for e in d.elements() if e["name"].lower().startswith(("play", "pause"))][:10]:
    print(" ", e["type"], safe(e["name"]), e["box"][:2])
