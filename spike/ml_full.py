"""The real recorder and both recognisers, fed from saved clips instead of the microphone."""
import json
import sys
import threading
import time

import numpy as np

sys.path.insert(0, ".")
from faster_whisper.audio import decode_audio   # noqa: E402

from glide import voice                         # noqa: E402
from glide.commands import parse                # noqa: E402


class Stream:
    data = b""

    def __init__(self, **kwargs):
        self.i = 0

    def start(self):
        pass

    def close(self):
        pass

    @property
    def read_available(self):
        return 0

    def read(self, frames):
        chunk = Stream.data[self.i:self.i + frames * 2]
        self.i += frames * 2
        return chunk.ljust(frames * 2, b"\0"), False


voice.sd.RawInputStream = Stream
ears = voice.Ears()
ears.bilingual = True
noise = np.random.default_rng(2)


def hear(path):
    audio = decode_audio(path)
    audio = np.concatenate([np.zeros(8000), audio * 0.6, np.zeros(24000)]) + noise.normal(0, 0.003, 32000 + len(audio))
    data = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()
    Stream.data = data
    ears.close_microphone()
    ears._microphone()
    Stream.data = data
    ears.stream.i = 0
    start = time.time()
    return ears.listen(threading.Event()), time.time() - start


space = {}
source = open("spike/results/clips.py", encoding="utf-8").read()
exec(source[source.index("PHRASES"):source.index("VOICES")], space)
sets = {"Malayalam": [(c["path"], c["means"]) for c in json.load(open("spike/results/ml/clips.json", encoding="utf-8"))],
        "English": [(f"spike/results/clips/{v}_{i}.wav", p) for v in (0, 2, 4) for i, p in enumerate(space["PHRASES"])]}
for name, clips in sets.items():
    right = wrong = online = 0
    times, misses = [], []
    for path, meant in clips:
        text, spent = hear(path)
        steps = parse(text)
        times.append(spent)
        online += ears.spoke_malayalam
        if steps == parse(meant):
            right += 1
        else:
            wrong += bool(steps) and steps[0][0] != "ask" and not ears.unsure
            misses.append(f"{meant!r} -> {text!r}")
    print(f"{name}: right by rules {right}/{len(clips)}, would do something wrong {wrong}, "
          f"treated as Malayalam {online}, median {sorted(times)[len(times) // 2]:.1f}s")
    for miss in misses[:8]:
        print("    ", miss)
