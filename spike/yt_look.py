"""Read only: the video links Glide can see on the open YouTube page, and how long it takes."""
import sys
import threading
import time

sys.path.insert(0, ".")
import win32gui                                  # noqa: E402

from glide import browser                        # noqa: E402
from glide.desktop import VIDEO, Desktop, windows   # noqa: E402

d = Desktop(threading.Event())
hit = browser.find(windows(), "youtube")
if not hit:
    sys.exit("no YouTube open")
d.target = hit[0]
print("restored:", d._focus())
time.sleep(2)
print("window:", win32gui.GetWindowText(hit[0])[:60].encode("ascii", "replace"), win32gui.GetWindowRect(hit[0]), "tabs" if browser.has_tabs(hit[0]) else "web app")
start = time.time()
found = d.elements()
print(f"{len(found)} elements in {time.time() - start:.1f}s")
links = [e for e in found if e["type"] == "Hyperlink"]
print(len(links), "links,", sum(bool(VIDEO.search(e['name'])) for e in links), "with a length")
for e in links[:25]:
    print("  ", e["box"], e["name"][:100].encode("ascii", "replace").decode())
