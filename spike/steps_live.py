"""Click, check and circle on a practice window of our own. Takes the mouse for a few seconds."""
import subprocess, sys, threading, time
sys.path.insert(0, ".")
import win32gui
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
app = QApplication([])
p = subprocess.Popen([sys.executable, "spike/practice_window.py"])
from glide import desktop as D
from glide.app import Overlay, Signals
from glide.engine import Engine
sig = Signals(); overlays = [Overlay(s) for s in app.screens()]
sig.ring.connect(lambda e: [o.ring(e) for o in overlays]); sig.marks.connect(lambda e, n: [o.set_marks(e, n) for o in overlays])
class UI:
    def say(self, t): print("  said:", t, flush=True)
    def mark(self, e, n): sig.marks.emit(e, n)
    def ring(self, e): sig.ring.emit({"box": e["box"], "name": e["name"]})
    def clear(self): sig.marks.emit([], False)
    def show(self, *a): pass
def work():
    import uiautomation as auto, pythoncom; pythoncom.CoInitialize()
    try:
        with auto.UIAutomationInitializerInThread():
            d = D.Desktop(threading.Event()); d.watch(True)
            h = 0
            while not h: h = win32gui.FindWindow(None, "Glide practice"); time.sleep(.1)
            time.sleep(1); d.target = h; D.take_foreground(h); time.sleep(1.2)
            e = Engine(d, UI(), lambda *a: [])
            for text in ("click working thing", "click quiet corner", "where is the working thing button", None, "click it", "minimize quote", "yes"):
                if text is None:
                    time.sleep(1.5)
                    from PIL import ImageGrab
                    x1, y1, x2, y2 = win32gui.GetWindowRect(h); ImageGrab.grab((x1 - 20, y1 - 20, x2 + 20, y2 + 20), all_screens=True).save(sys.argv[1]); continue
                t = time.perf_counter(); e.handle(text); print(f"{text}: {time.perf_counter()-t:.2f}s, map used {d.eyes.used}", flush=True); time.sleep(.6)
            print("minimised:", bool(win32gui.IsIconic(h)))
    finally: QTimer.singleShot(0, app, app.quit)
threading.Thread(target=work, daemon=True).start(); QTimer.singleShot(35000, app.quit); app.exec(); p.kill()
