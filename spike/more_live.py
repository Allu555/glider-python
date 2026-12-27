"""The newer window and page commands, in a guest browser of our own."""
import subprocess, sys, tempfile, threading, time, shutil
sys.path.insert(0, ".")
import psutil, win32gui, win32process
from PIL import ImageGrab, ImageChops
from glide import desktop as D, more
from glide.engine import Engine
out = sys.argv[1]
folder = tempfile.mkdtemp()
p = subprocess.Popen([r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", f"--user-data-dir={folder}", "--mute-audio", "--guest", "--no-first-run",
    "--window-size=1200,800", "https://www.youtube.com/watch?v=aqz-KE-bpKQ", "https://en.wikipedia.org/wiki/Kerala"])
class UI:
    def say(self, t): print("   said:", t.encode("ascii", "replace").decode(), flush=True)
    mark = lambda *a: None; ring = clear = show = mark
try:
    d = D.Desktop(threading.Event()); h = None; end = time.time() + 20
    def ours(w):
        try: return win32process.GetWindowThreadProcessId(w)[1] in {p.pid, *(c.pid for c in psutil.Process(p.pid).children(recursive=True))}
        except psutil.Error: return False
    while not h and time.time() < end: h = next((w for w in D.windows() if ours(w)), None); time.sleep(.3)
    if not h: sys.exit("no window")
    real = D.windows; D.windows = lambda: [w for w in real() if w == h]
    d._new_tab = lambda url, word: print("   would open a new tab:", url) or True
    time.sleep(7); D.take_foreground(h); d.target = h; e = Engine(d, UI(), lambda *a: [])
    shot = lambda: ImageGrab.grab(win32gui.GetWindowRect(h)).convert("L")
    for n, text in enumerate(("switch to wikipedia", "zoom in", "zoom out", "go to the bottom of the page", "go to the top of the page", "find Malayalam on this page",
                 "open youtube", "open youtube", "make it full screen", "make the video small", "make the video small", "minimize", "switch to edge", "what is open")):
        before = shot(); t = time.perf_counter(); e.handle(text); took = time.perf_counter() - t; time.sleep(1.5)
        after = shot(); same = before.size == after.size and ImageChops.difference(before, after).getbbox() is None
        after.resize((after.width // 2, after.height // 2)).save(f"{out}/{n:02}.png") if not win32gui.IsIconic(h) else None
        print(f"{text}: {took:.2f}s changed={not same} full={d.is_full_screen()} small={bool(win32gui.IsIconic(h))} | {win32gui.GetWindowText(h)[:45]}".encode("ascii", "replace").decode(), flush=True)
finally:
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    time.sleep(2); shutil.rmtree(folder, ignore_errors=True)
for q in ("Kerala", "Mohanlal", "photosynthesis"): t = time.perf_counter(); r = more.look_up(q); print(f"{time.perf_counter()-t:.2f}s", str(r).encode("ascii", "replace").decode())
print(more.computer("status"))
