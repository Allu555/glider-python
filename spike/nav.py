"""Step through loading an address in the open Spotify tab, reading the address bar after each step."""
import sys
import threading
import time

sys.path.insert(0, ".")
import keyboard                                 # noqa: E402
import uiautomation as auto                     # noqa: E402
import win32gui                                 # noqa: E402

from glide.desktop import Desktop               # noqa: E402

d = Desktop(threading.Event())
url = "https://open.spotify.com/search/believer"
print("switch:", d._switch("spotify"), "focus:", d._focus())
bar = auto.ControlFromHandle(d.target).EditControl(Name="Address and search bar")


def show(step):
    time.sleep(0.6)
    value = bar.GetValuePattern().Value if bar.Exists(1) else "no address bar"
    print(f"{step}: front is target={win32gui.GetForegroundWindow() == d.target} bar={value[:70]!r}")


from glide import browser                       # noqa: E402
print("address bar focused:", browser.address_bar(d.target))
keyboard.send("ctrl+a"); keyboard.write(url); show("typed")
keyboard.send("delete"); keyboard.send("enter"); show("enter")
time.sleep(3); show("after 3s")
for e in [e for e in d.elements() if e["type"] == "Button" and e["name"].lower().startswith(("play", "pause"))][:6]:
    print("  button:", e["name"].encode("ascii", "replace").decode())
