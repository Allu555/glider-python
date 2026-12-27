"""Save a picture of the Glide window only."""
import sys

import win32gui
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
found = []
win32gui.EnumWindows(lambda h, _: found.append(h) if win32gui.IsWindowVisible(h)
                     and win32gui.GetWindowText(h) == "Glide"
                     and win32gui.GetClassName(h).startswith("Qt") else None, None)
app.primaryScreen().grabWindow(found[0]).save("spike/results/window.png")
