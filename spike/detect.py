"""Which small model can tell Malayalam speech from English speech?"""
import glob
import json
import time

from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio

ml = [c["path"] for c in json.load(open("spike/results/ml/clips.json", encoding="utf-8"))]
en = [p for p in glob.glob("spike/results/clips/*.wav") if p.replace("\\", "/").split("/")[-1][0] in "024"]
for name in ("tiny", "base", "small"):
    model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=4)
    start = time.time()
    scores = {}
    for label, paths in (("ml", ml), ("en", en)):
        out = []
        for path in paths:
            probabilities = model.transcribe(decode_audio(path), beam_size=1)[1].all_language_probs
            p = dict(probabilities)
            out.append((p.get("ml", 0), p.get("en", 0)))
        scores[label] = out
    each = (time.time() - start) / (len(ml) + len(en))
    for rule, test in (("english < 0.5", lambda m, e: e < 0.5), ("english < 0.2", lambda m, e: e < 0.2)):
        caught = sum(test(*s) for s in scores["ml"])
        false = sum(test(*s) for s in scores["en"])
        print(f"{name:6} {rule}: Malayalam spotted {caught}/{len(ml)}, English mistaken {false}/{len(en)}, {each:.2f}s each")
