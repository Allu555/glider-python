"""Read only: what the YouTube and Spotify tabs currently show."""
import sys

sys.path.insert(0, ".")
import threading                               # noqa: E402

import uiautomation as auto                    # noqa: E402

from glide import browser                      # noqa: E402
from glide.desktop import Desktop, windows     # noqa: E402

d = Desktop(threading.Event())
safe = lambda s: s.encode("ascii", "replace").decode()[:90]
for word in ("youtube", "spotify"):
    hit = browser.find(windows(), word)
    if not hit:
        print(word, "not found")
        continue
    d.target = hit[0]
    bar = auto.ControlFromHandle(hit[0]).EditControl(Name="Address and search bar")
    print(word, "address:", safe(bar.GetValuePattern().Value) if bar.Exists(2) else "?")
    elements = d.elements()
    print("  elements:", len(elements))
    for e in [e for e in elements if e["type"] == "Button" and e["name"].lower().startswith(("play", "pause"))][:8]:
        print("  button:", safe(e["name"]))
    for e in [e for e in elements if e["type"] == "Hyperlink"][:12]:
        print("  link:", safe(e["name"]))
