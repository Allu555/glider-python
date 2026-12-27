import os, sys, threading, time
sys.path.insert(0, ".")
import keyboard, win32gui
from glide import browser
from glide.desktop import Desktop, windows

def front():
    w = win32gui.GetForegroundWindow()
    return f"{os.path.basename(browser.program(w))}: {win32gui.GetWindowText(w)[:60]}".encode("ascii", "replace").decode()

d = Desktop(threading.Event())
time.sleep(0.5)
count = lambda: len(browser.browsers(windows()))
print("browser windows before:", count())
for label, call in [("youtube play", lambda: d.play("lofi music")),
                    ("youtube first on page", lambda: d.play_first("youtube")),
                    ("spotify play", lambda: d.spotify("believer"))]:
    print(label, "->", call())
    time.sleep(6)
    print("   in front:", front())
    keyboard.send("play/pause media")
    time.sleep(1)
print("browser windows after:", count())
