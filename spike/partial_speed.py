"""Quick recognition of half-spoken sentences on the user's recordings: speed, and what a cut costs."""
import sys, time, wave
import numpy as np
sys.path.insert(0, ".")
from glide import store, voice
from teach import PHRASES, MORE
model, dev = voice.load_whisper()
def load(name):
    with wave.open(str(store.path("voice") / name)) as f:
        a = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32767
    return np.clip(a * min(0.7 / max(float(np.percentile(np.abs(a), 99.5)), 0.003), 30.0), -1, 1).astype(np.float32)
clips = [(p, load(f"1-{n:02}.wav")) for n, p in enumerate(PHRASES, 1)] + [(p, load(f"more-1-{n:02}.wav")) for n, p in enumerate(MORE, 1)]
for beam in (1, 5):
    times = []
    for p, a in clips:
        t = time.perf_counter()
        " ".join(s.text for s in model.transcribe(a, language="en", beam_size=beam, initial_prompt=voice.HINT, condition_on_previous_text=False, without_timestamps=True)[0])
        times.append(time.perf_counter() - t)
    print(dev, "beam", beam, f"typical {sorted(times)[len(times)//2]:.2f} slowest {max(times):.2f}")
for p, a in clips[:8]:
    print(p, "|", round(len(a)/16000, 1), "s |", " ".join(s.text for s in model.transcribe(a[:len(a)//2], language="en", beam_size=1, initial_prompt=voice.HINT, condition_on_previous_text=False, without_timestamps=True)[0]))
