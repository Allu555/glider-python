"""Picture of the Spotify window only."""
import sys

sys.path.insert(0, ".")
import threading                               # noqa: E402

from PySide6.QtWidgets import QApplication     # noqa: E402

from glide.desktop import Desktop              # noqa: E402

app = QApplication(sys.argv)
d = Desktop(threading.Event())
d._switch("youtube"), d._focus()
import time                                    # noqa: E402
time.sleep(1)
import win32gui                                # noqa: E402
left, top, right, bottom = win32gui.GetWindowRect(d.target)
screen = app.primaryScreen()
ratio = screen.devicePixelRatio()
screen.grabWindow(0, int(left / ratio), int(top / ratio), int((right - left) / ratio),
                  int((bottom - top) / ratio)).save("spike/results/youtube.png")
