"""Open Calculator and bring it back from behind, from a background process like the orb's."""
import sys
import threading
import time

import win32gui

sys.path.insert(0, ".")
from glide.desktop import Desktop, take_foreground, windows      # noqa: E402

desktop = Desktop(threading.Event())
time.sleep(0.5)
editor = win32gui.GetForegroundWindow()
print("in front before:", win32gui.GetWindowText(editor).encode("ascii", "replace").decode())
print("open() result:", desktop.open("calculator"), "| in front:", win32gui.GetWindowText(win32gui.GetForegroundWindow())[:30].encode("ascii", "replace").decode())
calculator = desktop.target
take_foreground(editor)
time.sleep(0.5)
desktop.target = calculator
print("brought back from behind:", desktop._focus())
take_foreground(editor)
