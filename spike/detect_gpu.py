"""Language check on the graphics card, next to the English model already there."""
import glob
import json
import sys
import time

sys.path.insert(0, ".")
from faster_whisper.audio import decode_audio    # noqa: E402

from glide import voice                          # noqa: E402

main, device = voice.load_whisper()
ml = [c["path"] for c in json.load(open("spike/results/ml/clips.json", encoding="utf-8"))]
en = sorted(glob.glob("spike/results/clips/[024]_*.wav"))
for size in ("small",):
    model = voice.WhisperModel(size, device="cuda", compute_type="int8_float16")
    for label, paths in (("Malayalam", ml), ("English", en)):
        start = time.time()
        chances = [dict(model.transcribe(decode_audio(p), beam_size=1)[1].all_language_probs or []).get("en", 0) for p in paths]
        print(f"{size} on {device}: {label}: {sum(c >= 0.5 for c in chances)}/{len(paths)} read as English, "
              f"{(time.time() - start) / len(paths):.2f}s each")
