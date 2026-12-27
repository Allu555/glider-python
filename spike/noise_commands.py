"""Fan noise and murmur through the recogniser: does Glide do anything?"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, ".")
exec("import json\n" + open("spike/wake_test.py", encoding="utf-8").read().split("ears = voice.Ears()")[0])
from glide.commands import parse                  # noqa: E402
from glide.talk import worth_acting_on            # noqa: E402

ears = voice.Ears()
rng = np.random.default_rng(1)
talk = [say(t, accents[i % 6]) for i, t in enumerate(NO)]
invented, acted = [], []
for i in range(90):
    length = int(rng.uniform(1, 5) * 16000)
    brown = np.cumsum(rng.normal(0, 1, length))
    brown -= np.convolve(brown, np.ones(400) / 400, "same")
    audio = (brown / brown.std() + rng.normal(0, 0.7, length)) * [0.01, 0.05, 0.2][i % 3]
    if i % 2:
        other = talk[i % len(talk)][::-1][:length]
        audio[:len(other)] += np.convolve(other, np.ones(8) / 8, "same") * 0.4
    ears.level = float(np.abs(audio).max())
    text = ears.transcribe(np.clip(audio / max(ears.level, 1e-3) * 0.7, -1, 1).astype(np.float32))
    if text:
        invented.append(text)
        if worth_acting_on(text, ears.unsure, level=ears.level):
            acted.append((text, "asks first" if ears.unsure else "ACTS"))
print(f"noise clips with words: {len(invented)}/90; Glide would respond to: {len(acted)}")
print("   ", acted[:12])
