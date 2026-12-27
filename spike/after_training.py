"""With the recogniser in use now: is Malayalam still told apart, and is English kept? Nothing goes online."""
import sys; sys.path.insert(0, ".")
import numpy as np
from glide import learn, store, voice
from glide.commands import almost, nearest, parse
if "old" in sys.argv: voice.my_model = lambda: "small"
ears = voice.Ears(); print("using", ears.model_name[-12:])
def norm(a): return np.clip(a * min(.7 / max(float(np.percentile(np.abs(a), 99.5)), .003), 30), -1, 1).astype(np.float32)
def goes_online(a):
    ears.level = .6; t = ears.transcribe(norm(a)); s = parse(t)
    kept = (s and s[0][0] != "ask" and (not ears.unsure or ears.confidence > -1.0)) or nearest(t) or almost(t)
    c = ears._english_chance(norm(a)); return not kept and c < .5, t, round(c, 2)
ml = [goes_online(learn.load(store.path("voice") / f"ml-{n:02}.wav")) for n in range(1, 7)]
print("Malayalam noticed", sum(x[0] for x in ml), "of 6", [x[1:] for x in ml])
en = [(s, *goes_online(a)) for _, s, a in learn.recordings()]
print("English kept", sum(not x[1] for x in en), "of", len(en), [x for x in en if x[1]])
