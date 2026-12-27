"""Open a throwaway page as a new tab in your browser, close it by name, and check nothing else closed."""
import subprocess
import sys
import threading
import time

sys.path.insert(0, ".")
import win32gui                                  # noqa: E402

from glide import browser                        # noqa: E402
from glide.desktop import Desktop, windows       # noqa: E402

d = Desktop(threading.Event())
before = len(browser.browsers(windows()))
subprocess.Popen([browser.program(browser.browsers(windows())[0]), sys.argv[1]])
time.sleep(3)
print("test tab open:", browser.find(windows(), "glidetestpage") is not None)
print("close:", d.close("glidetestpage"))
time.sleep(2)
print("test tab gone:", browser.find(windows(), "glidetestpage") is None)
print("browser windows:", before, "->", len(browser.browsers(windows())))
