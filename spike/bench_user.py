"""Recognisers and word hints on the user's own recordings (kept in %LOCALAPPDATA%, never sent anywhere)."""
import json
import sys
import time
import wave

import numpy as np

sys.path.insert(0, ".")
from glide import store, voice                      # noqa: E402
from glide.commands import choice_number, parse     # noqa: E402
from glide.wake import woken                        # noqa: E402
from teach import PHRASES, words                    # noqa: E402

voice.load_whisper()                                # puts the graphics libraries on the path
clips = []
for turn in (1, 2):
    for n, said in enumerate(PHRASES, 1):
        with wave.open(str(store.path("voice") / f"{turn}-{n:02}.wav")) as f:
            audio = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32767
        peak = max(float(np.percentile(np.abs(audio), 99.5)), 0.003)        # as Ears.listen does
        clips.append((said, np.clip(audio * min(0.7 / peak, 30.0), -1, 1).astype(np.float32)))

USUAL = voice.HINT
MORE = ("Hey Glide, YouTube, WhatsApp, calculator, notepad, weather, battery, time, date, pause, play, click, "
        "scroll, search, screenshot, volume, typing, page, close, open, one, two, three, four, five.")
HINTS = {"usual hint": USUAL, "command words": MORE}


def right(said, heard):
    """Would Glide do the right thing?"""
    if words(said) == words(heard):
        return True
    if said == "four":
        return (choice_number(heard) or (0,))[0] == 4
    if said == "Hey Glide":
        return woken(heard) is not None
    return parse(heard) == parse(said)


for name in sys.argv[1:]:
    try:
        model = voice.WhisperModel(name, device="cuda", compute_type="int8_float16")
        for label, hint in HINTS.items():
            wrong, times, exact = [], [], 0
            for said, audio in clips:
                start = time.time()
                segments = model.transcribe(audio, language="en", beam_size=5, initial_prompt=hint + (voice.NUMBERS if said == "four" else ""),
                                            condition_on_previous_text=False, without_timestamps=True)[0]
                heard = " ".join(s.text.strip() for s in segments)
                times.append(time.time() - start)
                exact += words(said) == words(heard)
                if not right(said, heard):
                    wrong.append(f"{said} -> {heard}")
            print(f"{name.split('/')[-1]:28} {label:14}: exact {exact}/40, right action {40 - len(wrong)}/40, "
                  f"typical {sorted(times)[20]:.2f}s, slowest {max(times):.2f}s", flush=True)
            print("      wrong:", "; ".join(wrong), flush=True)
    except Exception as error:
        print(name, "failed:", error, flush=True)
