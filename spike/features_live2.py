"""Dictation into a scratch Notepad, page text in Brave, "Hey Glide" through the real recording step."""
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, ".")
exec(open("spike/capture.py", encoding="utf-8").read().split("clips = [")[0])
exec("import json\n" + open("spike/wake_test.py", encoding="utf-8").read().split("ears = voice.Ears()")[0])
import pythoncom                          # noqa: E402
import sounddevice as sd                  # noqa: E402
import uiautomation as auto               # noqa: E402
import win32con                           # noqa: E402
import win32gui                           # noqa: E402

from glide import panels                  # noqa: E402
from glide.desktop import Desktop, take_foreground, windows      # noqa: E402
from glide.wake import woken              # noqa: E402

for name in panels.microphones():
    try:
        sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=480, device=name).close()
        print("microphone opens:", name)
    except Exception as error:
        print("microphone FAILS:", name, str(error).splitlines()[0])

ears = voice.Ears()
ears.hint = "Hey Glide. " + ears.hint
hit = total = 0
for text in YES:
    for speaker in accents[:3]:
        ears.stream = Stream(np.concatenate([np.zeros(16000), say(text, speaker) * 0.3, np.zeros(16000 * 3)]).astype(np.float32))
        ears.heard = voice.collections.deque(maxlen=200)
        hit += woken(ears.listen(threading.Event(), wait=3.0, longest=7.0)) is not None
        total += 1
print(f"Hey Glide through recording: {hit}/{total}")

pythoncom.CoInitialize()
with auto.UIAutomationInitializerInThread():
    desktop = Desktop(threading.Event())
    doc = Path(tempfile.mkdtemp(), "glide-dictation-test.txt")
    doc.write_text("", encoding="utf-8")
    subprocess.Popen(["notepad.exe", str(doc)])
    pad = None
    for _ in range(30):
        time.sleep(0.3)
        pad = next((w for w in windows() if "glide-dictation-test" in win32gui.GetWindowText(w)), None)
        if pad:
            break
    if pad:
        take_foreground(pad)
        time.sleep(1.2)
        desktop.target = pad
        if win32gui.GetForegroundWindow() == pad:
            desktop.type("Hello, this is dictation. It costs 45% & more! ")
            time.sleep(0.5)
            read = desktop.page_text()
            print("typed into Notepad and read back:", "this is dictation" in read, "& more!" in read)
            desktop.key("ctrl+a")
            keyboard = __import__("keyboard")
            keyboard.send("delete")
            time.sleep(0.3)
            desktop.key("ctrl+s")
            time.sleep(0.5)
        win32gui.PostMessage(pad, win32con.WM_CLOSE, 0, 0)
    brave = next((w for w in windows() if win32gui.GetWindowText(w).endswith("Brave")), None)
    print("Brave window:", bool(brave))
    if brave:
        take_foreground(brave)
        time.sleep(1.0)
        desktop.target = brave
        print("characters read from the Brave page:", len(desktop.page_text()))
