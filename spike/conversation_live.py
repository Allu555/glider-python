"""A whole conversation through the real worker, with the user's recordings as the microphone. Harmless commands only;
nothing goes online: the Malayalam recogniser is replaced."""
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, ".")
from PySide6.QtCore import Qt                       # noqa: E402

from glide import malayalam, sound, store           # noqa: E402
from glide.app import Signals, Worker               # noqa: E402
from teach import PHRASES                           # noqa: E402

folder = store.path("voice")
store.FOLDER = Path(tempfile.mkdtemp())
online = []
malayalam.recognise = lambda pcm, rate: online.append(len(pcm)) or ("", "")
rng = np.random.default_rng(1)


def quiet(seconds, loud=60):
    return rng.normal(0, loud, int(16000 * seconds)).astype(np.int16)


def clip(said):
    with wave.open(str(folder / f"1-{PHRASES.index(said) + 1:02}.wav")) as f:
        return np.frombuffer(f.readframes(f.getnframes()), np.int16)


parts = [quiet(2)]
for said in ("what time is it", "battery", "what is the date"):   # with pauses
    parts += [clip(said), quiet(2.5)]
tape = np.concatenate(parts)


class Microphone:
    at = 0

    def read(self, count):
        time.sleep(count / 16000 / 2)               # twice as fast as life
        piece = tape[self.at:self.at + count]
        self.at += count
        return (piece if len(piece) == count else quiet(count / 16000)[:count]).tobytes(), False


signals, lines = Signals(), []
signals.line.connect(lambda who, text: lines.append((who, text)), type=Qt.DirectConnection)
w = Worker(signals)
w.speak_replies, w.bilingual = False, True
w.lowered = sound.Lowered(lambda v: store.put("lowered", v), lambda: store.get("lowered"))


def volumes():
    return [round(v.GetMasterVolume(), 2) for _, v in sound.others()]


w.start()
while w.loading or w.ears is None:
    time.sleep(0.3)
microphone = Microphone()
w.ears._microphone = lambda: microphone
print("other programs before:", volumes())
try:
    w.toggle_talk("the test")
    time.sleep(3)
    print("while listening:", volumes())
    end = time.time() + 25
    while microphone.at < len(tape) + 32000 and time.time() < end:
        time.sleep(0.2)
    w.end_talk()
    time.sleep(3)
finally:
    w.lowered.next_try = 0
    w.lowered.restore()
from glide import brain                              # noqa: E402
brain.stop_server()
print("afterwards:", volumes())
print("lines:", *lines, sep="\n   ")
print("recordings that would have gone to Google:", len(online))
