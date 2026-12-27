"""The live map on the windows that are open. Reads only; clicks nothing, moves nothing."""
import sys, threading, time
sys.path.insert(0, ".")
import uiautomation as auto, win32gui
from glide import desktop, seeing
eyes = seeing.Eyes()
for h in desktop.windows():
    if not desktop.usable(h) or win32gui.IsIconic(h): continue
    t = time.perf_counter(); e = eyes.read(h); a = time.perf_counter(); g = eyes.glance(h); b = time.perf_counter()
    print(f"{win32gui.GetClassName(h)[:24]:24} read {a-t:.2f}s {len(e)} | glance {b-a:.4f}s")
    if len(e) > 20 and "Chrome" in win32gui.GetClassName(h):
        old, end = set(), time.monotonic() + 6
        for c, _ in auto.WalkControl(auto.ControlFromHandle(h), maxDepth=30):
            if time.monotonic() > end: break
            if c.ControlTypeName in seeing.CLICKABLE and c.Name.strip() and not c.IsOffscreen and c.BoundingRectangle.width() > 0: old.add((c.ControlTypeName, c.Name.strip()[:80]))
        new = {(x["type"] + "Control", x["name"]) for x in e}
        print("   only the old way saw:", [k for k, _ in old - new], "| only the new way:", len(new - old))
    w = seeing.Words(); t = time.perf_counter(); n = w.read(h); a = time.perf_counter(); m = w.read(h); b = time.perf_counter()
    print(f"   words: {sum(map(len, n))} in {a-t:.2f}s, again {b-a:.2f}s, same {n == m}")
eyes.window = lambda: win32gui.GetForegroundWindow(); eyes.looking.set()
import psutil; p = psutil.Process(); p.cpu_percent(); time.sleep(8)
print(f"watching for 8 s used {p.cpu_percent():.0f}% of one core; changes seen: {sum(eyes.changes.count.values())}")
