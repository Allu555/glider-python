"""Recognisers on accented test voices, with and without fan-like noise."""
import glob
import json
import re
import sys
import time

import numpy as np

sys.path.insert(0, ".")
from faster_whisper.audio import decode_audio    # noqa: E402

from glide import voice                          # noqa: E402  (loads the CUDA libraries)
from glide.commands import parse                 # noqa: E402

space = {}
source = open("spike/results/clips.py", encoding="utf-8").read()
exec(source[source.index("PHRASES"):source.index("out = ")], space)
PHRASES = space["PHRASES"]
HINT = voice.Ears.__init__.__defaults__
rng = np.random.default_rng(5)


def fan(length):
    """Low rumble plus hiss, like a fan."""
    brown = np.cumsum(rng.normal(0, 1, length))
    brown -= np.convolve(brown, np.ones(400) / 400, "same")
    return brown / brown.std() * 0.8 + rng.normal(0, 0.6, length)


clips = []
for path in sorted(glob.glob("spike/results/clips/*.wav")):
    v, p = map(int, re.findall(r"(\d+)_(\d+)", path)[0])
    audio = decode_audio(path)
    audio = np.concatenate([np.zeros(4800), audio, np.zeros(6400)]).astype(np.float32)
    speech = np.sqrt(np.mean(audio[np.abs(audio) > 0.02] ** 2))
    noisy = audio + fan(len(audio)).astype(np.float32) * speech / 3.2 / 1.0      # about 10 dB under the voice
    clips.append((PHRASES[p], audio, noisy.astype(np.float32)))


def words(text):
    text = text.lower().replace("you tube", "youtube").replace("what's app", "whatsapp")
    text = re.sub(r"\b9\b", "nine", re.sub(r"\b7\b", "seven", text))
    return re.findall(r"[a-z]+", text)


def missed(said, heard):
    """Word errors: the edits needed to turn what was heard into what was said."""
    a, b = words(said), words(heard)
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        previous, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (x != y))
    return row[-1]


def score(name, recognise):
    for label, index in (("quiet room", 1), ("with fan noise", 2)):
        errors = total = exact = commands = 0
        times = []
        for clip in clips:
            start = time.time()
            heard = recognise(clip[index])
            times.append(time.time() - start)
            said = clip[0]
            errors += missed(said, heard)
            total += len(words(said))
            exact += words(said) == words(heard)
            commands += [tuple(s) for s in parse(" ".join(words(heard)))] == parse(" ".join(words(said)))
        print(f"{name:22} {label:15}: every word right {exact}/{len(clips)}, words right {100 - 100 * errors / total:.0f}%, "
              f"right action by rules {commands}/{len(clips)}, typical {sorted(times)[len(times) // 2]:.2f}s", flush=True)


hint = "YouTube, Gmail, WhatsApp, Google, calculator, notepad, settings, search, open, click, scroll."
voice.load_whisper()                              # puts the graphics libraries on the path
for name in sys.argv[1:]:
    if name == "google":
        import speech_recognition as sr
        recogniser = sr.Recognizer()

        def recognise(audio):
            pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()
            try:
                return recogniser.recognize_google(sr.AudioData(pcm, 16000, 2), language="en-IN")
            except sr.UnknownValueError:
                return ""
    else:
        try:
            model = voice.WhisperModel(name, device="cuda", compute_type="int8_float16")
        except Exception as error:
            print(name, "does not fit:", error)
            continue

        def recognise(audio, model=model):
            segments = model.transcribe(audio, language="en", beam_size=5, initial_prompt=hint,
                                        condition_on_previous_text=False, without_timestamps=True)[0]
            return " ".join(s.text.strip() for s in segments)
    score(name, recognise)
