"""Local alternatives on the same clips: multilingual Whisper small (translate), and what the English model makes of Malayalam."""
import json
import sys
import time

sys.path.insert(0, ".")
from faster_whisper import WhisperModel        # noqa: E402

from glide.commands import parse               # noqa: E402

clips = json.load(open("spike/results/ml/clips.json", encoding="utf-8"))
for name, options in (("small", {"language": "ml", "task": "translate"}), ("small.en", {"language": "en"})):
    model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=4)
    right = acted = 0
    start = time.time()
    for clip in clips:
        segments = list(model.transcribe(clip["path"], beam_size=5, **options)[0])
        text = " ".join(s.text.strip() for s in segments)
        unsure = any(s.avg_logprob < -0.8 for s in segments)
        steps = parse(text)
        right += steps == parse(clip["means"])
        if name == "small.en" and steps and steps[0][0] != "ask" and not unsure:
            acted += 1
            print(f"   said {clip['means']!r} -> english model confidently heard {text!r}")
        elif name == "small" and clip["path"].endswith(("_0.wav", "_6.wav", "_9.wav")):
            print(f"   said {clip['means']!r} -> {text!r}")
    print(f"{name}: right {right}/{len(clips)}, confident commands {acted}, {(time.time() - start) / len(clips):.1f}s each on the processor")
