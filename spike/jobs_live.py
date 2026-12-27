"""Longer jobs, in a guest browser of our own."""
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
    def new_tab(url, word):
        subprocess.Popen([r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", f"--user-data-dir={folder}", "--guest", url]); time.sleep(.8); return True
    d._new_tab = new_tab
    time.sleep(7); D.take_foreground(h); d.target = h; ui = UI(); ui.step = lambda t: print('   ', t, flush=True); e = Engine(d, ui, lambda *a: [])
    for n, text in enumerate(("open YouTube, find big buck bunny and play it and make it full screen", "make the video small and pause",
                 "open YouTube and search for relaxing piano and play the second one", "go to wikipedia and search for Kerala then zoom in and go to the bottom of the page")):
        D.take_foreground(h); d.target = h
        t = time.perf_counter(); e.handle(text); took = time.perf_counter() - t; time.sleep(1.5)
        im = ImageGrab.grab(win32gui.GetWindowRect(h)).convert("L"); im.resize((im.width // 2, im.height // 2)).save(f"{out}/j{n}.png")
        print(f"{text}: {took:.1f}s full={d.is_full_screen()} | {win32gui.GetWindowText(h)[:60]}".encode("ascii", "replace").decode(), flush=True)
finally:
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    time.sleep(2); shutil.rmtree(folder, ignore_errors=True)
