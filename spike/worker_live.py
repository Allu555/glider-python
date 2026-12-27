"""The real worker (models, microphone, voice) without the window."""
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, ".")
from glide import store                             # noqa: E402
from glide.app import Signals, Worker               # noqa: E402

store.FOLDER = Path(tempfile.mkdtemp())
signals = Signals()
lines = []
signals.line.connect(lambda who, text: lines.append((who, text)), type=__import__("PySide6").QtCore.Qt.DirectConnection)
w = Worker(signals)
w.speak_replies, w.remember = False, store.add_history
w.start()
while w.loading or w.ears is None:
    time.sleep(0.5)
for text in ("set a timer for 3 seconds", "note down test note", "read my notes", "open glide settings"):
    w.submit(text)
time.sleep(12)
w.wake_on = True
time.sleep(10)
w.wake_on = False
time.sleep(4)
print("lines:", lines)
print("history entries:", len(store.history()), "| timers left:", len(store.timers()))
print("still running:", w.is_alive(), "| conversation:", w.conversation.is_set())
