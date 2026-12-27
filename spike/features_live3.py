"""The newer features through the real worker, with a temporary data folder. Sends "good morning" to Google Translate."""
import sys, tempfile, time
from pathlib import Path
sys.path.insert(0, ".")
from PySide6.QtCore import Qt
from glide import brain, store
from glide.app import Signals, Worker
store.FOLDER = Path(tempfile.mkdtemp())
s = Signals(); s.line.connect(lambda who, t: print(f"   {who}: {t}", flush=True), type=Qt.DirectConnection)
w = Worker(s); w.remember = store.add_history; w.start()
while w.loading or w.ears is None: time.sleep(0.3)
try:
    for t in ("how do you say good morning in Malayalam", "remember my exam is on Monday", "when is my exam", "tell me a joke",
              "add milk to my list", "remind me every day at 8 am to take medicine", "good morning"):
        w.submit(t)
    end = time.time() + 60
    while time.time() < end and not any("Good" in h and "Glide:" in h for h in store.history()): time.sleep(0.5)
    time.sleep(8)
    store.save_repeats([{**r, "next": time.time() - 1} for r in store.repeats()]); time.sleep(5)
    print("repeat moved on:", store.repeats()[0]["next"] > time.time())
finally: brain.stop_server()
