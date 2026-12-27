"""The new commands on the real computer. Restores volume and brightness and removes what it makes."""
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, ".")
import pythoncom                          # noqa: E402
import uiautomation as auto               # noqa: E402
import win32con                           # noqa: E402
import win32gui                           # noqa: E402

from glide import brain, panels, skills, store          # noqa: E402
from glide.desktop import Desktop, windows              # noqa: E402
from glide.engine import Engine                         # noqa: E402


class UI:
    last = ""

    def say(self, text):
        self.last = text
        print("   said:", text[:220].replace("\n", " "), flush=True)

    def show(self, title, body):
        print("   window:", title)

    def mark(self, *a):
        pass

    def clear(self):
        pass


pythoncom.CoInitialize()
store.FOLDER = Path(tempfile.mkdtemp())
with auto.UIAutomationInitializerInThread():
    desktop, ui = Desktop(threading.Event()), UI()
    engine = Engine(desktop, ui, brain.understand)
    engine.stopped, engine.summarise = desktop.stopped, brain.summarise

    def do(text):
        print(">", text, flush=True)
        try:
            engine.handle(text)
        except Exception as error:
            print("   ERROR", repr(error))

    volume, brightness = desktop.volume(), desktop.brightness()
    print("volume", volume, "brightness", brightness)
    for text in ("what time is it", "what is the date", "battery", "what is 45 times 12", "weather in London"):
        do(text)
    do("set volume to 25"), print("   now", desktop.volume()), do("undo that"), print("   restored", desktop.volume())
    if brightness is not None:
        do("set brightness to 40"), time.sleep(1), print("   now", desktop.brightness())
        do("undo that"), time.sleep(1), print("   restored", desktop.brightness())
    before = set(Path(os.path.expanduser("~")).glob("*Drive*/Pictures/Glide/*.png")) | set(Path.home().glob("Pictures/Glide/*.png"))
    do("take a screenshot"), do("undo that")

    # a test document in Notepad
    doc = Path(tempfile.mkdtemp(), "glide-feature-test.txt")
    doc.write_text("The library will be closed on Friday for repairs to the roof. Books due that day can be "
                   "returned on Monday without any fine. The reading room on the ground floor stays open as "
                   "usual, and the children's story hour moves to Saturday morning at ten.\n", encoding="utf-8")
    subprocess.Popen(["notepad.exe", str(doc)])
    found = None
    for _ in range(30):
        time.sleep(0.3)
        found = next((w for w in windows() if "glide-feature-test" in win32gui.GetWindowText(w)), None)
        if found:
            break
    print("notepad window:", bool(found))
    if found:
        desktop.target = found
        from glide.desktop import take_foreground
        take_foreground(found)
        time.sleep(1)
        if win32gui.GetForegroundWindow() == found:
            text = desktop.page_text()
            print("   page text read:", len(text), "characters")
            do("summarise this page")
        else:
            print("   could not bring Notepad forward")
        desktop.target = found
        win32gui.PostMessage(found, win32con.WM_CLOSE, 0, 0)
    name = next(iter(Path.home().glob("Downloads/*.pdf")), None)
    print("file search works:", bool(name) and bool(desktop.find_files(name.stem)))
    print("microphones:", panels.microphones())
    was = panels.starts_with_windows()
    panels.start_with_windows(True)
    print("start with Windows on:", panels.starts_with_windows())
    panels.start_with_windows(was)
    print("put back:", panels.starts_with_windows() == was)
    print("volume", desktop.volume(), "brightness", desktop.brightness())
