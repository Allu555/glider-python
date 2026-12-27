"""Song names on the user's recordings through Glide's own second listen. All local."""
import sys, wave
import numpy as np
sys.path.insert(0, ".")
from glide import store, voice
from teach import MORE, PHRASES
ears = voice.Ears()
def load(name):
    with wave.open(str(store.path("voice") / name)) as f: a = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32767
    ears.level = float(np.abs(a).max())
    return np.clip(a * min(0.7 / max(float(np.percentile(np.abs(a), 99.5)), 0.003), 30.0), -1, 1).astype(np.float32)
for mark, phrases in (("more-", MORE), ("", PHRASES)):
    for t in (1, 2):
        for n, said in enumerate(phrases, 1):
            if said.startswith("play") or said in ("pause", "open Chrome"):
                a = load(f"{mark}{t}-{n:02}.wav"); first = ears.transcribe(a); print(f"{said} -> {first} -> {ears._song(first, a)}")
