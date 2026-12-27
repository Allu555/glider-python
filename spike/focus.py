"""Which way of reaching the address bar works in the Spotify window."""
import sys
import threading
import time

sys.path.insert(0, ".")
import keyboard                                 # noqa: E402
import uiautomation as auto                     # noqa: E402
import win32gui                                 # noqa: E402

from glide.desktop import Desktop               # noqa: E402

d = Desktop(threading.Event())
print("switch:", d._switch("spotify"), "focus:", d._focus())
print("window:", win32gui.GetClassName(d.target), win32gui.GetWindowText(d.target)[:40].encode("ascii", "replace"))
bar = auto.ControlFromHandle(d.target).EditControl(Name="Address and search bar")
print("bar exists:", bar.Exists(1), "offscreen:", bar.IsOffscreen, "rect:", bar.BoundingRectangle)


def where(step):
    time.sleep(0.5)
    f = auto.GetFocusedControl()
    print(f"{step}: focused={f.ControlTypeName} {f.Name[:40].encode('ascii', 'replace')} bar_focus={bar.HasKeyboardFocus}")


where("start")
keyboard.send("alt+d"); where("alt+d")
keyboard.send("esc"); keyboard.send("f6"); where("f6")
bar.Click(simulateMove=False); where("click")
keyboard.send("esc")
