"""Hints and models on both sets of the user's recordings. All local. Arguments: model names."""
import sys, time, wave
import numpy as np
sys.path.insert(0, ".")
from glide import store, voice
from glide.commands import choice_number, nearest, parse
from glide.wake import woken
from teach import MALAYALAM, MORE, PHRASES, words

voice.load_whisper()


def load(name):
    with wave.open(str(store.path("voice") / name)) as f:
        a = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32767
    return np.clip(a * min(0.7 / max(float(np.percentile(np.abs(a), 99.5)), 0.003), 30.0), -1, 1).astype(np.float32)


sets = {"first": [(p, load(f"{t}-{n:02}.wav")) for t in (1, 2) for n, p in enumerate(PHRASES, 1)],
        "second": [(p, load(f"more-{t}-{n:02}.wav")) for t in (1, 2) for n, p in enumerate(MORE, 1)]}
H = voice.HINT
HINTS = {"now": H, "apps": H.replace("WhatsApp,", "WhatsApp, Spotify, Chrome,"),
         "apps+phrases": H.replace("WhatsApp,", "WhatsApp, Spotify, Chrome,").replace("typing,", "typing, next one, previous one, play a song, that was wrong,"),
         "none": None}


def right(said, heard):
    if words(said) == words(heard): return True
    if said == "four": return (choice_number(heard) or (0,))[0] == 4
    if said == "Hey Glide": return woken(heard) is not None
    heard = nearest(heard) or heard
    return parse(heard) == parse(said) and parse(said)[0][0] != "ask"


if "--quick" in sys.argv:
    sys.argv.remove("--quick")
    HINTS = {k: HINTS[k] for k in ("now",)}
for name in sys.argv[1:]:
    model = voice.WhisperModel(name, device="cuda", compute_type="int8_float16")
    for label, hint in HINTS.items():
        for which, clips in sets.items():
            wrong, start = [], time.time()
            for said, audio in clips:
                h = (hint or "") + (voice.NUMBERS if said == "four" else "")
                seg = model.transcribe(audio, language="en", beam_size=5, initial_prompt=h or None,
                                       condition_on_previous_text=False, without_timestamps=True)[0]
                heard = " ".join(s.text.strip() for s in seg)
                if not right(said, heard): wrong.append(f"{said} -> {heard}")
            print(f"{name.split('/')[-1]} | {label} | {which}: {len(clips)-len(wrong)}/{len(clips)}  {(time.time()-start)/len(clips):.2f}s each", flush=True)
            if which == "second" or label != "now": print("     ", "; ".join(wrong), flush=True)
    if True:
        for n, p in enumerate(MALAYALAM, 1):
            a = load(f"ml-{n:02}.wav"); info = model.transcribe(a, beam_size=1)[1]
            pr = dict(info.all_language_probs); print("  ", p, "| en", round(pr["en"], 2), "ml", round(pr.get("ml", 0), 2), "top", info.language)
    del model
