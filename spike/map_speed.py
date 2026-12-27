"""Old walk against one cached request, on every open window. Reads only."""
import sys, time, threading
sys.path.insert(0, ".")
import uiautomation as auto, win32gui
from glide import desktop as d
from uiautomation import uiautomation as core
C = core._AutomationClient.instance()
A, U = C.IUIAutomation, C.UIAutomationCore
kinds = [getattr(auto.ControlType, k) for k in d.CLICKABLE]
cond = A.CreatePropertyCondition(30003, kinds[0])
for k in kinds[1:]:
    cond = A.CreateOrCondition(cond, A.CreatePropertyCondition(30003, k))
req = A.CreateCacheRequest()
for p in (30003, 30005, 30001, 30022):
    req.AddProperty(p)
def fast(h):
    found = A.ElementFromHandle(h).FindAllBuildCache(4, cond, req)
    out = []
    for i in range(found.Length):
        e = found.GetElement(i); r = e.CachedBoundingRectangle
        n = (e.CachedName or "").strip()
        if n and not e.CachedIsOffscreen and r.right > r.left and r.bottom > r.top:
            out.append((n[:80], (r.left, r.top, r.right, r.bottom), e))
    return out
def slow(h):
    out, end = [], time.monotonic() + 6
    for c, _ in auto.WalkControl(auto.ControlFromHandle(h), maxDepth=30):
        if time.monotonic() > end: break
        if c.ControlTypeName in d.CLICKABLE:
            n = (c.Name or "").strip(); r = c.BoundingRectangle
            if n and not c.IsOffscreen and r.width() > 0 and r.height() > 0: out.append(n[:80])
    return out
last = None
for h in d.windows():
    if not d.usable(h): continue
    try:
        fast(h); t = time.perf_counter(); f = fast(h); a = time.perf_counter(); s = slow(h); b = time.perf_counter()
    except Exception as e:
        print("fail", win32gui.GetClassName(h), repr(e)[:80]); continue
    print(f"{win32gui.GetClassName(h)[:28]:28} min={bool(win32gui.IsIconic(h))} fast {a-t:.3f}s {len(f)}  slow {b-a:.3f}s {len(s)}  same={[x[0] for x in f]==s} missing={len(set(s)-set(x[0] for x in f))}")
    if f: last = f[0][2]
def other():
    with auto.UIAutomationInitializerInThread():
        c = auto.Control.CreateControlFromElement(last)
        print("other thread:", c.ControlTypeName, c.BoundingRectangle.width() >= 0)
t = threading.Thread(target=other); t.start(); t.join()
