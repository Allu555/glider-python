"""Live checks of the floating orb against a throwaway window, and of the recorder using a saved clip."""
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

import win32api
import win32con
import win32gui

sys.path.insert(0, ".")
TITLE = "Glide test target"

if sys.argv[1:] == ["target"]:
    from PySide6.QtWidgets import QApplication, QPushButton
    app = QApplication(sys.argv)
    button = QPushButton("press me")
    button.clicked.connect(lambda: print("pressed", flush=True))
    button.setWindowTitle(TITLE)
    button.setGeometry(500, 300, 500, 400)
    button.show()
    sys.exit(app.exec())

from PySide6.QtCore import QTimer                # noqa: E402
from PySide6.QtWidgets import QApplication       # noqa: E402

from glide.desktop import Desktop                # noqa: E402
from glide.ui import CENTRE, Orb                 # noqa: E402

app = QApplication(sys.argv)
toggles = []


class Worker:
    speed, speak_replies, desktop = 0.1, True, None

    def submit(self, text):
        pass

    def toggle_talk(self, source):
        toggles.append(source)


target = subprocess.Popen([sys.executable, __file__, "target"], stdout=subprocess.PIPE, text=True)
presses = []
threading.Thread(target=lambda: [presses.append(line.strip()) for line in target.stdout], daemon=True).start()
orb = Orb(Worker())


class Control:
    def __init__(self, hwnd):
        self.hwnd = hwnd

    @property
    def BoundingRectangle(self):
        left, top, right, bottom = win32gui.GetWindowRect(self.hwnd)

        class R:
            pass
        r = R()
        r.left, r.top, r.right, r.bottom = left, top + 40, right, bottom
        return r


def checks():
    try:
        time.sleep(2.5)
        hwnd = win32gui.FindWindow(None, TITLE)
        desktop = Desktop(threading.Event())
        desktop.speed, desktop.target = 0.1, hwnd
        desktop._focus()
        time.sleep(0.5)
        element = {"control": Control(hwnd), "name": "press me"}
        box = Control(hwnd).BoundingRectangle
        x, y = (box.left + box.right) // 2, (box.top + box.bottom) // 2
        # Put the orb exactly over the middle of the target.
        mine = int(orb.winId())
        ratio = orb.devicePixelRatioF()
        win32gui.SetWindowPos(mine, win32con.HWND_TOPMOST, round(x - CENTRE.x() * ratio),
                              round(y - CENTRE.y() * ratio), 0, 0, win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
        time.sleep(0.5)
        print("orb covers the point:", win32gui.GetAncestor(win32gui.WindowFromPoint((x, y)), 2) == mine)

        before = win32gui.GetForegroundWindow()
        win32api.SetCursorPos((x, y))
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0)
        time.sleep(0.5)
        print("clicking the orb toggles talk:", toggles == ["the orb"])
        print("clicking the orb leaves focus on your app:", win32gui.GetForegroundWindow() == before)

        print("click under the orb reported done:", desktop.click(element))
        time.sleep(0.8)
        print("the button underneath was pressed:", "pressed" in presses)
        print("orb visible again:", bool(win32gui.IsWindowVisible(mine)))
    finally:
        target.kill()
        QTimer.singleShot(0, orb, app.quit) if False else done.set()


done = threading.Event()
orb.move(100, 100)
orb.show()
threading.Thread(target=checks, daemon=True).start()
watch = QTimer(interval=200)
watch.timeout.connect(lambda: done.is_set() and app.quit())
watch.start()
app.exec()

# The real recorder, fed from a saved clip instead of the microphone.
from glide import voice                           # noqa: E402

clip = sorted(Path("spike/results/clips").glob("*.wav"))[0]
with wave.open(str(clip)) as f:
    audio, rate = f.readframes(f.getnframes()), f.getframerate()
if rate != voice.RATE:
    import numpy as np
    samples = np.frombuffer(audio, np.int16).astype(np.float32)
    positions = np.arange(0, len(samples), rate / voice.RATE)
    audio = np.interp(positions, np.arange(len(samples)), samples).astype(np.int16).tobytes()


class Stream:
    def __init__(self, **kwargs):
        self.data = audio + bytes(voice.RATE * 4)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, frames):
        chunk, self.data = self.data[:frames * 2], self.data[frames * 2:]
        return chunk.ljust(frames * 2, b"\0"), False


voice.sd.RawInputStream = Stream
levels = []
text = voice.Ears().listen(threading.Event(), on_level=levels.append)
print(f"clip {clip.name} heard as {text!r}; level updates: {len(levels)}, peak {max(levels):.2f}")
