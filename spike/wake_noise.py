"""With "Hey Glide" in the hint, is it ever heard in noise or murmur?"""
import sys

import numpy as np

sys.path.insert(0, ".")
exec(open("spike/wake_test.py", encoding="utf-8").read().split("ears = voice.Ears()")[0])

ears = voice.Ears()
ears.hint = "Hey Glide. " + ears.hint
rng = np.random.default_rng(1)
heard_in_noise = []
talk = [say(t, accents[i % 6]) for i, t in enumerate(NO)]
for i in range(60):
    length = int(rng.uniform(1, 5) * 16000)
    brown = np.cumsum(rng.normal(0, 1, length))
    brown -= np.convolve(brown, np.ones(400) / 400, "same")
    audio = (brown / brown.std() + rng.normal(0, 0.7, length)) * [0.01, 0.05, 0.2][i % 3]
    if i % 2:                                   # muffled speech from across the room, backwards
        other = talk[i % len(talk)][::-1][:length]
        audio[:len(other)] += np.convolve(other, np.ones(8) / 8, "same") * 0.4
    audio = audio.astype(np.float32)
    ears.level = float(np.abs(audio).max())
    text = ears.transcribe(np.clip(audio / max(ears.level, 1e-3) * 0.7, -1, 1).astype(np.float32))
    if text:
        heard_in_noise.append(text)
print(f"woke from noise: {sum(woken(t) is not None for t in heard_in_noise)}/60; words invented: {sorted(set(heard_in_noise))[:8]}")
