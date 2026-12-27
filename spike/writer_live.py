"""The real thing: sentences in, Notepad and VS Code out. Leaves the files in Downloads\\Glide."""
import sys
import threading
import time

import pythoncom
import win32gui

sys.path.insert(0, ".")
from glide import brain, store          # noqa: E402
from glide.desktop import Desktop       # noqa: E402
from glide.engine import Engine         # noqa: E402

pythoncom.CoInitialize()
began = time.monotonic()


class Ui:
    def say(self, text):
        print(f"  {time.monotonic() - began:5.1f}s said: {text}", flush=True)

    def step(self, text):
        print(f"  {time.monotonic() - began:5.1f}s {text}", flush=True)

    def __getattr__(self, name):
        return lambda *a, **k: None


stopped = threading.Event()
desktop = Desktop(stopped)
engine = Engine(desktop, Ui(), brain.understand)
engine.stopped, engine.write, engine.read_fact = stopped, brain.write, brain.read_fact
real = store.get
store.get = lambda key, default=None: True if key == "wikipedia" else real(key, default)       # only for this test
for sentence in sys.argv[1:]:
    print(">", sentence)
    began = time.monotonic()
    engine.handle(sentence)
    print(f"  {time.monotonic() - began:5.1f}s in front: {win32gui.GetWindowText(win32gui.GetForegroundWindow())}")
