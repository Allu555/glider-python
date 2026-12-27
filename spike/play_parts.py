"""Which part of "play" is slow? Looks only: opens, clicks and types nothing."""
import sys, time
sys.path.insert(0, ".")
import uiautomation as auto
from glide import browser, desktop
from glide.sites import first_video
def t(name, f):
    a = time.perf_counter(); r = f(); print(f"{name}: {time.perf_counter()-a:.2f}s", str(r)[:60].encode("ascii", "replace").decode()); return r
for q in ("popular songs", "popular songs", "shape of you"): t(f"first video for {q}", lambda: first_video(q))
w = t("windows", desktop.windows); b = t("browsers", lambda: browser.browsers(w)); f = t("find youtube tab", lambda: browser.find(w, "youtube"))
if b: t("has tabs", lambda: browser.has_tabs(b[0])); t("find address bar", lambda: auto.ControlFromHandle(b[0]).EditControl(Name="Address and search bar").Exists(1))
