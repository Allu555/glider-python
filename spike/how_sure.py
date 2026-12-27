"""How sure is the trial model on readings it has not heard, and on noise? To choose voice.SURE."""
import sys; sys.path.insert(0, ".")
import numpy as np
from glide import learn, store, voice, score
from teach import words
voice.my_model = lambda: str(store.path("trial-voice")); ears = voice.Ears(); ears.plain = None
def hear(a):
    p = max(float(np.percentile(np.abs(a), 99.5)), .003); ears.level = .6
    return ears.transcribe(np.clip(a * min(.7 / p, 30), -1, 1).astype(np.float32)), round(ears.confidence, 2)
mine = [(s, a) for t, s, a in learn.recordings() if t == 2]
yes = sorted((c, s, x) for s, a in mine for x, c in [hear(a)]); print("yours, least sure first:", yes[:9])
rng, no = np.random.default_rng(5), []
for i in range(60):
    n = int(rng.uniform(1, 5) * 16000); f = np.cumsum(rng.normal(0, 1, n)); f -= np.convolve(f, np.ones(400) / 400, "same")
    s = (f / f.std() + rng.normal(0, .7, n)) * (.01, .05, .2)[i % 3]
    if i % 2: t = mine[i % len(mine)][1][::-1][:n]; s[:len(t)] += np.convolve(t / (np.abs(t).max() + 1e-6), np.ones(8) / 8, "same") * .4
    x, c = hear(np.clip(s, -1, 1).astype(np.float32)); no += [(c, x)] if x else []
print("noise, most sure first:", sorted(no, reverse=True)[:9])
