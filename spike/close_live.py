"""Open Calculator and close it by name."""
import sys
import threading
import time

sys.path.insert(0, ".")
from glide.desktop import Desktop, windows      # noqa: E402
import win32gui                                  # noqa: E402

desktop = Desktop(threading.Event())
print("open:", desktop.open("calculator"))
print("close:", desktop.close("calculator"))
time.sleep(1.5)
print("gone:", not any(win32gui.GetWindowText(w) == "Calculator" for w in windows()))
