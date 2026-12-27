"""How often is "Hey Glide" recognised in accented test voices, and how often is it heard when not said?"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, ".")
from piper import PiperVoice, SynthesisConfig       # noqa: E402

from glide import voice                             # noqa: E402
from glide.wake import woken                        # noqa: E402

voices = Path.home() / ".cache/glide/voices"
piper = PiperVoice.load(str(voices / "en_US-l2arctic-medium.onnx"))
speakers = json.loads((voices / "en_US-l2arctic-medium.onnx.json").read_text(encoding="utf-8"))["speaker_id_map"]
accents = list(speakers.values())[::4][:6]
rng = np.random.default_rng(3)

YES = ["Hey Glide.", "Hey Glide, open YouTube.", "Hey Glide, what time is it?", "Hey Glide, pause.",
       "Hey Glide, open calculator.", "Hey Glide, scroll down."]
NO = ["Open YouTube.", "Hey guys, welcome back to my channel.", "He was gliding over the water.",
      "Glad you could join us today.", "Hi Claude, can you help me?", "The guide will show you around.",
      "Hey, glad to see you.", "Please like and subscribe.", "Hey, come and have a look at this.",
      "Okay, let us get started.", "I will slide the door open.", "A light breeze was blowing."]


def say(text, speaker):
    chunks = list(piper.synthesize(text, SynthesisConfig(speaker_id=speaker)))
    audio = np.frombuffer(b"".join(c.audio_int16_bytes for c in chunks), np.int16).astype(np.float32) / 32768
    at = np.linspace(0, len(audio) - 1, int(len(audio) * 16000 / chunks[0].sample_rate))
    audio = np.interp(at, np.arange(len(audio)), audio).astype(np.float32)
    return np.concatenate([np.zeros(4800, np.float32), audio, np.zeros(6400, np.float32)])


ears = voice.Ears()
clips = {(text, s): say(text, s) for text in YES + NO for s in accents}
for label, hint in [("hint with Glide", "Hey Glide. " + ears.hint)]:
    ears.hint = hint
    hit, false, missed, wrong = 0, 0, [], []
    for (text, s), audio in clips.items():
        ears.level = 0.5
        heard = ears.transcribe(audio)
        said = woken(heard) is not None
        if text in YES:
            hit += said
            if not said:
                missed.append(heard)
        else:
            false += said
            if said:
                wrong.append(heard)
    print(f"{label}: woke {hit}/{len(YES) * len(accents)}, woke wrongly {false}/{len(NO) * len(accents)}")
    print("   missed:", sorted(set(missed))[:14])
    print("   wrong:", sorted(set(wrong))[:8])
