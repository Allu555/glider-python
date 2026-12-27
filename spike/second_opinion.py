"""What do the trained and the ordinary recogniser say about noise and about the user's voice? Same clips."""
import sys; sys.path.insert(0, ".")
import json, numpy as np
from pathlib import Path
from piper import PiperVoice, SynthesisConfig
from faster_whisper import WhisperModel
from glide import learn, voice, store
from glide.phrases import HINT
ears = voice.Ears(); print("using", ears.model_name[-8:]); plain = WhisperModel("small", device="cuda", compute_type="int8_float16")
rng = np.random.default_rng(1)
def norm(a): return np.clip(a * min(.7 / max(float(np.percentile(np.abs(a), 99.5)), .003), 30), -1, 1).astype(np.float32)
def ask(m, a):
    s = list(m.transcribe(a, language="en", beam_size=5, initial_prompt=HINT, condition_on_previous_text=False, without_timestamps=True, temperature=[0., .2])[0])
    return " ".join(x.text.strip() for x in s), round(min((x.avg_logprob for x in s), default=-9), 2), round(max((x.no_speech_prob for x in s), default=1), 2)
talk = [a for _, _, a in learn.other_voices()]
noise = []
for i in range(60):
    n = int(rng.uniform(1, 5) * 16000); b = np.cumsum(rng.normal(0, 1, n)); b -= np.convolve(b, np.ones(400) / 400, "same")
    a = (b / b.std() + rng.normal(0, .7, n)) * [.01, .05, .2][i % 3]
    if i % 2: o = talk[i % len(talk)][::-1][:n]; a[:len(o)] += np.convolve(o, np.ones(8) / 8, "same") * .4
    noise.append(a)
mine = [(s, a) for t, s, a in learn.recordings() if t == 2]
rows = [("NOISE", *ask(ears.model, norm(a)), *ask(plain, norm(a))) for a in noise] + [(s, *ask(ears.model, norm(a)), *ask(plain, norm(a))) for s, a in mine]
for r in rows:
    if r[1]: print(r)
