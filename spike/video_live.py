"""YouTube keys and tabs in a browser of our own: a new, muted Edge with an empty temporary profile."""
import subprocess, sys, tempfile, threading, time
sys.path.insert(0, ".")
import uiautomation as auto, win32gui, win32process
from glide import desktop as D, browser
from glide.engine import Engine
folder = tempfile.mkdtemp()
p = subprocess.Popen([r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", f"--user-data-dir={folder}", "--mute-audio", "--guest", "--no-first-run", "--window-size=1200,800",
                      "https://www.youtube.com/watch?v=aqz-KE-bpKQ", "https://example.com"])
class UI:
    def say(self, t): print("   said:", t, flush=True)
    mark = lambda *a: None; ring = clear = show = mark
try:
    import psutil
    d = D.Desktop(threading.Event()); h = None; end = time.time() + 20
    def ours(w):
        try: return win32process.GetWindowThreadProcessId(w)[1] in {p.pid, *(c.pid for c in psutil.Process(p.pid).children(recursive=True))}
        except psutil.Error: return False
    while not h and time.time() < end: h = next((w for w in D.windows() if ours(w)), None); time.sleep(.3)
    print("window", h)
    real = D.windows; D.windows = lambda: [w for w in real() if w == h]       # the user's own windows are out of reach
    time.sleep(6); d.target = h; D.take_foreground(h); e = Engine(d, UI(), lambda *a: [])
    size = lambda: (lambda r: (r[2]-r[0], r[3]-r[1]))(win32gui.GetWindowRect(h))
    def clock():
        for x in d.eyes.read(h):
            pass
        s = auto.ControlFromHandle(h).SliderControl(Name="Seek slider"); return s.GetValuePattern().Value if s.Exists(1) else "?"
    from PIL import ImageGrab
    def tabs(): return [(x["name"][:20], auto.Control.CreateControlFromElement(x["found"]).GetSelectionItemPattern().IsSelected) for x in d.eyes.read(h) if x["type"] == "TabItem"]
    n = [0]
    d._new_tab = lambda url, word: print("   would open a new tab:", url) or True
    for text in ("go to tab two", "close tab two", "play tum hi ho", "play tum hi ho", "play despacito"):
        d.target = h; D.take_foreground(h); t = time.perf_counter(); e.handle(text); took = time.perf_counter() - t; time.sleep(2.5)
        print(f"{text}: {took:.2f}s | {win32gui.GetWindowText(h)[:60]}".encode("ascii", "replace").decode(), flush=True)
finally:
    import shutil
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    time.sleep(2); shutil.rmtree(folder, ignore_errors=True)
