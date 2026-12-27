"""How well does a recogniser understand you, ordinary English, and does it leave noise alone?
Arguments: a model folder or "small", then "last" (your last reading) or "all". The last line printed is the result as JSON."""
import difflib
import json
import sys

import numpy as np

from . import learn, store, voice
from .commands import choice_number, parse
from .talk import worth_acting_on
from .wake import woken

OTHER = ["We walked along the beach until it was dark.", "Open the photos from last summer.", "He forgot his keys at the office again.",
  "Search for the best hotels in Mumbai.", "Play the news from this morning.", "My sister is studying to be a doctor.", "Write an email to my teacher.",
  "The weather was terrible all week.", "Move this window to the left.", "What time does the match start?", "Could you explain that one more time?",
  "Show me pictures of old cars.", "I will be there in twenty minutes.", "Close every window except this one.", "The coffee is too hot to drink.",
  "Scroll up a little bit.", "They are building a bridge over the river.", "Turn off the wifi.", "Download the file and open it.", "Good night, see you tomorrow."]


def right(said, heard, words):
    if words(said) == words(heard):
        return True
    if said == "four":
        return (choice_number(heard) or (0,))[0] == 4
    if said == "Hey Glide":
        return woken(heard) is not None
    return parse(heard) == parse(said) and parse(said)[0][0] != "ask"


def main(model, test):
    from teach import words
    voice.my_model = lambda: model
    ears, rng = voice.Ears(), np.random.default_rng(5)
    if model != "small" and ears.model_name != model:
        raise RuntimeError("the model could not be loaded")

    def hear(audio):
        ears.level = 0.6
        peak = max(float(np.percentile(np.abs(audio), 99.5)), 0.003)
        return ears.transcribe(np.clip(audio * min(0.7 / peak, 30), -1, 1).astype(np.float32))
    mine = learn.recordings()
    last = max(t for t, _, _ in mine)
    mine = [(s, a) for t, s, a in mine if test == "all" or t == last]
    bad = [(s, h) for s, a in mine for h in [hear(a)] if not right(s, h, words)]
    for said, heard in bad:
        print(f"    {said} -> {heard}", flush=True)
    learn.OTHER, wrong, total = OTHER, 0, 0
    for _, text, audio in learn.other_voices():
        said, heard = words(text), words(hear(audio))
        total += len(said)
        wrong += len(said) - sum(b.size for b in difflib.SequenceMatcher(None, said, heard).get_matching_blocks())
    acted = []
    for i in range(60):
        n = int(rng.uniform(1, 5) * 16000)
        fan = np.cumsum(rng.normal(0, 1, n))
        fan -= np.convolve(fan, np.ones(400) / 400, "same")
        sound = (fan / fan.std() + rng.normal(0, 0.7, n)) * (0.01, 0.05, 0.2)[i % 3]
        if i % 2:
            talk = mine[i % len(mine)][1][::-1][:n]
            sound[:len(talk)] += np.convolve(talk / (np.abs(talk).max() + 1e-6), np.ones(8) / 8, "same") * 0.4
        text = hear(np.clip(sound, -1, 1).astype(np.float32))
        if text and worth_acting_on(text, ears.unsure, level=0.6):
            acted.append(text)
    print("    out of noise:", acted, flush=True)
    clips = [learn.load(f) for f in sorted(store.path("voice").glob("ml-*.wav"))]
    malayalam = 0
    for audio in clips:                 # it must not be taken for English, nor for a command
        text = hear(audio)
        steps = parse(text)
        sure = steps and steps[0][0] != "ask" and (not ears.unsure or ears.confidence > -1.0)
        malayalam += not sure and ears._english_chance(np.clip(audio, -1, 1)) < 0.5
    print(json.dumps({"right": len(mine) - len(bad), "of": len(mine), "english": round(100 - 100 * wrong / max(1, total)), "noise": len(acted), "malayalam": malayalam}), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
