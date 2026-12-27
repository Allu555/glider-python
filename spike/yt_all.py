import sys
import threading
import time

sys.path.insert(0, ".")
import uiautomation as auto                      # noqa: E402

from glide.desktop import Desktop                # noqa: E402

safe = lambda s: s.encode("ascii", "replace").decode()[:80]
d = Desktop(threading.Event())
d._switch("youtube"), d._focus()
time.sleep(1.5)
start = time.time()
found = d.elements()
print(len(found), f"{time.time() - start:.1f}s")
for e in found:
    if e["box"][1] > 190:
        print("  ", e["type"], e["box"], safe(e["name"]))
start, kinds, total = time.time(), {}, 0
for control, depth in auto.WalkControl(auto.ControlFromHandle(d.target), maxDepth=40):
    total += 1
    kinds[control.ControlTypeName] = kinds.get(control.ControlTypeName, 0) + 1
    if time.time() - start > 25:
        break
print("full walk:", total, f"{time.time() - start:.1f}s", kinds)
